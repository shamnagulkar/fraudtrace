"""Pattern detection (04 §3) and sensitivity (04 §2.7) tests. The benchmark pattern expectations
for FAN_OUT / FAN_IN / CYCLE / SPLIT_MERGE are checked in test_benchmark.py; here are the edge
cases, RAPID_PASS_THROUGH (06 §1.2) and sensitivity on the benchmark cases."""
import pytest

from benchmark_adapter import METHODS, BenchmarkCase, case_paths, load_case
from fraudtrace import config
from fraudtrace.patterns import detect
from fraudtrace.patterns.detect import PatternEdge, detect_patterns
from fraudtrace.tracing.engine import trace
from fraudtrace.tracing.models import Method
from fraudtrace.tracing.sensitivity import sensitivity

H = 60


def edges(*rows):
    """rows of (tx_id, sender, receiver, ts_min, attributed)."""
    return [PatternEdge(*r) for r in rows]


def types(patterns):
    return [p.type for p in patterns]


def bench_trace(case_id, method="proportional"):
    bench = BenchmarkCase(load_case(next(p for p in case_paths() if p.stem == case_id)))
    return bench, trace(bench.store, bench.params(METHODS[method]))


# ------------------------------------------------------------------ RAPID_PASS_THROUGH
def test_rapid_pass_through_in_b01_flags_a_and_b_not_c():
    _, result = bench_trace("B01")
    flagged = [p.accounts[0] for p in result.patterns if p.type == "RAPID_PASS_THROUGH"]
    assert flagged == ["A", "B"]
    a = next(p for p in result.patterns if p.type == "RAPID_PASS_THROUGH" and p.accounts == ["A"])
    assert a.details["received_usd"] == pytest.approx(1000) and a.details["sent_usd"] == pytest.approx(1000)
    assert "within 1 h" in a.explanation


def test_holding_funds_longer_than_24h_is_not_rapid():
    ps, _ = detect_patterns(edges((1, "V", "A", 0, 1000), (2, "A", "B", 24 * H + 1, 1000)), 6)
    assert [p.accounts for p in ps if p.type == "RAPID_PASS_THROUGH"] == []


def test_rapid_window_is_inclusive_and_needs_80_percent():
    at_edge, _ = detect_patterns(edges((1, "V", "A", 0, 1000), (2, "A", "B", 24 * H, 800)), 6)
    assert [p.accounts for p in at_edge if p.type == "RAPID_PASS_THROUGH"] == [["A"]]
    too_little, _ = detect_patterns(edges((1, "V", "A", 0, 1000), (2, "A", "B", H, 799)), 6)
    assert [p.accounts for p in too_little if p.type == "RAPID_PASS_THROUGH"] == []


# ------------------------------------------------------------------ FAN_OUT / FAN_IN
def test_fan_out_needs_three_receivers_within_24h_inclusive():
    inside = edges((1, "A", "B", 0, 1), (2, "A", "C", 10 * H, 1), (3, "A", "D", 24 * H, 1))
    outside = edges((1, "A", "B", 0, 1), (2, "A", "C", 10 * H, 1), (3, "A", "D", 24 * H + 1, 1))
    assert "FAN_OUT" in types(detect_patterns(inside, 6)[0])
    assert "FAN_OUT" not in types(detect_patterns(outside, 6)[0])


def test_repeated_payments_to_one_receiver_count_once():
    ps, _ = detect_patterns(edges((1, "A", "B", 0, 1), (2, "A", "B", H, 1), (3, "A", "C", 2 * H, 1)), 6)
    assert "FAN_OUT" not in types(ps)


def test_fan_out_reports_the_account_once_with_all_window_transfers():
    rows = [(i, "A", f"R{i}", i * H, 10) for i in range(1, 5)] + [(9, "A", "R1", 300 * H, 10)]
    fan = [p for p in detect_patterns(edges(*rows), 6)[0] if p.type == "FAN_OUT"]
    assert len(fan) == 1
    assert fan[0].tx_ids == [1, 2, 3, 4]                  # tx 9 is days later: not in any 24 h window
    assert fan[0].details["max_distinct_in_24h"] == 4 and fan[0].details["counterparties"] == ["R1", "R2", "R3", "R4"]


def test_fan_in_at_b15_and_b12():
    _, b15 = bench_trace("B15")
    fan_in = [p for p in b15.patterns if p.type == "FAN_IN"]
    assert len(fan_in) == 1 and fan_in[0].accounts == ["D"] and fan_in[0].details["max_distinct_in_24h"] == 5
    assert "received suspected funds from 5 different accounts within 24 h" in fan_in[0].explanation


# ------------------------------------------------------------------ CYCLE
def test_cycle_must_respect_time():
    # Ring A->B (1 h), B->C (3 h), C->A (2 h): no rotation has increasing times, so no cycle.
    no_order = edges((1, "A", "B", H, 1), (2, "B", "C", 3 * H, 1), (3, "C", "A", 2 * H, 1))
    assert "CYCLE" not in types(detect_patterns(no_order, 6)[0])
    forwards = edges((1, "A", "B", H, 1), (2, "B", "A", 2 * H, 1))
    cyc = [p for p in detect_patterns(forwards, 6)[0] if p.type == "CYCLE"]
    assert len(cyc) == 1 and cyc[0].accounts == ["A", "B"] and cyc[0].tx_ids == [1, 2]


def test_cycle_rotation_starts_at_the_earliest_transfer_and_repeats_are_counted():
    rows = [(1, "B", "C", H, 1), (2, "C", "A", 2 * H, 1), (3, "A", "B", 3 * H, 1),
            (4, "B", "C", 4 * H, 1), (5, "C", "A", 5 * H, 1)]
    cyc = [p for p in detect_patterns(edges(*rows), 6)[0] if p.type == "CYCLE"]
    assert len(cyc) == 1
    assert cyc[0].accounts == ["B", "C", "A"] and cyc[0].tx_ids == [1, 2, 3]
    assert cyc[0].details["occurrences"] == 3              # B-C-A, C-A-B and A-B-C: the same ring


def test_cycle_longer_than_six_is_not_reported():
    ring = [f"N{i}" for i in range(7)]
    rows = [(i + 1, ring[i], ring[(i + 1) % 7], (i + 1) * H, 1) for i in range(7)]
    assert "CYCLE" not in types(detect_patterns(edges(*rows), 6)[0])
    assert "CYCLE" in types(detect_patterns(edges(*rows[:5], (6, "N5", "N0", 6 * H, 1)), 6)[0])


# ------------------------------------------------------------------ SPLIT_MERGE
def test_split_merge_needs_disjoint_middle_accounts():
    shared = edges((1, "A", "B", H, 1), (2, "A", "C", 2 * H, 1), (3, "B", "X", 3 * H, 1),
                   (4, "C", "X", 4 * H, 1), (5, "X", "D", 5 * H, 1), (6, "X", "D", 6 * H, 1))
    # A->D routes A-B-X-D and A-C-X-D share X: only one kept; A->X has 2 disjoint routes.
    sm = [p for p in detect_patterns(shared, 6)[0] if p.type == "SPLIT_MERGE"]
    assert [(p.details["source"], p.details["merge"]) for p in sm] == [("A", "X")]


def test_direct_transfer_is_not_a_split_merge_route():
    ps, _ = detect_patterns(edges((1, "A", "D", H, 1), (2, "A", "B", 2 * H, 1), (3, "B", "D", 3 * H, 1)), 6)
    assert "SPLIT_MERGE" not in types(ps)


def test_split_merge_routes_respect_the_hop_limit():
    long_routes = edges((1, "A", "B", H, 1), (2, "A", "C", 2 * H, 1), (3, "B", "B2", 3 * H, 1),
                        (4, "C", "C2", 4 * H, 1), (5, "B2", "D", 5 * H, 1), (6, "C2", "D", 6 * H, 1))
    assert "SPLIT_MERGE" in types(detect_patterns(long_routes, 3)[0])
    assert "SPLIT_MERGE" not in types(detect_patterns(long_routes, 2)[0])


def test_b03_split_merge_explanation():
    _, b03 = bench_trace("B03")
    sm = next(p for p in b03.patterns if p.type == "SPLIT_MERGE")
    assert sm.accounts == ["A", "B", "C", "D"]
    assert sm.explanation == "Funds split from A into 2 routes that re-joined at D within 3 h."


def test_search_cap_raises_a_flag(monkeypatch):
    monkeypatch.setattr(detect.config, "PATTERN_PATH_CAP", 3)
    rows = [(i, "A", f"B{i}", i * H, 1) for i in range(1, 4)] + [(10 + i, f"B{i}", "D", (10 + i) * H, 1) for i in range(1, 4)]
    _, flags = detect_patterns(edges(*rows), 6)
    assert {f.code for f in flags} == {"PATTERN_SEARCH_TRUNCATED"}


def test_patterns_are_deterministic_and_ordered():
    _, first = bench_trace("B12")
    _, again = bench_trace("B12")
    assert [p.model_dump() for p in first.patterns] == [p.model_dump() for p in again.patterns]
    assert types(first.patterns) == ["FAN_OUT", "FAN_IN", "SPLIT_MERGE", "RAPID_PASS_THROUGH",
                                     "RAPID_PASS_THROUGH", "RAPID_PASS_THROUGH", "RAPID_PASS_THROUGH"]


def test_every_pattern_refers_to_traced_edges_only():
    """D24: exit edges never appear in a pattern (B13: A->E is a size-cap exit)."""
    for path in case_paths():
        bench = BenchmarkCase(load_case(path))
        for m in Method:
            r = trace(bench.store, bench.params(m))
            traced = {e.tx_id for e in r.edges}
            for p in r.patterns:
                assert set(p.tx_ids) <= traced and p.explanation, (path.stem, p)


# ------------------------------------------------------------------ sensitivity
def sens(case_id):
    bench = BenchmarkCase(load_case(next(p for p in case_paths() if p.stem == case_id)))
    return sensitivity(bench.store, bench.params(Method.PROPORTIONAL))


def test_sensitivity_b02_account_b_range():
    """Report TC11: B receives 10,000 / 5,000 / 15,000 (Prop / FIFO / SF)."""
    s = sens("B02")
    b = next(a for a in s.ranges.accounts if a.account == "B")
    assert b.held.values == pytest.approx({"proportional": 10_000, "fifo": 5_000, "suspected_first": 15_000})
    assert (b.held.min, b.held.min_methods) == (pytest.approx(5_000), ["fifo"])
    assert (b.held.max, b.held.max_methods) == (pytest.approx(15_000), ["suspected_first"])
    # Total held is 20,000 under every method (nothing left the trace): a zero-width range with ties.
    assert s.ranges.total_held.min == pytest.approx(20_000) == s.ranges.total_held.max
    assert s.ranges.total_held.min_methods == ["proportional", "fifo", "suspected_first"]


def test_sensitivity_b10_account_not_reached_holds_zero():
    s = sens("B10")
    b = next(a for a in s.ranges.accounts if a.account == "B")
    assert b.held.values == pytest.approx({"proportional": 500, "fifo": 0, "suspected_first": 0})
    assert b.held.min_methods == ["fifo", "suspected_first"] and b.held.max_methods == ["proportional"]


def test_sensitivity_b11_total_held_differs_by_method():
    s = sens("B11")
    assert s.ranges.total_held.values["proportional"] == pytest.approx(1000 - 0.5)   # 0.5 below threshold
    assert s.ranges.total_held.values["suspected_first"] == pytest.approx(1000)
    assert [r.summary.conservation_check for r in (s.proportional, s.fifo, s.suspected_first)] == ["PASS"] * 3
    assert s.ranges.accounts[0].held.max >= s.ranges.accounts[-1].held.max          # biggest first


def test_sensitivity_runs_have_identical_parameters_except_method():
    s = sens("B13")
    params = [dict(r.params) for r in (s.proportional, s.fifo, s.suspected_first)]
    assert [p.pop("method") for p in params] == ["PROPORTIONAL", "FIFO", "SUSPECTED_FIRST"]
    assert params[0] == params[1] == params[2]
