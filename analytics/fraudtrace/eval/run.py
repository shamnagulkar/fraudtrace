"""`make eval`: run every evaluation experiment and write results/ (06 §2, milestone M10).

Needs: the DuckDB database (`make data`) and the trained risk model (`make train`: E4 reads its
validation choices from results/risk_metrics.json, E5 times /risk/explain) and, for E6, the
message checker (`make train-message`). Everything here is deterministic (fixed seeds), so
running it again gives the same tables; only the E5 timings vary a little.

    python -m fraudtrace.eval.run            # all
    python -m fraudtrace.eval.run e2 e3      # some
"""
import json
import sys
import time

from fraudtrace import config
from fraudtrace.eval import e1_benchmark, e2_chains, e3_patterns, e4_risk, e5_performance, e6_messages

EXPERIMENTS = {"e1": e1_benchmark.run, "e2": e2_chains.run, "e3": e3_patterns.run, "e4": e4_risk.run,
               "e5": e5_performance.run, "e6": e6_messages.run}


def check_inputs() -> None:
    missing = [what for what, path in [("make data", config.DUCKDB_PATH),
                                       ("make train", config.RESULTS_DIR / "risk_metrics.json"),
                                       ("make train", config.MODELS_DIR / "risk_model_B.json"),
                                       ("make train-message", config.MODELS_DIR / config.MESSAGE_MODEL_FILE)]
               if not path.exists()]
    if missing:
        raise SystemExit("Missing inputs; run first: " + ", ".join(dict.fromkeys(missing)))


def main(argv=None) -> int:
    names = (argv if argv is not None else sys.argv[1:]) or list(EXPERIMENTS)
    unknown = [n for n in names if n not in EXPERIMENTS]
    if unknown:
        raise SystemExit(f"unknown experiment(s) {unknown}; choose from {list(EXPERIMENTS)}")
    check_inputs()
    timings = {}
    for name in names:
        print(f"{name.upper()} ...", flush=True)
        t = time.perf_counter()
        EXPERIMENTS[name]()
        timings[name] = round(time.perf_counter() - t, 1)
        print(f"{name.upper()} done in {timings[name]} s", flush=True)
    print(json.dumps({"timings_s": timings, "results": str(config.RESULTS_DIR)}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
