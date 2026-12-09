"""E5 Performance (06 §2) on this machine (its hardware is written into every table).

  - trace and sensitivity latency, p50/p95/max over the 100 fixed sources of `make latency`
    (50 simulated victim payments + 50 random transactions), through the real FastAPI app in-process;
  - NFR4 reproducibility: the same 100 traces run twice give identical results (runtime excluded);
  - /risk/explain for 100 traced edges: one request with 100 tx_ids (20 repeats) and 100 single requests;
  - report generation: the PDF rendering of all 100 real traces (with sensitivity runs and risk
    reasons) by the backend's ReportPdf, via a JUnit benchmark that only `make eval` runs;
  - DuckDB build time, peak memory and file size: a fresh build into a scratch file under data/eval/,
    whose data_version must equal the live database's (deleted afterwards).
The analytics service and the demo backend may be running meanwhile; they are idle, so they do not
change the timings much, but the numbers are for a normal working laptop, not an empty machine.
"""
import json
import os
import random
import re
import secrets
import shutil
import subprocess
import sys
import time
import warnings

import matplotlib.pyplot as plt

warnings.filterwarnings("ignore", "Using `httpx` with `starlette.testclient`")
from fastapi.testclient import TestClient  # noqa: E402

from fraudtrace import config  # noqa: E402
from fraudtrace.api.latency import choose_sources  # noqa: E402
from fraudtrace.api.main import create_app  # noqa: E402
from fraudtrace.eval.common import (DEFAULT_PARAMS, SYNTHETIC, data_version, machine, save_chart, short_version,  # noqa: E402
                                    timing_stats, write_json, write_table)
from fraudtrace.tracing import store as store_mod  # noqa: E402

EVAL_DIR = config.REPO_ROOT / "data" / "eval"              # git-ignored scratch space
REPORT_INPUTS = EVAL_DIR / "report_inputs"
SEED = 2026
EXPLAIN_REPEATS = 20


def timed(fn):
    t = time.perf_counter()
    out = fn()
    return (time.perf_counter() - t) * 1000, out


def without_runtime(result: dict) -> dict:
    r = json.loads(json.dumps(result))
    r["summary"].pop("runtime_ms", None)
    return r


def api_measurements(sources: list) -> dict:
    key = secrets.token_hex(32)
    h = {config.API_KEY_HEADER: key}
    shutil.rmtree(REPORT_INPUTS, ignore_errors=True)
    REPORT_INPUTS.mkdir(parents=True)
    trace_ms, engine_ms, sens_ms, explain_trace_ms, collect_ms, same, edge_pool, sizes = [], [], [], [], [], 0, set(), []
    with TestClient(create_app(internal_key=key)) as client:
        def post(path, body):
            r = client.post(path, json=body, headers=h)
            r.raise_for_status()
            return r.json()
        post("/trace", {"source_tx_id": sources[0][1]})                       # warm-up, not counted
        post("/risk/explain", {"tx_ids": [sources[0][1]]})
        for i, (_, tx) in enumerate(sources):
            ms, result = timed(lambda: post("/trace", {"source_tx_id": tx}))
            trace_ms.append(ms)
            engine_ms.append(result["summary"]["runtime_ms"])
            sizes.append((result["summary"]["accounts"], result["summary"]["edges"]))
            ms, sens = timed(lambda: post("/trace/sensitivity", {"source_tx_id": tx}))
            sens_ms.append(ms)
            again = post("/trace", {"source_tx_id": tx})
            same += without_runtime(again) == without_runtime(result)
            # What the backend collects for a report: risk reasons of the trace's edges + the source record.
            tx_ids = sorted({e["tx_id"] for e in result["edges"] + result["exit_edges"]})[:config.RISK_EXPLAIN_MAX_TX]
            ms_explain, risk = timed(lambda: post("/risk/explain", {"tx_ids": tx_ids}))
            ms_source, record = timed(lambda: client.get(f"/transactions/{tx}", headers=h).json())
            explain_trace_ms.append(ms_explain)
            collect_ms.append(ms_explain + ms_source)
            edge_pool |= {e["tx_id"] for e in result["edges"] if e["status"] == "TRACED"}
            (REPORT_INPUTS / f"trace_{i:03d}.json").write_text(json.dumps(
                {"result": result, "sensitivity": sens, "risk": risk, "source_record": record}))

        hundred = sorted(random.Random(SEED).sample(sorted(edge_pool), 100))
        batch_ms = [timed(lambda: post("/risk/explain", {"tx_ids": hundred}))[0] for _ in range(EXPLAIN_REPEATS)]
        single_ms = [timed(lambda: post("/risk/explain", {"tx_ids": [t]}))[0] for t in hundred]
    return {"trace": trace_ms, "engine": engine_ms, "sensitivity": sens_ms, "explain_trace": explain_trace_ms,
            "collect": collect_ms, "explain_100_batch": batch_ms, "explain_single": single_ms,
            "reproducible": same, "sizes": sizes, "edge_pool": len(edge_pool)}


def report_rendering() -> dict:
    """Run the JUnit benchmark (backend) on the saved inputs; JAVA_HOME comes from the Makefile."""
    cmd = ["./mvnw", "-B", "-ntp", "-q", "test", "-Dtest=ReportTimingBenchmark", "-Dsurefire.failIfNoSpecifiedTests=false",
           f"-Dfraudtrace.eval.dir={REPORT_INPUTS}"]
    done = subprocess.run(cmd, cwd=config.REPO_ROOT / "backend", capture_output=True, text=True)
    if done.returncode != 0:
        raise RuntimeError("report benchmark failed:\n" + done.stdout[-3000:] + done.stderr[-2000:])
    return json.loads((REPORT_INPUTS / "report_timing.json").read_text())


def duckdb_build(live_version: str) -> dict:
    """Fresh build of the database into a scratch file: wall time, peak memory, size, same data_version?"""
    target = EVAL_DIR / "build_check" / "fraudtrace.duckdb"
    shutil.rmtree(target.parent, ignore_errors=True)
    target.parent.mkdir(parents=True)
    cmd = [sys.executable, "-m", "fraudtrace.data.ingest", "--db", str(target)]
    timer = ["/usr/bin/time", "-l"] if sys.platform == "darwin" else ["/usr/bin/time", "-v"]
    t = time.perf_counter()
    done = subprocess.run(timer + cmd, capture_output=True, text=True, cwd=config.REPO_ROOT,
                          env={**os.environ, "PYTHONPATH": str(config.REPO_ROOT / "analytics")})
    wall = time.perf_counter() - t
    if done.returncode != 0:
        raise RuntimeError("DuckDB build failed:\n" + done.stderr[-3000:])
    if sys.platform == "darwin":
        peak = int(re.search(r"(\d+)\s+maximum resident set size", done.stderr).group(1)) / 2**30          # bytes
    else:
        peak = int(re.search(r"Maximum resident set size \(kbytes\): (\d+)", done.stderr).group(1)) / 2**20
    size = target.stat().st_size
    con = store_mod.connect(target)
    version = data_version(con)
    con.close()
    shutil.rmtree(target.parent, ignore_errors=True)
    return {"build_s": round(wall, 1), "peak_memory_gb": round(peak, 2), "file_mb": round(size / 1e6),
            "data_version": version, "same_data_version_as_live": version == live_version}


def run(con=None) -> dict:
    t0 = time.perf_counter()
    con = con or store_mod.connect()
    version = data_version(con)
    sources = choose_sources(con)
    live_mb = round(config.DUCKDB_PATH.stat().st_size / 1e6)
    con.close()                     # the API app and the build open their own connections

    hw = machine()
    m = api_measurements(sources)
    rep = report_rendering()
    render = [r["render_ms"] for r in rep["runs"]]
    build = duckdb_build(version)

    hw_text = (f"{hw.get('cpu', hw['machine'])} ({hw.get('cpu_cores', '?')} cores), {hw.get('ram_gb')} GB RAM, "
               f"{hw.get('model', '')}, {hw['platform']}, Python {hw['python']}, Java {rep['java']}")
    rows = [
        {"measurement": "Trace request (POST /trace, patterns included)", **timing_stats(m["trace"]), "target": "NFR1 p95 ≤ 5,000 ms"},
        {"measurement": "  of which engine runtime", **timing_stats(m["engine"]), "target": ""},
        {"measurement": "Sensitivity request (3 methods)", **timing_stats(m["sensitivity"]), "target": ""},
        {"measurement": "Risk explain, 100 edges in one request", **timing_stats(m["explain_100_batch"]), "target": ""},
        {"measurement": "Risk explain, one edge per request", **timing_stats(m["explain_single"]), "target": ""},
        {"measurement": "Risk explain, all edges of a trace", **timing_stats(m["explain_trace"]), "target": ""},
        {"measurement": "Report: collect inputs (explain + source record)", **timing_stats(m["collect"]), "target": ""},
        {"measurement": "Report: PDF rendering (with sensitivity)", **timing_stats(render), "target": "NFR3 ≤ 5,000 ms"},
        {"measurement": "Report: collect + render (sum of p95s, upper bound)",
         "n": len(render), "p95_ms": round(timing_stats(m["collect"])["p95_ms"] + timing_stats(render)["p95_ms"], 1),
         "target": "NFR3 ≤ 5,000 ms"},
    ]
    write_table("e5_latency", rows, ["measurement", "n", "p50_ms", "p95_ms", "max_ms", "mean_ms", "target"],
                ["E5 Latency on the development laptop (milliseconds)",
                 f"Hardware: {hw_text}",
                 f"100 fixed sources (seed 2026, as `make latency`): 50 simulated victim payments + 50 random non-self "
                 f"transactions; {DEFAULT_PARAMS}; method Proportional; one warm-up request not counted",
                 "Requests go through the real FastAPI app in-process (validation, engine, patterns, JSON); the "
                 "localhost socket and the Spring Boot hop are left out (a few ms)",
                 f"Risk explain: 100 random traced edges from these traces ({m['edge_pool']} available), {EXPLAIN_REPEATS} "
                 "repeats of the 100-edge request; the API allows up to 500 tx_ids per request",
                 f"PDF rendering: ReportPdf (OpenPDF) on the same 100 real traces, {rep['warm_up_renders_not_counted']} "
                 "warm-up renders not counted; the 'collect' step is the analytics calls the backend makes",
                 f"Data version {short_version(version)}…; nearest-rank percentiles"], digits=1)
    pages = sorted(r["pages"] for r in rep["runs"])
    other = [
        {"measurement": "NFR4 reproducibility: identical trace result on a second run", "value": f"{m['reproducible']} / {len(sources)}"},
        {"measurement": "Trace size: accounts (median / max)", "value": f"{sorted(a for a, _ in m['sizes'])[len(m['sizes']) // 2]} / {max(a for a, _ in m['sizes'])}"},
        {"measurement": "Trace size: traced edges (median / max)", "value": f"{sorted(e for _, e in m['sizes'])[len(m['sizes']) // 2]} / {max(e for _, e in m['sizes'])}"},
        {"measurement": "Report PDF pages (median / max)", "value": f"{pages[len(pages) // 2]} / {pages[-1]}"},
        {"measurement": "Report PDF size, KB (median / max)",
         "value": f"{sorted(r['bytes'] for r in rep['runs'])[len(pages) // 2] // 1024} / {max(r['bytes'] for r in rep['runs']) // 1024}"},
        {"measurement": "DuckDB build from the raw CSVs (make data, without verify)", "value": f"{build['build_s']} s"},
        {"measurement": "DuckDB build peak memory (whole process; DuckDB capped at 3 GB)", "value": f"{build['peak_memory_gb']} GB"},
        {"measurement": "DuckDB file after the build", "value": f"{build['file_mb']:,} MB"},
        {"measurement": "DuckDB file with risk features and scores (after make train)", "value": f"{live_mb:,} MB"},
        {"measurement": "Fresh build has the same data_version as the live database", "value": "yes" if build["same_data_version_as_live"] else "NO"},
    ]
    write_table("e5_other", other, ["measurement", "value"],
                ["E5 Reproducibility, sizes and the database build", f"Hardware: {hw_text}",
                 f"Raw data: IBM AML HI-Small (3 files); data version {short_version(version)}…", SYNTHETIC])

    fig, axes = plt.subplots(1, 3, figsize=(11, 3.6))
    for ax, (vals, title) in zip(axes, [(m["trace"], "Trace request"), (m["sensitivity"], "Sensitivity (3 methods)"),
                                        (render, "Report PDF rendering")]):
        ax.hist(vals, bins=25, color="#2557c7")
        ax.axvline(timing_stats(vals)["p95_ms"], color="#e8710a", ls="--", label=f"p95 {timing_stats(vals)['p95_ms']:.0f} ms")
        ax.set_title(title, fontsize=10)
        ax.set_xlabel("ms")
        ax.legend(fontsize=8)
    fig.suptitle(f"E5 Latency over 100 sources — {hw.get('cpu', '')}, {hw.get('ram_gb')} GB RAM", fontsize=11)
    save_chart(fig, "e5_latency", f"{SYNTHETIC} Data {short_version(version)}.")

    summary = {"machine": hw, "data_version": version, "trace": timing_stats(m["trace"]),
               "engine": timing_stats(m["engine"]), "sensitivity": timing_stats(m["sensitivity"]),
               "explain_100_batch": timing_stats(m["explain_100_batch"]), "explain_single": timing_stats(m["explain_single"]),
               "report_collect": timing_stats(m["collect"]), "report_render": timing_stats(render),
               "reproducible_traces": m["reproducible"], "duckdb_build": build, "duckdb_live_mb": live_mb,
               "runtime_s": round(time.perf_counter() - t0, 1)}
    write_json("e5_summary", summary)
    return summary


if __name__ == "__main__":
    print(json.dumps(run(), indent=2, default=str))
