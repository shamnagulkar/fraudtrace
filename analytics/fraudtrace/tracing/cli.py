"""Command-line trace: `make trace TX=<tx_id>` or `python -m fraudtrace.tracing.cli <tx_id> [options]`.

Prints a short summary of one trace with its patterns; --json writes the full TraceResult;
--sensitivity runs all 3 methods and prints the held ranges.
"""
import argparse
import sys
from collections import Counter
from pathlib import Path

from fraudtrace import config
from fraudtrace.tracing import store as store_mod
from fraudtrace.tracing.engine import trace
from fraudtrace.tracing.models import Method, OpeningBalanceMode, SensitivityResult, TraceParams, TraceResult
from fraudtrace.tracing.sensitivity import sensitivity


def usd(x: float) -> str:
    return f"{x:,.2f} USD"


def share(x: float, total: float) -> str:
    return f"{x:,.2f} USD ({x / total:.1%})" if total else usd(x)


def summary_text(r: TraceResult, top: int = 5, max_patterns: int = 8) -> str:
    s, p, a0 = r.summary, r.params, r.summary.source_amount_usd
    lines = [
        f"Trace of transaction {r.source.tx_id}  ({p['method']}, window {p['window_hours']:g} h, hop limit {p['hop_limit']}, "
        f"follow threshold {p['min_follow_usd']:,.2f} USD, max {p['max_accounts']} accounts, opening {p['opening_balance_mode']})",
        f"  Source        : {r.source.from_account} -> {r.source.to_account} at {r.source.ts}, {usd(a0)}",
        f"  Accounts      : {s.accounts} (max hop {s.max_hop_reached})   Edges: {s.edges} traced, {len(r.exit_edges)} exit",
        f"  Held in trace : {share(s.held_in_traced_accounts_usd, a0)}",
        f"  Returned      : {share(s.returned_to_victim_usd, a0)}",
        f"  Exits         : hop limit {share(s.exited_hop_limit_usd, a0)}, below threshold "
        f"{share(s.exited_below_threshold_usd, a0)}, size cap {share(s.exited_size_cap_usd, a0)}",
        f"  Conservation  : {s.conservation_check}   Truncated: {'yes' if s.truncated else 'no'}   Runtime: {s.runtime_ms} ms",
        f"  Evidence      : {r.evidence_completeness.score} "
        + ", ".join(f"{c.name.lower()}={c.status}" for c in r.evidence_completeness.checks[:3]),
    ]
    holders = sorted((n for n in r.nodes if n.held_attributed_usd > 0), key=lambda n: (-n.held_attributed_usd, n.account))
    if holders:
        lines.append(f"  Top holders   : " + "; ".join(f"{n.account} (hop {n.hop}) {usd(n.held_attributed_usd)}"
                                                    for n in holders[:top]))
    flags = Counter(code for n in r.nodes for code in n.flags)
    if flags:
        lines.append("  Account flags : " + ", ".join(f"{code} x{n}" for code, n in sorted(flags.items())))
    counts = Counter(p.type for p in r.patterns)
    lines.append(f"  Patterns      : {len(r.patterns)}" + (" (" + ", ".join(f"{k} x{n}" for k, n in counts.items()) + ")" if counts else "")
                 + "  [leads, not proof]")
    for p in r.patterns[:max_patterns]:
        lines.append(f"    - {p.type:<18} {p.explanation}")
    if len(r.patterns) > max_patterns:
        lines.append(f"    ... {len(r.patterns) - max_patterns} more (see --json)")
    return "\n".join(lines)


def sensitivity_text(s: SensitivityResult, top: int = 10) -> str:
    """Held at window end per account under the 3 methods (04 §2.7)."""
    def row(label, rng):
        v = rng.values
        return (f"  {label:<22} {v['proportional']:>14,.2f} {v['fifo']:>14,.2f} {v['suspected_first']:>14,.2f}"
                f"   {rng.min:,.2f} ({'/'.join(rng.min_methods)}) - {rng.max:,.2f} ({'/'.join(rng.max_methods)})")
    lines = ["Sensitivity: held attributed USD at window end",
             f"  {'account':<22} {'Proportional':>14} {'FIFO':>14} {'Suspected-first':>14}   range (method)",
             row("TOTAL held", s.ranges.total_held)]
    lines += [row(a.account, a.held) for a in s.ranges.accounts[:top]]
    if len(s.ranges.accounts) > top:
        lines.append(f"  ... {len(s.ranges.accounts) - top} more accounts")
    return "\n".join(lines)


def parse_args(argv):
    ap = argparse.ArgumentParser(description="Trace where the money from one transaction went (M2 tracing engine).")
    ap.add_argument("tx_id", type=int, help="source transaction ID (tx_id = row number in HI-Small_Trans.csv)")
    ap.add_argument("--method", choices=[m.value for m in Method], default=config.TRACE_METHOD)
    ap.add_argument("--window-hours", type=float, default=config.TRACE_WINDOW_HOURS)
    ap.add_argument("--hop-limit", type=int, default=config.TRACE_HOP_LIMIT)
    ap.add_argument("--min-follow-usd", type=float, default=config.TRACE_MIN_FOLLOW_USD)
    ap.add_argument("--max-accounts", type=int, default=config.TRACE_MAX_ACCOUNTS)
    ap.add_argument("--opening", choices=[m.value for m in OpeningBalanceMode], default=config.TRACE_OPENING_BALANCE_MODE)
    ap.add_argument("--json", type=Path, help="also write the full TraceResult JSON to this file")
    ap.add_argument("--sensitivity", action="store_true", help="also run all 3 methods and show the held ranges")
    ap.add_argument("--db", type=Path, default=config.DUCKDB_PATH)
    return ap.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)
    if not args.db.is_file():
        print(f"{args.db} not found: run `make data` first.", file=sys.stderr)
        return 1
    params = TraceParams(source_tx_id=args.tx_id, method=args.method, window_hours=args.window_hours,
                         hop_limit=args.hop_limit, min_follow_usd=args.min_follow_usd,
                         max_accounts=args.max_accounts, opening_balance_mode=args.opening)
    con = store_mod.connect(args.db)
    sens = None
    try:
        store = store_mod.TransactionStore(con)
        result = trace(store, params)
        if args.sensitivity:
            sens = sensitivity(store, params)
    except ValueError as e:                      # unknown transaction or a self-transfer
        print(f"Cannot trace: {e}", file=sys.stderr)
        return 1
    finally:
        con.close()
    print(summary_text(result))
    if sens:
        print(sensitivity_text(sens))
    if args.json:
        args.json.write_text(result.to_json())
        print(f"  Full result   : {args.json}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
