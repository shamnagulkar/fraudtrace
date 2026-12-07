"""Trace latency through the API (M4 definition of done; NFR1: p95 <= 5 s on an 8 GB laptop).

`make latency` sends POST /trace (default parameters, so patterns included) for 100 fixed sources
and writes results/m4_trace_latency.json. Requests go through the real FastAPI app in-process
(parameter validation, engine, patterns, JSON serialization); only the localhost socket is left
out, which adds about a millisecond.

Sources (fixed seed): 50 simulated victim payments of laundering attempts (D38; ground truth is
used only to choose sources, never in the request) + 50 random non-self transactions.
Sensitivity (3 traces) is timed on the same sources. One extra warm-up request is not counted.
"""
import json
import platform
import random
import secrets
import statistics
import subprocess
import sys
import time
import warnings

warnings.filterwarnings("ignore", "Using `httpx` with `starlette.testclient`")   # harmless, see pyproject
from fastapi.testclient import TestClient  # noqa: E402

from fraudtrace import config
from fraudtrace.api.main import create_app
from fraudtrace.data.victim_payment import RULE_FALLBACK_START, all_victim_payments
from fraudtrace.tracing import store as store_mod

SEED = 2026
OUT = config.REPO_ROOT / "results" / "m4_trace_latency.json"


def choose_sources(con) -> list:
    rng = random.Random(SEED)
    inflow = sorted(p.source_tx_id for p in all_victim_payments(con) if p.rule != RULE_FALLBACK_START)
    picked = [("attempt_victim_payment", s) for s in rng.sample(inflow, 50)]
    n_tx, = con.execute("SELECT count(*) FROM transactions").fetchone()
    seen = {s for _, s in picked}
    while len(picked) < 100:
        tx_id = rng.randint(1, n_tx)
        is_self, = con.execute("SELECT is_self FROM transactions WHERE tx_id = ?", [tx_id]).fetchone()
        if not is_self and tx_id not in seen:
            picked.append(("random_transaction", tx_id))
            seen.add(tx_id)
    return picked


def percentile(values: list, q: float) -> float:
    """Nearest-rank percentile: the smallest value with at least q% of the values at or below it."""
    ordered = sorted(values)
    rank = max(1, -(-len(ordered) * q // 100))            # ceil(n * q / 100)
    return ordered[int(rank) - 1]


def stats(ms: list) -> dict:
    return {"n": len(ms), "p50_ms": round(percentile(ms, 50), 1), "p95_ms": round(percentile(ms, 95), 1),
            "max_ms": round(max(ms), 1), "mean_ms": round(statistics.fmean(ms), 1)}


def machine() -> dict:
    info = {"platform": platform.platform(), "machine": platform.machine(), "python": platform.python_version()}
    if sys.platform == "darwin":
        def sysctl(name):
            return subprocess.run(["sysctl", "-n", name], capture_output=True, text=True).stdout.strip()
        info.update(model=sysctl("hw.model"), cpu=sysctl("machdep.cpu.brand_string"),
                    cpu_cores=sysctl("hw.ncpu"), ram_gb=round(int(sysctl("hw.memsize") or 0) / 2**30, 1))
    else:
        with open("/proc/meminfo") as f:
            info["ram_gb"] = round(int(f.readline().split()[1]) / 2**20, 1)
    return info


def timed_post(client, path: str, body: dict, headers: dict) -> tuple:
    t0 = time.perf_counter()
    resp = client.post(path, json=body, headers=headers)
    elapsed = (time.perf_counter() - t0) * 1000
    resp.raise_for_status()
    return elapsed, resp.json()


def main() -> int:
    con = store_mod.connect()
    sources = choose_sources(con)
    con.close()
    key = secrets.token_hex(32)
    headers = {config.API_KEY_HEADER: key}
    trace_ms, engine_ms, sens_ms, rows = [], [], [], []
    with TestClient(create_app(internal_key=key)) as client:
        timed_post(client, "/trace", {"source_tx_id": sources[0][1]}, headers)          # warm-up, not counted
        for group, tx_id in sources:
            ms, body = timed_post(client, "/trace", {"source_tx_id": tx_id}, headers)
            s_ms, _ = timed_post(client, "/trace/sensitivity", {"source_tx_id": tx_id}, headers)
            s = body["summary"]
            trace_ms.append(ms)
            engine_ms.append(s["runtime_ms"])
            sens_ms.append(s_ms)
            rows.append({"group": group, "source_tx_id": tx_id, "request_ms": round(ms, 1),
                         "engine_runtime_ms": s["runtime_ms"], "sensitivity_ms": round(s_ms, 1),
                         "accounts": s["accounts"], "edges": s["edges"], "patterns": len(body["patterns"]),
                         "truncated": s["truncated"]})
    result = {
        "what": "POST /trace with default parameters (patterns included), in-process through the FastAPI app",
        "nfr1_target": "p95 <= 5000 ms on an 8 GB laptop",
        "engine_version": config.ENGINE_VERSION, "data_version": None,          # filled below
        "params": "defaults: PROPORTIONAL, 120 h, hop limit 6, threshold max(1 USD, 0.1% a0), 300 accounts, ESTIMATED",
        "machine": machine(),
        "trace_request": stats(trace_ms),
        "trace_engine_runtime": stats(engine_ms),
        "sensitivity_request": stats(sens_ms),
        "by_group": {g: stats([r["request_ms"] for r in rows if r["group"] == g])
                     for g in ("attempt_victim_payment", "random_transaction")},
        "trace_size": {"accounts_max": max(r["accounts"] for r in rows), "edges_max": max(r["edges"] for r in rows),
                       "accounts_median": statistics.median(r["accounts"] for r in rows),
                       "truncated": sum(r["truncated"] for r in rows)},
        "runs": rows,
    }
    con = store_mod.connect()
    result["data_version"] = store_mod.TransactionStore(con).data_version()
    con.close()
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({k: v for k, v in result.items() if k != "runs"}, indent=2))
    print(f"wrote {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
