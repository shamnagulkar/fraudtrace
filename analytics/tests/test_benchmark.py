"""Tracing benchmark (06_TESTING §1.1), the gate for milestone M2.

For every benchmark case and each of the 3 methods, the PRODUCTION engine must reproduce the
answer key (absolute tolerance 1e-6): held amounts, exit buckets, truncated, every trace edge
(observed / attributed / unattributed / unresolved / hop) and every exit edge. Conservation,
the per-edge invariants and "attributed out <= suspected in" must hold, and the expected flags
must be present.

The answer keys come from benchmark/reference/ref_tracer.py. They are NEVER edited to make a
test pass: a disagreement is reported with both sets of values.
(Pattern expectations are checked in milestone M3.)
"""
import pytest

from benchmark_adapter import METHODS, BenchmarkCase, case_paths, load_case
from fraudtrace.tracing.engine import trace
from trace_checks import assert_invariants

TOL = 1e-6
EXIT_FIELDS = {"returned_to_victim": "returned_to_victim_usd", "hop_limit": "exited_hop_limit_usd",
               "below_threshold": "exited_below_threshold_usd", "size_cap": "exited_size_cap_usd"}

CASES = [(p, m) for p in case_paths() for m in METHODS]


def test_all_fifteen_cases_are_present():
    names = [p.stem for p in case_paths()]
    assert names == ["B01", "B02", "B03", "B04", "B05", "B06", "B07a", "B07b", "B08", "B09",
                     "B10", "B11", "B12", "B13", "B14", "B15"]


def engine_view(bench: BenchmarkCase, result) -> dict:
    """The engine's result in the answer key's format (string tx IDs, the key's field names)."""
    name = bench.str_id
    s = result.summary
    return {
        "held_at_window_end": {n.account: n.held_attributed_usd for n in result.nodes if n.held_attributed_usd > 1e-9},
        "exits": {k: getattr(s, f) for k, f in EXIT_FIELDS.items()},
        "truncated": s.truncated,
        "trace_edges": [{"tx": name[e.tx_id], "observed": e.observed_usd, "attributed": e.attributed_usd,
                         "unattributed": e.unattributed_usd, "unresolved": e.unresolved_usd, "hop": e.hop}
                        for e in result.edges],
        "exit_edges": [{"tx": name[e.tx_id], "attributed": e.attributed_usd, "status": e.status.value}
                       for e in result.exit_edges],
    }


def differences(expected: dict, got: dict) -> list:
    """Every disagreement between the answer key and the engine, as readable lines."""
    out = []
    close = lambda a, b: abs(a - b) <= TOL

    exp_held, got_held = expected["held_at_window_end"], got["held_at_window_end"]
    for acct in sorted(set(exp_held) | set(got_held)):
        if not close(exp_held.get(acct, 0.0), got_held.get(acct, 0.0)):
            out.append(f"held[{acct}]: expected {exp_held.get(acct)}, engine {got_held.get(acct)}")
    for k in EXIT_FIELDS:
        # The key omits returned_to_victim when it is 0 (D27).
        if not close(expected["exits"].get(k, 0.0), got["exits"][k]):
            out.append(f"exits[{k}]: expected {expected['exits'].get(k, 0.0)}, engine {got['exits'][k]}")
    if expected["truncated"] != got["truncated"]:
        out.append(f"truncated: expected {expected['truncated']}, engine {got['truncated']}")

    for kind, fields in (("trace_edges", ["observed", "attributed", "unattributed", "unresolved", "hop"]),
                         ("exit_edges", ["attributed", "status"])):
        exp_edges, got_edges = expected[kind], got[kind]
        if [e["tx"] for e in exp_edges] != [e["tx"] for e in got_edges]:
            out.append(f"{kind} order: expected {[e['tx'] for e in exp_edges]}, engine {[e['tx'] for e in got_edges]}")
            continue
        for e, g in zip(exp_edges, got_edges):
            for f in fields:
                same = close(e[f], g[f]) if isinstance(e[f], (int, float)) and not isinstance(e[f], bool) else e[f] == g[f]
                if not same:
                    out.append(f"{kind}[{e['tx']}].{f}: expected {e[f]}, engine {g[f]}")
    return out


@pytest.mark.parametrize("path, method", CASES, ids=[f"{p.stem}-{m}" for p, m in CASES])
def test_engine_reproduces_answer_key(path, method):
    case = load_case(path)
    bench = BenchmarkCase(case)
    result = trace(bench.store, bench.params(METHODS[method]))

    diffs = differences(case["expected"][method], engine_view(bench, result))
    assert not diffs, (f"{case['id']} ({case['name']}), method {method}: engine disagrees with the answer key "
                       f"(the key is NOT edited)\n  " + "\n  ".join(diffs))

    assert_invariants(result, abs_tol=TOL)
    codes = {f.code for f in result.flags}
    for flag in case.get("expected_flags", []):
        assert flag in codes, f"{case['id']} {method}: expected flag {flag}, got {sorted(codes)}"


def test_shortfall_lowers_evidence_completeness():
    """Stage I TC13: missing history -> flagged, and evidence completeness is reduced."""
    bench = BenchmarkCase(load_case(next(p for p in case_paths() if p.stem == "B09")))
    result = trace(bench.store, bench.params(METHODS["proportional"]))
    checks = {c.name: c.status for c in result.evidence_completeness.checks}
    assert checks["Opening balances known"] == "NO"
    assert result.evidence_completeness.score == "2/5"


def test_victim_refund_is_an_exit_and_victim_is_never_a_node():
    bench = BenchmarkCase(load_case(next(p for p in case_paths() if p.stem == "B14")))
    result = trace(bench.store, bench.params(METHODS["fifo"]))
    assert "V" not in {n.account for n in result.nodes}
    assert [e.status.value for e in result.exit_edges] == ["EXIT_RETURNED_TO_VICTIM"]
    assert result.summary.returned_to_victim_usd == pytest.approx(300.0)
