"""M10 evaluation helpers: the E2 ground truth, the naive BFS baseline and the E3 matching rule.
Small hand-made graphs, so each expected answer can be checked by hand."""
from types import SimpleNamespace

import pytest

from benchmark_adapter import BenchmarkCase
from fraudtrace.data.victim_payment import RULE_FALLBACK_START, RULE_INFLOW_GE_FIRST
from fraudtrace.eval.chains import Attempt, AttemptEdge, naive_bfs, pos, reachable
from fraudtrace.eval.common import percentile
from fraudtrace.eval.e3_patterns import found


def attempt(edges, entry="E", rule=RULE_INFLOW_GE_FIRST, source_pos=None):
    es = [AttemptEdge(i, s, r, ts, 100.0) for i, (s, r, ts) in enumerate(edges, start=1)]
    return Attempt(1, "TEST", rule, 99, pos(5, 99) if source_pos is None else source_pos, entry, es,
                   {x for e in es for x in (e.sender, e.receiver)})


def test_reachable_follows_time_order_only():
    # E pays A at t=10, A pays B at t=20 (reachable). A paid C at t=8, before A had any money: not reachable.
    a = attempt([("A", "C", 8), ("E", "A", 10), ("A", "B", 20)])
    tx, accounts = reachable(a)
    assert tx == {2, 3}
    assert accounts == {"E", "A", "B"}                      # entry account (v0) + receivers


def test_reachable_starts_at_the_source_position():
    # The victim payment reached E at t=15; E's transfer at t=10 happened before it.
    a = attempt([("E", "A", 10), ("E", "B", 20)], source_pos=pos(15, 99))
    assert reachable(a)[0] == {2}


def test_fallback_entry_is_the_victim_and_not_an_account_to_find():
    # fallback_start: the source IS the start transaction (tx 1). Money that comes back to E is not
    # something a trace can show as an account: E is the victim.
    a = attempt([("E", "A", 10), ("A", "E", 20)], rule=RULE_FALLBACK_START, source_pos=pos(10, 1))
    tx, accounts = reachable(a)
    assert tx == {1, 2}                                     # the start is reachable "at or after" the source
    assert accounts == {"A"}


def bfs_case():
    # V -> A (source, t=100). A -> B t=110, B -> C t=120, C -> D t=130, D -> F t=140.
    # A -> X at t=90 is BEFORE A received anything: never followed. G -> H is unrelated.
    txs = [("s", "V", "A", 100), ("b", "A", "B", 110), ("c", "B", "C", 120), ("d", "C", "D", 130),
           ("f", "D", "F", 140), ("x", "A", "X", 90), ("g", "G", "H", 105)]
    case = BenchmarkCase({"transactions": [{"id": i, "from": s, "to": r, "amount": 10, "ts": ts} for i, s, r, ts in txs],
                          "source_tx_id": "s"})
    return case, {k: case.int_id[k] for k in case.int_id}


def test_naive_bfs_respects_time_and_the_hop_limit():
    case, ids = bfs_case()
    # hop limit 3: the source is hop 1 (A), B is hop 2, C is hop 3 and does not pass money on.
    out = naive_bfs(case.con, ids["s"], window_hours=24, hop_limit=3,
                    attempt_tx_ids={ids["b"], ids["c"], ids["d"], ids["x"]}, attempt_accounts={"A", "B", "C", "D"})
    assert out["edges"] == 3                               # s, b, c
    assert out["accounts"] == 3                            # A, B, C
    assert out["tx_hits"] == {ids["b"], ids["c"]}         # not d (hop limit), not x (before the money arrived)
    assert out["account_hits"] == {"A", "B", "C"}


def test_naive_bfs_respects_the_window():
    case, ids = bfs_case()
    out = naive_bfs(case.con, ids["s"], window_hours=25 / 60, hop_limit=10,  # until t = 125
                    attempt_tx_ids=set(), attempt_accounts=set())
    assert out["edges"] == 3 and out["accounts"] == 3       # s, b, c; d (t=130) is outside


def p(type_, accounts):
    return SimpleNamespace(type=type_, accounts=accounts)


@pytest.mark.parametrize("patterns, expected", [
    ([p("FAN_IN", ["H"]), p("FAN_OUT", ["H"])], True),
    ([p("FAN_IN", ["H"]), p("FAN_OUT", ["K"])], False),     # different accounts
    ([p("FAN_IN", ["Z"]), p("FAN_OUT", ["Z"])], False),     # Z is not an attempt account
])
def test_gather_scatter_needs_fan_in_and_fan_out_at_the_same_attempt_account(patterns, expected):
    assert found("GATHER-SCATTER", patterns, {"H", "K"}) is expected


def test_split_merge_typologies_need_an_attempt_account():
    assert found("STACK", [p("SPLIT_MERGE", ["Q", "R"])], {"R"})
    assert not found("STACK", [p("SPLIT_MERGE", ["Q"])], {"R"})
    assert not found("SCATTER-GATHER", [p("FAN_OUT", ["R"])], {"R"})


def test_nearest_rank_percentile():
    assert percentile([5, 1, 3, 2, 4], 50) == 3
    assert percentile(list(range(1, 101)), 95) == 95
