"""E1 Attribution correctness (06 §2): every benchmark case x 3 methods.

It uses exactly the comparison of the M2 gate test (analytics/tests/test_benchmark.py): held amounts,
exit buckets, truncated, every trace and exit edge (tolerance 1e-6), the expected patterns and flags,
plus the money-conservation invariant. The answer keys come from the independent reference tracer
(benchmark/reference/ref_tracer.py) and are never edited.

Second table: B02, B10 and B11 under the three methods, to show WHY the sensitivity range matters.
"""
import sys

from fraudtrace import config
from fraudtrace.eval.common import fmt, write_json, write_table
from fraudtrace.tracing.engine import trace

sys.path.insert(0, str(config.REPO_ROOT / "analytics" / "tests"))      # reuse the gate's comparison code
from benchmark_adapter import METHODS, BenchmarkCase, case_paths, load_case  # noqa: E402
from test_benchmark import TOL, differences, engine_view, pattern_view, same_patterns  # noqa: E402
from trace_checks import assert_invariants  # noqa: E402

COMPARE_CASES = ["B02", "B10", "B11"]
METHOD_LABEL = {"proportional": "Proportional", "fifo": "FIFO", "suspected_first": "Suspected-first"}


def run() -> dict:
    rows, compare = [], []
    for path in case_paths():
        case = load_case(path)
        for key, method in METHODS.items():
            bench = BenchmarkCase(case)
            result = trace(bench.store, bench.params(method))
            diffs = differences(case["expected"][key], engine_view(bench, result))
            try:
                assert_invariants(result, abs_tol=TOL)
                invariants = True
            except AssertionError:
                invariants = False
            patterns_ok = same_patterns(case["expected_patterns"], pattern_view(bench, result))
            codes = {f.code for f in result.flags}
            flags_ok = all(f in codes for f in case.get("expected_flags", []))
            rows.append({"case": case["id"], "name": case["name"], "method": METHOD_LABEL[key],
                         "amounts_match": not diffs, "differences": len(diffs), "patterns_match": patterns_ok,
                         "flags_match": flags_ok, "conservation": result.summary.conservation_check,
                         "invariants": invariants, "exact_match": not diffs and patterns_ok and flags_ok})
            if case["id"] in COMPARE_CASES:
                s, a0 = result.summary, result.summary.source_amount_usd
                held = {n.account: n.held_attributed_usd for n in result.nodes if n.held_attributed_usd > 1e-9}
                compare.append({"case": case["id"], "name": case["name"], "method": METHOD_LABEL[key],
                                "held_per_account": ", ".join(f"{a} {fmt(v, 1)}" for a, v in sorted(held.items())),
                                "accounts_reached": s.accounts, "below_threshold_exit": s.exited_below_threshold_usd,
                                "victim_amount": a0})

    n = len(rows)
    summary = {
        "items": n, "cases": len({r["case"] for r in rows}), "methods": 3,
        "exact_match_rate": sum(r["exact_match"] for r in rows) / n,
        "conservation_pass_rate": sum(r["conservation"] == "PASS" for r in rows) / n,
        "invariants_pass_rate": sum(r["invariants"] for r in rows) / n,
        "failures": [f"{r['case']} {r['method']}" for r in rows if not (r["exact_match"] and r["invariants"])],
    }
    caption = ["E1 Benchmark attribution correctness: production engine vs answer keys (tolerance 1e-6)",
               f"{summary['cases']} hand-built cases (B01–B15, B07 has two variants) × 3 methods = {n} traces; "
               "parameters as stored in each case file (defaults otherwise)",
               "Answer keys from the independent reference tracer benchmark/reference/ref_tracer.py; never edited",
               f"Exact match: {summary['exact_match_rate']:.0%}; conservation PASS: {summary['conservation_pass_rate']:.0%}; "
               f"all invariants: {summary['invariants_pass_rate']:.0%}",
               "Hand-built data, not the IBM dataset (no data version applies)"]
    write_table("e1_benchmark", rows, ["case", "name", "method", "exact_match", "amounts_match", "differences",
                                       "patterns_match", "flags_match", "conservation", "invariants"], caption)
    write_table("e1_method_differences", compare,
                ["case", "name", "method", "victim_amount", "held_per_account", "accounts_reached", "below_threshold_exit"],
                ["E1 How the allocation methods differ on three benchmark cases (USD)",
                 "B02 mixed balance: A already held 10,000 of its own money, received 20,000 from the victim V, sent 15,000 to B",
                 "B10 downstream mixing: B received 1,000 victim money and 3,000 unrelated money, then sent 2,000 to C",
                 "B11 below threshold: B held 99,000 of its own, received 1,000 from V, sent 50 to C (follow threshold 1 USD)",
                 "Same transactions, same parameters; only the allocation assumption changes"], digits=1)
    write_json("e1_summary", summary)
    return summary


if __name__ == "__main__":
    print(run())
