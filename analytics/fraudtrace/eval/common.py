"""Shared helpers for the evaluation: output tables (CSV + markdown with a caption), charts,
percentiles and the context every table must state (06 §3: data version, parameters, method,
number of items, synthetic-data caveat).
"""
import csv
import json
import math
import platform
import statistics
import subprocess
import sys
import textwrap
from pathlib import Path

import matplotlib

matplotlib.use("Agg")                       # draw to files only, no window
import matplotlib.pyplot as plt  # noqa: E402

from fraudtrace import config  # noqa: E402

RESULTS = config.RESULTS_DIR
SYNTHETIC = "Synthetic data (IBM AML HI-Small, AMLworld); results do not transfer directly to real bank data."
VICTIM_ASSUMPTION = ("Source = the SIMULATED victim payment of each attempt (03 §7, D38 + D46): a simulation "
                     "assumption, because the dataset has no victims.")
DEFAULT_PARAMS = (f"defaults: window {config.TRACE_WINDOW_HOURS} h, hop limit {config.TRACE_HOP_LIMIT}, follow threshold "
                  f"max({config.TRACE_MIN_FOLLOW_FLOOR_USD:g} USD, {config.TRACE_MIN_FOLLOW_FRACTION:.1%} of the source), "
                  f"max {config.TRACE_MAX_ACCOUNTS} accounts, opening balance {config.TRACE_OPENING_BALANCE_MODE}")
METHOD_NAMES = {"PROPORTIONAL": "Proportional", "FIFO": "FIFO", "SUSPECTED_FIRST": "Suspected-first"}


def data_version(con) -> str:
    return con.execute("SELECT value FROM build_manifest WHERE key = 'data_version'").fetchone()[0]


def short_version(version: str) -> str:
    return version[:12]


# ------------------------------------------------------------------ statistics
def percentile(values, q: float) -> float:
    """Nearest-rank percentile (the same definition as `make latency`)."""
    ordered = sorted(values)
    rank = max(1, math.ceil(len(ordered) * q / 100))
    return ordered[rank - 1]


def timing_stats(ms: list) -> dict:
    return {"n": len(ms), "p50_ms": round(percentile(ms, 50), 1), "p95_ms": round(percentile(ms, 95), 1),
            "max_ms": round(max(ms), 1), "mean_ms": round(statistics.fmean(ms), 1)}


def mean_or_none(values):
    values = [v for v in values if v is not None]
    return statistics.fmean(values) if values else None


def median_or_none(values):
    values = [v for v in values if v is not None]
    return statistics.median(values) if values else None


# ------------------------------------------------------------------ machine
def machine() -> dict:
    """The hardware the numbers were measured on (E5 must state it)."""
    info = {"platform": platform.platform(), "machine": platform.machine(), "python": platform.python_version()}
    if sys.platform == "darwin":
        def sysctl(name):
            return subprocess.run(["sysctl", "-n", name], capture_output=True, text=True).stdout.strip()
        info.update(model=sysctl("hw.model"), cpu=sysctl("machdep.cpu.brand_string"), cpu_cores=sysctl("hw.ncpu"),
                    performance_cores=sysctl("hw.perflevel0.physicalcpu"),
                    ram_gb=round(int(sysctl("hw.memsize") or 0) / 2**30, 1))
    else:
        with open("/proc/meminfo") as f:
            info["ram_gb"] = round(int(f.readline().split()[1]) / 2**20, 1)
    return info


# ------------------------------------------------------------------ output
def fmt(v, digits: int = 3) -> str:
    if v is None:
        return "–"
    if isinstance(v, bool):
        return "yes" if v else "no"
    if isinstance(v, int):
        return f"{v:,}"
    if isinstance(v, float):
        if digits == 0:
            return f"{v:,.0f}" if v.is_integer() else f"{v:,.1f}"
        if math.isnan(v):
            return "–"
        return f"{v:,.{digits}f}"
    return str(v)


def write_table(name: str, rows: list, columns: list, caption: list, digits: int = 3, headers: dict = None,
                col_digits: dict = None, markdown: bool = True) -> Path:
    """Write results/<name>.csv (all digits) and results/<name>.md (rounded, with a caption that
    states what, data version, parameters and counts)."""
    RESULTS.mkdir(exist_ok=True)
    with open(RESULTS / f"{name}.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(columns)
        for r in rows:
            w.writerow(["" if r.get(c) is None else r.get(c) for c in columns])
    if not markdown:                      # long per-item tables: CSV only
        (RESULTS / f"{name}.md").unlink(missing_ok=True)
        return RESULTS / f"{name}.csv"
    headers = headers or {}
    lines = [f"**{caption[0]}**", ""] + [f"- {c}" for c in caption[1:]] + [""]
    lines.append("| " + " | ".join(headers.get(c, c) for c in columns) + " |")
    lines.append("|" + "---|" * len(columns))
    for r in rows:
        lines.append("| " + " | ".join(fmt(r.get(c), (col_digits or {}).get(c, digits)) for c in columns) + " |")
    path = RESULTS / f"{name}.md"
    path.write_text("\n".join(lines) + "\n")
    return path


def write_json(name: str, obj) -> Path:
    RESULTS.mkdir(exist_ok=True)
    path = RESULTS / f"{name}.json"
    path.write_text(json.dumps(obj, indent=2, default=float) + "\n")
    return path


def save_chart(fig, name: str, footnote: str) -> Path:
    """Every chart carries the data caveat in small print at the bottom."""
    width_chars = int(fig.get_figwidth() * 17)            # about 17 small characters per inch
    lines = textwrap.wrap(footnote, width_chars)
    fig.text(0.01, 0.005, "\n".join(lines), fontsize=7, color="#64748b", ha="left", va="bottom")
    fig.tight_layout(rect=(0, 0.035 * len(lines) + 0.01, 1, 1))
    path = RESULTS / f"{name}.png"
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path
