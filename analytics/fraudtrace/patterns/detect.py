"""Pattern detection on ONE traced subgraph (04_ALGORITHMS §3, milestone M3).

Input: the SOURCE and TRACED edges of a trace (never exit edges, D24). They are put in a small
NetworkX MultiDiGraph: one graph edge per transaction, key = tx_id, so two transfers between the
same two accounts stay separate (D29). The graph has at most a few hundred accounts, so simple
searches are fast enough.

"Time-respecting" uses the tracing order: the position of a transfer is (ts_min, tx_id) and each
next transfer on a path must have a larger position (D25).

Patterns are LEADS for the investigator, not proof: payroll or merchant flows can look the same.
"""
from collections import defaultdict
from typing import NamedTuple

import networkx as nx

from fraudtrace import config
from fraudtrace.tracing.models import Flag, Pattern
from fraudtrace.tracing.timefmt import iso_from_minutes

PATTERN_ORDER = ["FAN_OUT", "FAN_IN", "CYCLE", "SPLIT_MERGE", "RAPID_PASS_THROUGH"]


class PatternEdge(NamedTuple):
    tx_id: int
    sender: str
    receiver: str
    ts_min: int
    attributed: float

    @property
    def pos(self) -> tuple:
        return (self.ts_min, self.tx_id)


def detect_patterns(edges: list, max_route_len: int) -> tuple:
    """Return (patterns, flags). `max_route_len` = the trace's hop limit (SPLIT_MERGE routes)."""
    graph = build_graph(edges)
    flags = []
    patterns = (fan_patterns(edges, "FAN_OUT") + fan_patterns(edges, "FAN_IN")
                + cycles(graph, flags) + split_merges(graph, max_route_len, flags)
                + rapid_pass_through(edges))
    patterns.sort(key=lambda p: (PATTERN_ORDER.index(p.type), p.details["_first_pos"]))
    for p in patterns:
        del p.details["_first_pos"]           # only used for a stable order
    return patterns, flags


def build_graph(edges: list) -> nx.MultiDiGraph:
    graph = nx.MultiDiGraph()
    for e in edges:
        graph.add_edge(e.sender, e.receiver, key=e.tx_id, edge=e)
    return graph


def later_out_edges(graph: nx.MultiDiGraph, account: str, after: tuple) -> list:
    """Transfers sent by `account` strictly after position `after`, earliest first."""
    out = [d["edge"] for _, _, d in graph.out_edges(account, data=True) if d["edge"].pos > after]
    return sorted(out, key=lambda e: e.pos)


# ------------------------------------------------------------------ FAN_OUT / FAN_IN
def fan_patterns(edges: list, kind: str) -> list:
    """FAN_OUT: an account sends to >= k distinct receivers within some 24 h window.
    FAN_IN : an account receives from >= k distinct senders within some 24 h window.
    Reported once per account, with every transfer that lies in such a window."""
    out = kind == "FAN_OUT"
    k = config.PATTERN_FAN_K_OUT if out else config.PATTERN_FAN_K_IN
    by_hub = defaultdict(list)
    for e in edges:
        by_hub[e.sender if out else e.receiver].append(e)

    patterns = []
    for hub, hub_edges in by_hub.items():
        hub_edges.sort(key=lambda e: e.pos)
        in_pattern, most = set(), 0
        for i, first in enumerate(hub_edges):                # window [first.ts, first.ts + 24 h]
            window = [e for e in hub_edges[i:] if e.ts_min - first.ts_min <= config.PATTERN_FAN_WINDOW_MIN]
            others = {e.receiver if out else e.sender for e in window}
            most = max(most, len(others))
            if len(others) >= k:
                in_pattern.update(window)
        if not in_pattern:
            continue
        chosen = sorted(in_pattern, key=lambda e: e.pos)
        others = sorted({e.receiver if out else e.sender for e in chosen})
        hours = hours_text(chosen[-1].ts_min - chosen[0].ts_min)
        # A busy account can be in several 24 h windows; then its transfers span more than 24 h.
        verb = f"sent suspected funds to {most} different accounts" if out else f"received suspected funds from {most} different accounts"
        span = chosen[-1].ts_min - chosen[0].ts_min
        where = "over" if span <= config.PATTERN_FAN_WINDOW_MIN else "in such 24 h periods, spread over"
        patterns.append(make_pattern(
            kind, [hub], chosen,
            {"account": hub, "counterparties": others, "max_distinct_in_24h": most},
            f"{hub} {verb} within 24 h ({len(chosen)} transfers {where} {hours}, "
            f"{usd(sum(e.attributed for e in chosen))} attributed)."))
    return patterns


# ------------------------------------------------------------------ CYCLE
def cycles(graph: nx.MultiDiGraph, flags: list) -> list:
    """Time-respecting closed paths of 2..6 transfers that return to their start.
    The search starts from each transfer in turn as the cycle's EARLIEST transfer, so every
    closed path is found once, already in its canonical rotation (D25). The same ring of accounts
    found again later is counted as another occurrence, not reported twice."""
    found = {}                                               # ring of accounts -> pattern
    all_edges = sorted((d["edge"] for _, _, d in graph.edges(data=True)), key=lambda e: e.pos)
    for first in all_edges:
        budget = [config.PATTERN_PATH_CAP]
        for path in closed_paths(graph, first, budget):
            accounts = [e.sender for e in path]
            ring = min_rotation(accounts)
            if ring in found:
                found[ring].details["occurrences"] += 1
                continue
            hours = hours_text(path[-1].ts_min - path[0].ts_min)
            found[ring] = make_pattern(
                "CYCLE", accounts, path, {"occurrences": 1},
                f"Funds went round {' -> '.join(accounts + [accounts[0]])} in {len(path)} transfers within {hours}.")
        if budget[0] < 0:                                    # the search ran out of budget
            flags.append(truncated_flag(first.sender, "CYCLE"))
    return list(found.values())


def closed_paths(graph, first: PatternEdge, budget: list):
    """Depth-first search for time-respecting simple paths that start with `first` and return
    to its sender. `budget` counts explored paths (shared, so the caller can see if it ran out)."""
    start = first.sender
    stack = [[first]]
    while stack:
        path = stack.pop()
        budget[0] -= 1
        if budget[0] < 0:
            return
        last = path[-1]
        if last.receiver == start:
            yield path
            continue
        if len(path) == config.PATTERN_CYCLE_MAX_LEN:
            continue
        visited = {e.sender for e in path}
        for nxt in reversed(later_out_edges(graph, last.receiver, last.pos)):   # earliest popped first
            if nxt.receiver == start or nxt.receiver not in visited:
                stack.append(path + [nxt])


def min_rotation(accounts: list) -> tuple:
    """The same ring of accounts written from its smallest name (used only to spot repeats)."""
    i = accounts.index(min(accounts))
    return tuple(accounts[i:] + accounts[:i])


# ------------------------------------------------------------------ SPLIT_MERGE
def split_merges(graph: nx.MultiDiGraph, max_route_len: int, flags: list) -> list:
    """Stage I Algorithm 9.2. From each account s that pays >= 2 distinct accounts: list the
    time-respecting simple routes of 2..max_route_len transfers, group them by end account m,
    and greedily keep routes with no shared middle accounts (earliest route first, D25).
    Report s -> m if >= 2 routes are kept."""
    patterns = []
    for s in sorted(graph.nodes):
        if len(set(graph.successors(s))) < 2:
            continue
        routes, complete = routes_from(graph, s, max_route_len)
        if not complete:
            flags.append(truncated_flag(s, "SPLIT_MERGE"))
        by_end = defaultdict(list)
        for r in routes:
            by_end[r[-1].receiver].append(r)
        for m in sorted(by_end):
            branches = disjoint_routes(by_end[m])
            if len(branches) >= config.PATTERN_SPLIT_MIN_BRANCHES:
                patterns.append(split_merge_pattern(s, m, branches))
    return patterns


def routes_from(graph, s: str, max_len: int) -> tuple:
    """All time-respecting simple paths from s with 2..max_len transfers. Returns (routes, complete)."""
    routes, explored = [], 0
    stack = [[e] for e in reversed(later_out_edges(graph, s, (-1, -1)))]
    while stack:
        path = stack.pop()
        explored += 1
        if explored > config.PATTERN_PATH_CAP:
            return routes, False
        if len(path) >= 2:
            routes.append(path)
        if len(path) == max_len:
            continue
        visited = {s} | {e.receiver for e in path}
        last = path[-1]
        for nxt in reversed(later_out_edges(graph, last.receiver, last.pos)):
            if nxt.receiver not in visited:
                stack.append(path + [nxt])
    return routes, True


def disjoint_routes(routes: list) -> list:
    """Greedy: earliest route first (by the positions of its transfers); keep a route only if
    none of its middle accounts is already used by a kept route."""
    kept, used = [], set()
    for r in sorted(routes, key=lambda r: [e.pos for e in r]):
        middle = {e.receiver for e in r[:-1]}
        if not middle & used:
            kept.append(r)
            used |= middle
    return kept


def split_merge_pattern(s: str, m: str, branches: list) -> Pattern:
    txs = [e for b in branches for e in b]
    middle = [e.receiver for b in branches for e in b[:-1]]
    hours = hours_text(max(b[-1].ts_min for b in branches) - min(b[0].ts_min for b in branches))
    return make_pattern(
        "SPLIT_MERGE", [s] + middle + [m], txs,
        {"source": s, "merge": m, "branches": [[e.tx_id for e in b] for b in branches]},
        f"Funds split from {s} into {len(branches)} routes that re-joined at {m} within {hours}.")


# ------------------------------------------------------------------ RAPID_PASS_THROUGH
def rapid_pass_through(edges: list) -> list:
    """D26: t1 = the account's first attributed receipt. Flag it if the attributed amount it sends
    in [t1, t1 + 24 h] is >= 80% of the attributed amount it receives in the same interval."""
    received, sent = defaultdict(list), defaultdict(list)
    for e in edges:
        received[e.receiver].append(e)
        sent[e.sender].append(e)
    patterns = []
    for acct, ins in received.items():
        t1 = min(e.ts_min for e in ins)
        t2 = t1 + config.PATTERN_RAPID_WINDOW_MIN
        ins_w = [e for e in ins if t1 <= e.ts_min <= t2]
        outs_w = [e for e in sent.get(acct, []) if t1 <= e.ts_min <= t2]
        got, gave = sum(e.attributed for e in ins_w), sum(e.attributed for e in outs_w)
        if got > 0 and outs_w and gave >= config.PATTERN_RAPID_SHARE * got * (1 - 1e-9):
            last = max(e.ts_min for e in outs_w)
            patterns.append(make_pattern(
                "RAPID_PASS_THROUGH", [acct], sorted(ins_w + outs_w, key=lambda e: e.pos),
                {"account": acct, "received_usd": got, "sent_usd": gave, "first_receipt_ts": iso_from_minutes(t1)},
                f"{acct} passed on {usd(gave)} ({gave / got:.0%}) of the {usd(got)} suspected funds it received, "
                f"within {hours_text(last - t1)} of first receiving them."))
    return patterns


# ------------------------------------------------------------------ helpers
def make_pattern(kind: str, accounts: list, txs: list, details: dict, explanation: str) -> Pattern:
    details["_first_pos"] = min(e.pos for e in txs)
    return Pattern(type=kind, accounts=accounts, tx_ids=[e.tx_id for e in txs],
                   details=details, explanation=explanation)


def truncated_flag(account: str, kind: str) -> Flag:
    return Flag(code="PATTERN_SEARCH_TRUNCATED", account=account,
                message=f"{kind} search from this account stopped after {config.PATTERN_PATH_CAP:,} paths; "
                        f"some {kind} patterns may be missing.")


def hours_text(minutes: float) -> str:
    if minutes < 60:
        return f"{minutes:.0f} min"
    return f"{minutes / 60:.1f} h".replace(".0 h", " h")


def usd(x: float) -> str:
    return f"{x:,.2f} USD"
