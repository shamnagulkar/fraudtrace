"""E3 Pattern detection (06 §2) on the E2 traces (default parameters).

Expected pattern per IBM typology (04 §3): FAN-OUT -> FAN_OUT; FAN-IN -> FAN_IN; CYCLE -> CYCLE;
SCATTER-GATHER and STACK -> SPLIT_MERGE; GATHER-SCATTER -> FAN_IN and FAN_OUT at the same account;
BIPARTITE and RANDOM -> no single expected pattern (reported descriptively).

Detected = the trace has the expected pattern AND it involves >= 1 account of the attempt.
Ceiling = the same detector run on the attempt's own reachable transactions (as if a tracer had
followed exactly those): when the pattern is not there, no tracer could find it from this source.
False leads = patterns in traces of transactions with no laundering: the 10 negative-control seed
cases + 200 random normal transactions (non-self, not labelled, neither account in any attempt).
Patterns are leads, not proof: on normal data some of them are real, harmless structure.
"""
import json
import random
import time
from collections import Counter, defaultdict

import matplotlib.pyplot as plt
import numpy as np

from fraudtrace import config
from fraudtrace.data.victim_payment import attempt_accounts as attempt_accounts_all
from fraudtrace.eval.chains import load_attempts, reachable
from fraudtrace.eval.common import (DEFAULT_PARAMS, METHOD_NAMES, SYNTHETIC, VICTIM_ASSUMPTION, data_version,
                                    mean_or_none, save_chart, short_version, write_json, write_table)
from fraudtrace.patterns.detect import PatternEdge, detect_patterns
from fraudtrace.tracing import store as store_mod
from fraudtrace.tracing.engine import trace
from fraudtrace.seed.make_seed_cases import select_negatives, select_positives
from fraudtrace.tracing.models import Method, TraceParams

EXPECTED = {"FAN-OUT": "FAN_OUT", "FAN-IN": "FAN_IN", "CYCLE": "CYCLE", "SCATTER-GATHER": "SPLIT_MERGE",
            "STACK": "SPLIT_MERGE", "GATHER-SCATTER": "FAN_IN+FAN_OUT same account"}
DESCRIPTIVE = ["BIPARTITE", "RANDOM"]
TYPES = ["FAN_OUT", "FAN_IN", "CYCLE", "SPLIT_MERGE", "RAPID_PASS_THROUGH"]
METHODS = [Method.PROPORTIONAL, Method.FIFO, Method.SUSPECTED_FIRST]
RANDOM_NEGATIVES = 200
SEED = 2026


def found(typology: str, patterns, accounts: set) -> bool:
    """Is the expected pattern of this typology among `patterns`, involving an attempt account?"""
    involved = [p for p in patterns if set(p.accounts) & accounts]
    if typology == "GATHER-SCATTER":
        fan_in = {p.accounts[0] for p in involved if p.type == "FAN_IN"}
        fan_out = {p.accounts[0] for p in involved if p.type == "FAN_OUT"}
        return bool(fan_in & fan_out & accounts)
    return any(p.type == EXPECTED[typology] for p in involved)


def ceiling_patterns(con, attempt, reach_tx: set):
    """The detector on what a perfect tracer could show from this source: the source transaction plus
    the attempt's reachable transactions, without money sent back to the victim (an exit, never a
    traced edge: in fallback_start the entry account is the victim)."""
    tx, s, r, ts, usd = con.execute("SELECT tx_id, from_key, to_key, ts_min, amount_usd FROM transactions WHERE tx_id = ?",
                                    [attempt.source_tx_id]).fetchone()
    victim = s
    edges = [PatternEdge(tx, s, r, ts, usd)]
    edges += [PatternEdge(e.tx_id, e.sender, e.receiver, e.ts_min, e.amount_usd)
              for e in attempt.edges if e.tx_id in reach_tx and e.tx_id != tx and e.receiver != victim]
    return detect_patterns(sorted(edges, key=lambda e: e.pos), max_route_len=config.TRACE_HOP_LIMIT)[0]


def negative_sources(con) -> list:
    """10 seed negative controls (the same deterministic selection as `make seed`, D45) + 200 random
    normal transactions (fixed seed)."""
    seed_neg = [tx for tx, _ in select_negatives(con, select_positives(con))]
    in_attempts = attempt_accounts_all(con)
    rng = random.Random(SEED)
    n_tx, = con.execute("SELECT count(*) FROM transactions").fetchone()
    picked, seen = [], set(seed_neg)
    while len(picked) < RANDOM_NEGATIVES:
        tx = rng.randint(1, n_tx)
        if tx in seen:
            continue
        seen.add(tx)
        is_self, laund, s, r = con.execute("SELECT is_self, is_laundering, from_key, to_key FROM transactions "
                                           "WHERE tx_id = ?", [tx]).fetchone()
        if not is_self and laund == 0 and s not in in_attempts and r not in in_attempts:
            picked.append(tx)
    return [("seed negative control", t) for t in seed_neg] + [("random normal transaction", t) for t in picked]


def run(con=None) -> dict:
    con = con or store_mod.connect()
    store = store_mod.TransactionStore(con)
    v = short_version(data_version(con))
    t0 = time.perf_counter()
    attempts = load_attempts(con)

    pos_rows = []
    for a in attempts:
        reach_tx, _ = reachable(a)
        ceiling = ceiling_patterns(con, a, reach_tx)
        for m in METHODS:
            r = trace(store, TraceParams(source_tx_id=a.source_tx_id, method=m))
            involved = [p for p in r.patterns if set(p.accounts) & a.accounts]
            row = {"attempt_id": a.attempt_id, "typology": a.typology, "rule": a.rule,
                   "method": METHOD_NAMES[m.value], "accounts": r.summary.accounts,
                   "patterns": len(r.patterns), "patterns_on_attempt_accounts": len(involved),
                   "any_pattern": bool(r.patterns)}
            for ty in TYPES:
                row[ty] = sum(p.type == ty for p in involved)
            if a.typology in EXPECTED:
                row["expected"] = EXPECTED[a.typology]
                row["detected"] = found(a.typology, r.patterns, a.accounts)
                row["in_reachable_attempt"] = found(a.typology, ceiling, a.accounts)
            pos_rows.append(row)

    neg_rows = []
    for group, tx in negative_sources(con):
        r = trace(store, TraceParams(source_tx_id=tx))
        counts = Counter(p.type for p in r.patterns)
        neg_rows.append({"group": group, "source_tx_id": tx, "accounts": r.summary.accounts, "edges": r.summary.edges,
                         "patterns": len(r.patterns), "any_pattern": bool(r.patterns),
                         **{ty: counts.get(ty, 0) for ty in TYPES}})

    # ---- detection by typology (Proportional) and by method
    caption_common = [SYNTHETIC, VICTIM_ASSUMPTION, f"Data version {v}…; engine {config.ENGINE_VERSION}"]
    det_rows = []
    for typ in list(EXPECTED) + DESCRIPTIVE:
        g = [r for r in pos_rows if r["typology"] == typ and r["method"] == "Proportional"]
        row = {"typology": typ, "expected_pattern": EXPECTED.get(typ, "none (descriptive)"), "attempts": len(g)}
        if typ in EXPECTED:
            present = [r for r in g if r["in_reachable_attempt"]]
            row.update(detection_rate=sum(r["detected"] for r in g) / len(g),
                       pattern_in_reachable_attempt=len(present) / len(g),
                       detection_when_present=(sum(r["detected"] for r in present) / len(present)) if present else None)
        row["any_pattern_on_attempt_accounts"] = sum(r["patterns_on_attempt_accounts"] > 0 for r in g) / len(g)
        for ty in TYPES:
            row[f"share_with_{ty}"] = sum(r[ty] > 0 for r in g) / len(g)
        det_rows.append(row)
    exp_rows = [r for r in pos_rows if "expected" in r and r["method"] == "Proportional"]
    det_rows.append({"typology": "All with an expected pattern", "expected_pattern": "", "attempts": len(exp_rows),
                     "detection_rate": sum(r["detected"] for r in exp_rows) / len(exp_rows),
                     "pattern_in_reachable_attempt": sum(r["in_reachable_attempt"] for r in exp_rows) / len(exp_rows),
                     "detection_when_present": (sum(r["detected"] for r in exp_rows if r["in_reachable_attempt"])
                                                / max(1, sum(r["in_reachable_attempt"] for r in exp_rows))),
                     "any_pattern_on_attempt_accounts": sum(r["patterns_on_attempt_accounts"] > 0 for r in exp_rows) / len(exp_rows)})
    write_table("e3_detection_by_typology", det_rows,
                ["typology", "expected_pattern", "attempts", "detection_rate", "pattern_in_reachable_attempt",
                 "detection_when_present", "any_pattern_on_attempt_accounts"] + [f"share_with_{t}" for t in TYPES],
                ["E3 Pattern detection rate per typology (Proportional, default parameters)",
                 f"{len([r for r in pos_rows if r['method'] == 'Proportional'])} attempts; {DEFAULT_PARAMS}; "
                 "mapping from 04 §3",
                 "detection_rate: the expected pattern is found in the trace and involves ≥ 1 attempt account",
                 "pattern_in_reachable_attempt: the same detector finds it on the attempt's own reachable transactions "
                 "(a ceiling for any tracer starting at this source); detection_when_present = detected ÷ present",
                 "share_with_X: share of traces with ≥ 1 pattern of type X involving an attempt account"] + caption_common,
                headers={"pattern_in_reachable_attempt": "present in reachable attempt",
                         "any_pattern_on_attempt_accounts": "any pattern on attempt accounts"})
    meth_rows = []
    for m in ["Proportional", "FIFO", "Suspected-first"]:
        g = [r for r in pos_rows if r["method"] == m and "expected" in r]
        meth_rows.append({"method": m, "attempts": len(g), "detection_rate": sum(r["detected"] for r in g) / len(g),
                          **{typ: mean_or_none(r["detected"] for r in g if r["typology"] == typ) for typ in EXPECTED}})
    write_table("e3_detection_by_method", meth_rows, ["method", "attempts", "detection_rate"] + list(EXPECTED),
                ["E3 Detection rate by allocation method (typologies with an expected pattern)",
                 f"{meth_rows[0]['attempts']} attempts per method; {DEFAULT_PARAMS}"] + caption_common)

    # ---- false leads
    def lead_row(label, g):
        return {"group": label, "traces": len(g), "any_pattern": sum(r["any_pattern"] for r in g) / len(g),
                "patterns_per_trace": float(np.mean([r["patterns"] for r in g])),
                "median_accounts": float(np.median([r["accounts"] for r in g])),
                **{ty: sum(r[ty] > 0 for r in g) / len(g) for ty in TYPES}}
    seed_n = [r for r in neg_rows if r["group"] == "seed negative control"]
    rand_n = [r for r in neg_rows if r["group"] == "random normal transaction"]
    pos_p = [r for r in pos_rows if r["method"] == "Proportional"]
    lead_rows = [lead_row("Seed negative controls (10)", seed_n), lead_row("Random normal transactions (200)", rand_n),
                 lead_row("All negatives (210)", neg_rows),
                 lead_row("For comparison: attempt victim payments (370)",
                          [{**r, **{ty: r[ty] for ty in TYPES}} for r in pos_p])]
    write_table("e3_false_leads", lead_rows, ["group", "traces", "any_pattern", "patterns_per_trace", "median_accounts"] + TYPES,
                ["E3 False leads: patterns found in traces that start from transactions with no laundering",
                 f"{len(neg_rows)} negative traces (10 seed negative controls + {RANDOM_NEGATIVES} random non-self, unlabelled "
                 f"transactions whose accounts are in no attempt, seed {SEED}); {DEFAULT_PARAMS}; method Proportional",
                 "Columns FAN_OUT…RAPID_PASS_THROUGH: share of traces with ≥ 1 pattern of that type. For the attempt row, "
                 "only patterns that involve an attempt account are counted",
                 "A pattern on normal data is a false lead only for this evaluation: it can be real, harmless structure"]
                + caption_common, col_digits={"median_accounts": 0})
    write_table("e3_negative_traces", neg_rows, ["group", "source_tx_id", "accounts", "edges", "patterns"] + TYPES,
                ["E3 per-trace patterns on the 210 negative traces", DEFAULT_PARAMS] + caption_common, markdown=False)

    charts(det_rows, lead_rows, v)
    summary = {"detection_by_typology": {r["typology"]: {k: r.get(k) for k in ("detection_rate", "pattern_in_reachable_attempt",
                                                                             "detection_when_present")} for r in det_rows},
               "by_method": {r["method"]: r["detection_rate"] for r in meth_rows},
               "false_leads": {r["group"]: {"any_pattern": r["any_pattern"], "patterns_per_trace": r["patterns_per_trace"]}
                               for r in lead_rows},
               "runtime_s": round(time.perf_counter() - t0, 1)}
    write_json("e3_summary", summary)
    return summary


def charts(det_rows, lead_rows, v):
    foot = f"{SYNTHETIC} Simulated victim payments (D38/D46). Data {v}."
    rows = [r for r in det_rows if r["typology"] in EXPECTED]
    fig, ax = plt.subplots(figsize=(9, 4))
    x = np.arange(len(rows))
    ax.bar(x - 0.2, [r["pattern_in_reachable_attempt"] for r in rows], 0.4, color="#cbd5e1",
           label="present in the reachable attempt (ceiling)")
    ax.bar(x + 0.2, [r["detection_rate"] for r in rows], 0.4, color="#2557c7", label="detected in the trace")
    for i, r in enumerate(rows):
        if r["pattern_in_reachable_attempt"] == 0:
            ax.text(i, 0.03, "not reachable\nfrom one victim\npayment", ha="center", fontsize=7, color="#64748b")
    ax.set_xticks(x, [f"{r['typology'].title()}\n{r['expected_pattern']}" for r in rows], fontsize=7)
    ax.set_ylim(0, 1.05)
    ax.set_ylabel("share of attempts")
    ax.set_title("E3 Expected pattern per typology (Proportional, default parameters)")
    ax.legend(fontsize=8)
    save_chart(fig, "e3_detection_by_typology", foot)

    fig, ax = plt.subplots(figsize=(9, 4))
    groups = [lead_rows[2], lead_rows[3]]
    x = np.arange(len(TYPES))
    for i, (g, c) in enumerate(zip(groups, ["#94a3b8", "#2557c7"])):
        ax.bar(x + (i - 0.5) * 0.4, [g[t] for t in TYPES], 0.4, color=c, label=g["group"])
    ax.set_xticks(x, TYPES, fontsize=8)
    ax.set_ylabel("share of traces with ≥ 1 such pattern")
    ax.set_title("E3 Patterns in normal traces (false leads) vs attempt traces")
    ax.legend(fontsize=8)
    save_chart(fig, "e3_false_leads", foot)


if __name__ == "__main__":
    print(json.dumps(run(), indent=2, default=str))
