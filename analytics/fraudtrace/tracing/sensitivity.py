"""Sensitivity (04_ALGORITHMS §2.7, FR6): the same trace under all 3 allocation methods.

Nobody knows which banknotes an account really passes on, so the honest answer is a RANGE.
For every account, and for the total held in traced accounts, we report the value under each
method, the min and max, and which method gives them. An account that a method does not reach
holds 0 under that method.
"""
from fraudtrace import config
from fraudtrace.tracing.engine import trace
from fraudtrace.tracing.models import (AccountSensitivity, Method, MethodRange, SensitivityRanges,
                                       SensitivityResult, TraceParams)
from fraudtrace.tracing.store import TransactionStore

METHOD_KEYS = {Method.PROPORTIONAL: "proportional", Method.FIFO: "fifo", Method.SUSPECTED_FIRST: "suspected_first"}


def sensitivity(store: TransactionStore, params: TraceParams) -> SensitivityResult:
    """Run the trace once per method with otherwise identical parameters (params.method is ignored)."""
    runs = {key: trace(store, params.model_copy(update={"method": m})) for m, key in METHOD_KEYS.items()}
    tol = config.CONSERVATION_REL_TOL * runs["proportional"].summary.source_amount_usd
    return SensitivityResult(**runs, ranges=ranges(runs, tol))


def ranges(runs: dict, tol: float) -> SensitivityRanges:
    held = {key: {n.account: n.held_attributed_usd for n in r.nodes} for key, r in runs.items()}
    accounts = sorted(set().union(*held.values()))
    rows = [AccountSensitivity(account=acct,
                               traced_by=[key for key in METHOD_KEYS.values() if acct in held[key]],
                               held=method_range({key: held[key].get(acct, 0.0) for key in held}, tol))
            for acct in accounts]
    rows.sort(key=lambda row: (-row.held.max, row.account))          # biggest possible holders first
    total = method_range({key: r.summary.held_in_traced_accounts_usd for key, r in runs.items()}, tol)
    return SensitivityRanges(total_held=total, accounts=rows)


def method_range(values: dict, tol: float) -> MethodRange:
    """min / max over the methods; ties (within the conservation tolerance) list every method."""
    low, high = min(values.values()), max(values.values())
    return MethodRange(values=values, min=low, max=high,
                       min_methods=[k for k, v in values.items() if v <= low + tol],
                       max_methods=[k for k, v in values.items() if v >= high - tol])
