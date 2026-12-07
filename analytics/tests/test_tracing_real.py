"""Tracing tests on the real DuckDB (skipped if `make data` has not been run).

- Equivalence (04 §2.5, D12): for 20 real sources (window 24 h, all 3 methods) the event-heap
  engine gives exactly the same trace as a brute-force scan of every transaction in the window.
- Determinism (NFR4): the same trace twice gives byte-identical JSON (runtime excluded).
- Invariants (04 §2.6, D32) on default-parameter traces.
"""
import random

import pytest

from fraudtrace import config
from fraudtrace.tracing import store as store_mod
from fraudtrace.tracing.engine import trace
from fraudtrace.tracing.models import Method, OpeningBalanceMode, TraceParams
from full_scan import FullScanEventSource
from trace_checks import assert_invariants

pytestmark = pytest.mark.skipif(not config.DUCKDB_PATH.is_file(),
                                reason="data/processed/fraudtrace.duckdb not built: run `make data`")
SEED = 2026


@pytest.fixture(scope="module")
def store():
    con = store_mod.connect()
    yield store_mod.TransactionStore(con)
    con.close()


def random_sources(store) -> list:
    """20 random real sources (fixed seed), in three groups so that the traces are not trivial:
      0–7   random transactions whose receiver passes money on within 24 h
            (a plain random transaction usually stays put: a one-account trace tests nothing)
      8–15  random laundering-attempt starts
      16–19 random transactions INTO busy hub accounts that send a lot (many events: stresses the
            heap, and with suspected-first the money spreads widely)
    Ground truth (attempts) is used only to pick test sources, never inside the engine."""
    rng = random.Random(SEED)
    n_tx, = store.con.execute("SELECT count(*) FROM transactions").fetchone()
    forwarding = []
    while len(forwarding) < 8:
        tx_id = rng.randint(1, n_tx)
        moves_on, = store.con.execute("""
            SELECT NOT t.is_self AND EXISTS (SELECT 1 FROM out_edges o WHERE o.acct = t.to_key
                                             AND o.ts_min > t.ts_min AND o.ts_min <= t.ts_min + 1440)
            FROM transactions t WHERE t.tx_id = ?""", [tx_id]).fetchone()
        if moves_on and tx_id not in forwarding:
            forwarding.append(tx_id)

    starts = [r[0] for r in store.con.execute("SELECT start_tx_id FROM attempts ORDER BY attempt_id").fetchall()]
    attempt_starts = rng.sample(starts, 8)

    # Hubs that SEND a lot (the busiest receivers are sinks: money that arrives there stays).
    # Only about 15 accounts ever send > 200 transactions in a day, so take the top 10 senders.
    busiest = [r[0] for r in store.con.execute("""SELECT acct FROM out_edges
                                                  WHERE acct IN (SELECT acct FROM in_edges)   -- must receive too
                                                  GROUP BY acct ORDER BY count(*) DESC, acct LIMIT 10""").fetchall()]
    into_hubs = []
    for hub in rng.sample(busiest, 4):
        incoming = [r[0] for r in store.con.execute(   # before 11 Sep: normal traffic stops after 10 Sep
            "SELECT tx_id FROM in_edges WHERE acct = ? AND ts_min < 10 * 1440 ORDER BY tx_id", [hub]).fetchall()]
        into_hubs.append(rng.choice(incoming))
    return forwarding + attempt_starts + into_hubs


@pytest.fixture(scope="module")
def sources(store):
    return random_sources(store)


def test_twenty_sources_are_distinct(sources):
    assert len(sources) == len(set(sources)) == 20


def test_equivalence_sources_give_non_trivial_traces(store, sources):
    """Guard: the equivalence test only means something if the traces actually spread.
    (In 24 h most money in this data stays within 1–2 accounts, so we ask for 8 of 20.)"""
    sizes = [max(trace(store, TraceParams(source_tx_id=s, window_hours=24, method=m)).summary.accounts
                 for m in Method) for s in sources]
    assert sum(n >= 3 for n in sizes) >= 8, sizes


@pytest.mark.parametrize("index", range(20))
def test_event_heap_equals_full_scan(store, sources, index):
    for method in Method:
        params = TraceParams(source_tx_id=sources[index], method=method, window_hours=24)
        heap = trace(store, params)
        scan = trace(store, params, event_source_factory=FullScanEventSource)
        assert heap.to_json(include_runtime=False) == scan.to_json(include_runtime=False), \
            f"source {sources[index]}, {method.value}: heap and full scan differ"
        assert_invariants(heap)


@pytest.mark.parametrize("index", [8, 15])
def test_event_heap_equals_full_scan_default_window(store, sources, index):
    """Stronger check: two attempt starts with the default 120 h window (larger traces)."""
    for method in Method:
        params = TraceParams(source_tx_id=sources[index], method=method)
        heap = trace(store, params)
        scan = trace(store, params, event_source_factory=FullScanEventSource)
        assert heap.to_json(include_runtime=False) == scan.to_json(include_runtime=False)
        assert_invariants(heap)


def test_same_trace_twice_is_byte_identical(store, sources):
    params = TraceParams(source_tx_id=sources[10])          # an attempt start, default parameters
    first, second = trace(store, params), trace(store, params)
    assert first.to_json(include_runtime=False) == second.to_json(include_runtime=False)


@pytest.mark.parametrize("index", [0, 3, 8, 12, 16, 18])
@pytest.mark.parametrize("method", list(Method))
def test_invariants_with_default_parameters(store, sources, index, method):
    result = trace(store, TraceParams(source_tx_id=sources[index], method=method))
    assert_invariants(result)
    assert result.data_version != "unknown"


def test_zero_opening_balance_mode(store, sources):
    result = trace(store, TraceParams(source_tx_id=sources[11], opening_balance_mode=OpeningBalanceMode.ZERO))
    assert_invariants(result)
    assert all(n.opening_balance_usd == 0 for n in result.nodes)
    assert all("OPENING_BALANCE_ESTIMATED" not in n.flags for n in result.nodes)


def test_no_ground_truth_in_the_result(store, sources):
    text = trace(store, TraceParams(source_tx_id=sources[12])).to_json()
    assert "is_laundering" not in text and "attempt" not in text


def test_bad_sources_are_rejected(store):
    with pytest.raises(store_mod.SourceNotFound):
        trace(store, TraceParams(source_tx_id=10**9))
    self_tx, = store.con.execute("SELECT min(tx_id) FROM transactions WHERE is_self").fetchone()
    with pytest.raises(ValueError, match="self-transfer"):
        trace(store, TraceParams(source_tx_id=self_tx))


def test_cli_prints_a_summary(sources, capsys, tmp_path):
    from fraudtrace.tracing import cli
    out_json = tmp_path / "trace.json"
    assert cli.main([str(sources[8]), "--method", "FIFO", "--json", str(out_json)]) == 0
    text = capsys.readouterr().out
    assert "Conservation  : PASS" in text and "FIFO" in text
    assert out_json.read_text().startswith("{")


def test_cli_rejects_an_unknown_transaction(capsys):
    from fraudtrace.tracing import cli
    assert cli.main([str(10**9)]) == 1
    assert "does not exist" in capsys.readouterr().err


def test_cli_sensitivity_and_patterns(sources, capsys):
    from fraudtrace.tracing import cli
    assert cli.main([str(sources[0]), "--sensitivity"]) == 0
    text = capsys.readouterr().out
    assert "Patterns      :" in text and "leads, not proof" in text
    assert "Sensitivity: held attributed USD at window end" in text and "TOTAL held" in text


@pytest.mark.parametrize("index", [0, 8, 15])
def test_real_patterns_use_traced_edges_and_sensitivity_brackets_each_method(store, sources, index):
    from fraudtrace.tracing.sensitivity import sensitivity
    s = sensitivity(store, TraceParams(source_tx_id=sources[index]))
    for run in (s.proportional, s.fifo, s.suspected_first):
        assert_invariants(run)
        traced = {e.tx_id for e in run.edges}
        nodes = {n.account for n in run.nodes} | {run.source.from_account}
        for p in run.patterns:
            assert set(p.tx_ids) <= traced and set(p.accounts) <= nodes and p.explanation
    for a in s.ranges.accounts:
        assert a.held.min <= min(a.held.values.values()) + 1e-9 and a.held.max >= max(a.held.values.values()) - 1e-9
