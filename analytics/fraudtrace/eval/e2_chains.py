"""E2 Chain recovery on the 370 IBM laundering attempts (06 §2).

For every attempt: source = its simulated victim payment (D38 + D46, a SIMULATION ASSUMPTION).
Ground truth = the attempt transactions reachable from the entry account at the source time
(chains.reachable). We run the default trace with each method and measure, per attempt:
  edge recall     = reachable attempt transactions that appear as traced edges / reachable ones
  account recall  = the same for accounts
  trace size      = accounts and traced edges (the investigator's workload)
  laundering share= TRACED edges labelled laundering / all TRACED edges
  attributed share= attributed USD on this attempt's TRACED edges / attributed USD on all TRACED edges
then average by typology, by victim-payment rule and by method. Baseline: naive BFS (chains.naive_bfs).
Sweep: window {24, 72, 120, 168} h x hop limit {3, 6, 10}, Proportional. The defaults are NOT changed
here; the sweep only reports the evidence (D8: re-check, ask before changing).

Per-attempt results are kept in results/e2_attempts.csv so every average can be re-checked.
"""
import statistics
import time
from collections import defaultdict

import matplotlib.pyplot as plt
import numpy as np

from fraudtrace import config
from fraudtrace.data.victim_payment import RULES
from fraudtrace.eval.chains import POS_FACTOR, load_attempts, naive_bfs, reachable
from fraudtrace.eval.common import (DEFAULT_PARAMS, METHOD_NAMES, SYNTHETIC, VICTIM_ASSUMPTION, data_version,
                                    mean_or_none, median_or_none, save_chart, short_version, write_json, write_table)
from fraudtrace.tracing import store as store_mod
from fraudtrace.tracing.engine import trace
from fraudtrace.tracing.models import EdgeStatus, Method, TraceParams
from fraudtrace.tracing.timefmt import iso_from_minutes

METHODS = [Method.PROPORTIONAL, Method.FIFO, Method.SUSPECTED_FIRST]
SWEEP_WINDOWS = [24, 72, 120, 168]
SWEEP_HOPS = [3, 6, 10]
TYPOLOGIES = ["BIPARTITE", "CYCLE", "FAN-IN", "FAN-OUT", "GATHER-SCATTER", "RANDOM", "SCATTER-GATHER", "STACK"]
SHOWN = (EdgeStatus.SOURCE, EdgeStatus.TRACED)


def attempt_metrics(attempt, truth, result, laundering: set) -> dict:
    """Metrics of one trace against one attempt's reachable ground truth."""
    reach_tx, reach_acct = truth
    shown_tx = {e.tx_id for e in result.edges if e.status in SHOWN}
    traced = [e for e in result.edges if e.status == EdgeStatus.TRACED]
    nodes = {n.account for n in result.nodes}
    own = {e.tx_id for e in attempt.edges}
    total_attr = sum(e.attributed_usd for e in traced)
    s = result.summary
    return {
        "reachable_edges": len(reach_tx), "reachable_accounts": len(reach_acct),
        "edge_recall": len(reach_tx & shown_tx) / len(reach_tx) if reach_tx else None,
        "account_recall": len(reach_acct & nodes) / len(reach_acct) if reach_acct else None,
        "accounts": s.accounts, "edges": len(shown_tx), "truncated": s.truncated, "max_hop": s.max_hop_reached,
        "laundering_share": sum(e.tx_id in laundering for e in traced) / len(traced) if traced else None,
        "attributed_share": (sum(e.attributed_usd for e in traced if e.tx_id in own) / total_attr
                             if total_attr > 0 else None),
        "held_share": s.held_in_traced_accounts_usd / s.source_amount_usd,
        "patterns": len(result.patterns),
    }


MISS_REASONS = ["after the trace window", "hop limit reached", "below the follow threshold", "money went back to the victim",
                "size cap reached", "sender not reached by the trace", "sent before victim money reached the sender",
                "no victim money left in the sender"]
EXIT_REASON = {EdgeStatus.EXIT_HOP_LIMIT: "hop limit reached", EdgeStatus.EXIT_BELOW_THRESHOLD: "below the follow threshold",
               EdgeStatus.EXIT_RETURNED_TO_VICTIM: "money went back to the victim", EdgeStatus.EXIT_SIZE_CAP: "size cap reached"}


def miss_reasons(attempt, truth, result, window_hours: float) -> list:
    """Why each reachable attempt transaction is NOT a traced edge (first matching reason)."""
    reach_tx, _ = truth
    shown = {e.tx_id for e in result.edges if e.status in SHOWN}
    exits = {e.tx_id: e.status for e in result.exit_edges}
    activated = {n.account: n.first_activated_ts for n in result.nodes}
    end = attempt.source_pos // POS_FACTOR + window_hours * 60
    out = []
    for e in attempt.edges:
        if e.tx_id not in reach_tx or e.tx_id in shown:
            continue
        if e.ts_min > end:
            out.append("after the trace window")
        elif e.tx_id in exits:
            out.append(EXIT_REASON[exits[e.tx_id]])
        elif e.sender not in activated:
            out.append("sender not reached by the trace")
        elif iso_from_minutes(e.ts_min) < activated[e.sender]:
            out.append("sent before victim money reached the sender")
        else:
            out.append("no victim money left in the sender")
    return out


def aggregate(rows: list, by: str) -> list:
    """Mean metrics per group (macro average over attempts) + medians of the trace size."""
    groups = defaultdict(list)
    for r in rows:
        groups[r[by]].append(r)
        groups["All"].append(r)
    out = []
    for key in sorted(k for k in groups if k != "All") + ["All"]:
        g = groups[key]
        out.append({by: key, "attempts": len(g),
                    "edge_recall": mean_or_none(r["edge_recall"] for r in g),
                    "account_recall": mean_or_none(r["account_recall"] for r in g),
                    "full_edge_recall_share": sum(r["edge_recall"] == 1 for r in g) / len(g),
                    "median_accounts": median_or_none(r["accounts"] for r in g),
                    "p90_accounts": float(np.percentile([r["accounts"] for r in g], 90)),
                    "max_accounts": max(r["accounts"] for r in g),
                    "median_edges": median_or_none(r["edges"] for r in g),
                    "p90_edges": float(np.percentile([r["edges"] for r in g], 90)),
                    "max_edges": max(r["edges"] for r in g),
                    "laundering_share": mean_or_none(r["laundering_share"] for r in g),
                    "laundering_share_n": sum(r["laundering_share"] is not None for r in g),
                    "attributed_share": mean_or_none(r["attributed_share"] for r in g),
                    "attributed_share_n": sum(r["attributed_share"] is not None for r in g),
                    "truncated_share": sum(bool(r["truncated"]) for r in g) / len(g)})
    return out


METRIC_COLUMNS = ["attempts", "edge_recall", "account_recall", "full_edge_recall_share", "median_accounts",
                  "p90_accounts", "max_accounts", "median_edges", "p90_edges", "max_edges", "laundering_share", "laundering_share_n", "attributed_share", "attributed_share_n",
                  "truncated_share"]
SIZE_DIGITS = {c: 0 for c in ["median_accounts", "p90_accounts", "max_accounts", "median_edges", "p90_edges", "max_edges"]}
HEADERS = {"full_edge_recall_share": "share with edge recall 1", "laundering_share_n": "n (laund.)",
           "attributed_share_n": "n (attr.)", "truncated_share": "share truncated"}


def run(con=None) -> dict:
    con = con or store_mod.connect()
    store = store_mod.TransactionStore(con)
    version = data_version(con)
    t_start = time.perf_counter()
    attempts = load_attempts(con)
    truths = {a.attempt_id: reachable(a) for a in attempts}
    laundering = {r[0] for r in con.execute("SELECT tx_id FROM transactions WHERE is_laundering = 1").fetchall()}
    base = lambda a: {"attempt_id": a.attempt_id, "typology": a.typology, "rule": a.rule, "source_tx_id": a.source_tx_id}

    # ---- default parameters, 3 methods
    rows, misses = [], []
    for a in attempts:
        for m in METHODS:
            result = trace(store, TraceParams(source_tx_id=a.source_tx_id, method=m))
            rows.append({**base(a), "method": METHOD_NAMES[m.value],
                         **attempt_metrics(a, truths[a.attempt_id], result, laundering)})
            misses += [{"typology": a.typology, "method": METHOD_NAMES[m.value], "reason": why}
                       for why in miss_reasons(a, truths[a.attempt_id], result, config.TRACE_WINDOW_HOURS)]
    print(f"  E2 default traces: {len(rows)} in {time.perf_counter() - t_start:.0f} s", flush=True)

    # ---- naive BFS baseline (same window and hop limit, no amounts)
    t = time.perf_counter()
    bfs_rows = []
    for a in attempts:
        reach_tx, reach_acct = truths[a.attempt_id]
        b = naive_bfs(con, a.source_tx_id, config.TRACE_WINDOW_HOURS, config.TRACE_HOP_LIMIT, reach_tx, reach_acct)
        bfs_rows.append({**base(a), "method": "Naive BFS", "reachable_edges": len(reach_tx),
                         "reachable_accounts": len(reach_acct),
                         "edge_recall": len(b["tx_hits"]) / len(reach_tx) if reach_tx else None,
                         "account_recall": len(b["account_hits"]) / len(reach_acct) if reach_acct else None,
                         "accounts": b["accounts"], "edges": b["edges"], "truncated": False,
                         "laundering_share": None, "attributed_share": None})
    print(f"  E2 naive BFS: {len(bfs_rows)} in {time.perf_counter() - t:.0f} s", flush=True)

    # ---- sweep (Proportional)
    t = time.perf_counter()
    sweep_rows = []
    for w in SWEEP_WINDOWS:
        for h in SWEEP_HOPS:
            per = []
            for a in attempts:
                result = trace(store, TraceParams(source_tx_id=a.source_tx_id, window_hours=w, hop_limit=h))
                per.append(attempt_metrics(a, truths[a.attempt_id], result, laundering))
            sweep_rows.append({"window_h": w, "hop_limit": h, "default": (w, h) == (config.TRACE_WINDOW_HOURS,
                                                                                    config.TRACE_HOP_LIMIT),
                               "attempts": len(per),
                               "edge_recall": mean_or_none(r["edge_recall"] for r in per),
                               "account_recall": mean_or_none(r["account_recall"] for r in per),
                               "median_accounts": statistics.median(r["accounts"] for r in per),
                               "p90_accounts": float(np.percentile([r["accounts"] for r in per], 90)),
                               "median_edges": statistics.median(r["edges"] for r in per),
                               "laundering_share": mean_or_none(r["laundering_share"] for r in per),
                               "attributed_share": mean_or_none(r["attributed_share"] for r in per),
                               "truncated_share": sum(r["truncated"] for r in per) / len(per)})
    print(f"  E2 sweep: {len(sweep_rows)} settings in {time.perf_counter() - t:.0f} s", flush=True)

    # ---- tables
    v = short_version(version)
    common = [SYNTHETIC, VICTIM_ASSUMPTION, f"Data version {v}…; engine {config.ENGINE_VERSION}"]
    gt = ("Ground truth: attempt transactions reachable from the entry account at the source time by time-respecting "
          "paths over the attempt's own non-self transactions (no window or hop limit). Means are per-attempt averages.")
    write_table("e2_attempts", rows + bfs_rows, ["attempt_id", "typology", "rule", "source_tx_id", "method",
                                                  "reachable_edges", "reachable_accounts", "edge_recall", "account_recall",
                                                  "accounts", "edges", "truncated", "laundering_share", "attributed_share"],
                ["E2 per-attempt results (all methods + naive BFS)", f"{len(attempts)} attempts; {DEFAULT_PARAMS}"] + common,
                markdown=False)
    prop = [r for r in rows if r["method"] == "Proportional"]
    by_typ = aggregate(prop, "typology")
    write_table("e2_by_typology", by_typ, ["typology"] + METRIC_COLUMNS,
                ["E2 chain recovery by typology (Proportional, default parameters)",
                 f"{len(prop)} attempts; {DEFAULT_PARAMS}; method Proportional", gt] + common, headers=HEADERS, col_digits=SIZE_DIGITS)
    by_rule = aggregate(prop, "rule")
    write_table("e2_by_rule", by_rule, ["rule"] + METRIC_COLUMNS,
                ["E2 chain recovery by victim-payment rule (Proportional, default parameters)",
                 f"{len(prop)} attempts; {DEFAULT_PARAMS}; method Proportional",
                 "fallback_start: no ordinary inflow was found, so the entry account plays the victim and only the start "
                 "transaction's branch can be followed", gt] + common, headers=HEADERS, col_digits=SIZE_DIGITS)
    counts = defaultdict(lambda: defaultdict(int))
    for a in attempts:
        counts[a.typology][a.rule] += 1
    count_rows = [{"typology": t, **{r: counts[t][r] for r in RULES}, "total": sum(counts[t].values())} for t in TYPOLOGIES]
    count_rows.append({"typology": "All", **{r: sum(c[r] for c in counts.values()) for r in RULES}, "total": len(attempts)})
    write_table("e2_rule_counts", count_rows, ["typology"] + RULES + ["total"],
                ["E2 number of attempts per typology and victim-payment rule", f"{len(attempts)} named attempts"] + common)
    by_method = aggregate(rows + bfs_rows, "method")
    by_method = [r for r in by_method if r["method"] != "All"]
    write_table("e2_by_method", by_method, ["method"] + METRIC_COLUMNS,
                ["E2 chain recovery by method, and the naive BFS baseline (all typologies)",
                 f"{len(attempts)} attempts per row; {DEFAULT_PARAMS}",
                 "Naive BFS: follows every outgoing transaction (time-respecting, same window and hop limit), "
                 "no amounts, no threshold, no size cap; it has no attributed amounts", gt] + common, headers=HEADERS, col_digits=SIZE_DIGITS)
    typ_method = []
    for t_ in TYPOLOGIES:
        for m in ["Proportional", "FIFO", "Suspected-first", "Naive BFS"]:
            g = [r for r in rows + bfs_rows if r["typology"] == t_ and r["method"] == m]
            typ_method.append({"typology": t_, "method": m, "attempts": len(g),
                               "edge_recall": mean_or_none(r["edge_recall"] for r in g),
                               "account_recall": mean_or_none(r["account_recall"] for r in g),
                               "median_accounts": median_or_none(r["accounts"] for r in g),
                               "median_edges": median_or_none(r["edges"] for r in g)})
    write_table("e2_by_typology_method", typ_method, ["typology", "method", "attempts", "edge_recall", "account_recall",
                                                      "median_accounts", "median_edges"],
                ["E2 edge and account recall by typology and method (default parameters)",
                 f"{len(attempts)} attempts × 4 methods; {DEFAULT_PARAMS}", gt] + common,
                col_digits={"median_accounts": 0, "median_edges": 0})
    reachable_total = sum(len(truths[a.attempt_id][0]) for a in attempts)
    miss_rows = []
    for m in ["Proportional", "FIFO", "Suspected-first"]:
        n_miss = {why: sum(1 for x in misses if x["method"] == m and x["reason"] == why) for why in MISS_REASONS}
        miss_rows.append({"method": m, "reachable_edges": reachable_total,
                          "traced": reachable_total - sum(n_miss.values()), **n_miss})
    write_table("e2_miss_reasons", miss_rows, ["method", "reachable_edges", "traced"] + MISS_REASONS,
                ["E2 why reachable attempt transactions were not traced (counts of transactions, all 370 attempts)",
                 f"{DEFAULT_PARAMS}; first matching reason, in the column order",
                 "'no victim money left': the sender was traced, but under this allocation method the transfer carried "
                 "no attributed victim money (the account had already passed it on, or for FIFO older money left first)",
                 gt] + common)
    write_table("e2_sweep", sweep_rows, ["window_h", "hop_limit", "default", "attempts", "edge_recall", "account_recall",
                                         "median_accounts", "p90_accounts", "median_edges", "laundering_share",
                                         "attributed_share", "truncated_share"],
                ["E2 parameter sweep: window × hop limit (Proportional; other parameters at their defaults)",
                 f"{len(attempts)} attempts per setting, {len(sweep_rows)} settings; follow threshold and size cap at defaults",
                 "Evaluation only: the defaults are not tuned on these attempts", gt] + common,
                col_digits={"median_accounts": 0, "p90_accounts": 0, "median_edges": 0})

    charts(rows, bfs_rows, sweep_rows, v)
    summary = {"data_version": version, "attempts": len(attempts),
               "by_method": {r["method"]: {k: r[k] for k in ("edge_recall", "account_recall", "median_accounts",
                                                             "median_edges", "laundering_share", "attributed_share")}
                             for r in by_method},
               "by_rule": {r["rule"]: {k: r[k] for k in ("attempts", "edge_recall", "account_recall")} for r in by_rule},
               "by_typology": {r["typology"]: {k: r[k] for k in ("edge_recall", "account_recall", "median_accounts")}
                               for r in by_typ},
               "miss_reasons": miss_rows,
               "sweep_best_edge_recall": max(sweep_rows, key=lambda r: r["edge_recall"]),
               "sweep_default": next(r for r in sweep_rows if r["default"]),
               "runtime_s": round(time.perf_counter() - t_start, 1)}
    write_json("e2_summary", summary)
    return summary


def charts(rows, bfs_rows, sweep_rows, v):
    foot = f"{SYNTHETIC} Simulated victim payments (D38/D46). Data {v}."
    methods = ["Proportional", "FIFO", "Suspected-first", "Naive BFS"]
    colours = ["#2557c7", "#0f9d58", "#e8710a", "#94a3b8"]
    fig, ax = plt.subplots(figsize=(10, 4.2))
    width = 0.2
    x = np.arange(len(TYPOLOGIES))
    for i, (m, c) in enumerate(zip(methods, colours)):
        vals = [mean_or_none(r["edge_recall"] for r in rows + bfs_rows if r["typology"] == t and r["method"] == m) or 0
                for t in TYPOLOGIES]
        ax.bar(x + (i - 1.5) * width, vals, width, label=m, color=c)
    ax.set_xticks(x, [t.title() for t in TYPOLOGIES], fontsize=8)
    ax.set_ylim(0, 1.05)
    ax.set_ylabel("mean edge recall")
    ax.set_title("E2 Edge recall by typology (default parameters; 370 attempts)")
    ax.legend(fontsize=8, ncol=4, loc="upper center", bbox_to_anchor=(0.5, -0.12))
    save_chart(fig, "e2_edge_recall_by_typology", foot)

    fig, ax = plt.subplots(figsize=(7, 4.2))
    data = [[r["accounts"] for r in rows if r["method"] == "Proportional"], [r["accounts"] for r in bfs_rows]]
    ax.boxplot(data, showfliers=True)
    ax.set_xticks([1, 2], ["FraudTrace (Proportional)", "Naive BFS"])
    ax.set_yscale("log")
    ax.set_ylabel("accounts in the trace (log scale)")
    ax.set_title("E2 Trace size: amount-aware trace vs naive BFS")
    save_chart(fig, "e2_trace_size_vs_bfs", foot)

    fig, axes = plt.subplots(1, 2, figsize=(10, 3.8))
    for ax, key, title, f in [(axes[0], "edge_recall", "mean edge recall", "{:.2f}"),
                              (axes[1], "p90_accounts", "accounts, 90th percentile (workload)", "{:.0f}")]:
        grid = np.array([[next(r[key] for r in sweep_rows if r["window_h"] == w and r["hop_limit"] == h)
                          for w in SWEEP_WINDOWS] for h in SWEEP_HOPS])
        im = ax.imshow(grid, cmap="Blues", aspect="auto")
        ax.set_xticks(range(len(SWEEP_WINDOWS)), [f"{w} h" for w in SWEEP_WINDOWS])
        ax.set_yticks(range(len(SWEEP_HOPS)), [f"hop {h}" for h in SWEEP_HOPS])
        for i in range(len(SWEEP_HOPS)):
            for j in range(len(SWEEP_WINDOWS)):
                default = (SWEEP_WINDOWS[j], SWEEP_HOPS[i]) == (config.TRACE_WINDOW_HOURS, config.TRACE_HOP_LIMIT)
                ax.text(j, i, f.format(grid[i, j]) + (" *" if default else ""), ha="center", va="center", fontsize=9,
                        color="white" if grid[i, j] > grid.max() * 0.6 else "black")
        ax.set_title(title, fontsize=10)
        fig.colorbar(im, ax=ax, shrink=0.8)
    fig.suptitle("E2 Sweep, Proportional (* = default 120 h, hop 6)", fontsize=11)
    save_chart(fig, "e2_sweep", foot)


if __name__ == "__main__":
    import json
    print(json.dumps(run(), indent=2, default=str))
