"""Tiny reference tracer used ONLY to compute/verify benchmark answer keys.
Implements the semantics in docs/04_ALGORITHMS.md on an in-memory list of transactions."""
import json, sys, heapq
from collections import defaultdict

def opening_balance(txs, acct, pos, mode):
    if mode == "zero":
        return 0.0
    net = 0.0
    for t in txs:
        if (t["ts"], t["id"]) >= pos:
            continue
        if t["from"] == t["to"]:
            continue
        if t["to"] == acct: net += t["amount"]
        if t["from"] == acct: net -= t["amount"]
    return max(0.0, net)

def allocate(ledger, a, method):
    """ledger: list of [amount, suspected(bool), order]; returns (a_star, u). mutates ledger"""
    L = sum(l[0] for l in ledger)
    S = sum(l[0] for l in ledger if l[1])
    draw = min(a, L)
    u = a - draw
    if draw <= 0:
        return 0.0, u
    if method == "proportional":
        a_star = draw * S / L
        f = draw / L
        for l in ledger: l[0] -= l[0] * f
    elif method in ("fifo", "suspected_first"):
        if method == "fifo":
            order = sorted(ledger, key=lambda l: l[2])
        else:
            order = sorted(ledger, key=lambda l: (not l[1], l[2]))
        rem = draw; a_star = 0.0
        for l in order:
            take = min(l[0], rem)
            l[0] -= take; rem -= take
            if l[1]: a_star += take
            if rem <= 1e-12: break
    else:
        raise ValueError(method)
    ledger[:] = [l for l in ledger if l[0] > 1e-9]
    return a_star, u

def trace(txs, source_id, method="proportional", window=7200, hop_limit=6,
          min_amount=None, max_accounts=300, opening_mode="estimated"):
    txs = sorted(txs, key=lambda t: (t["ts"], t["id"]))
    e0 = next(t for t in txs if t["id"] == source_id)
    a0 = e0["amount"]
    eps = min_amount if min_amount is not None else max(1.0, 0.001 * a0)
    pos0 = (e0["ts"], e0["id"])
    ledgers = defaultdict(list); hop = {}; seq = [0]
    def add_lot(acct, amt, susp):
        if amt > 1e-12:
            seq[0] += 1; ledgers[acct].append([amt, susp, seq[0]])
    v0 = e0["to"]
    victim = e0["from"]  # never activated; money sent back to it is EXIT_RETURNED_TO_VICTIM (D20)
    add_lot(v0, opening_balance(txs, v0, pos0, opening_mode), False)
    add_lot(v0, a0, True)
    hop[v0] = 1
    edges = [{"tx": e0["id"], "from": e0["from"], "to": v0, "observed": a0, "attributed": a0,
              "unattributed": 0.0, "unresolved": 0.0, "hop": 1, "status": "SOURCE"}]
    exits = {"hop_limit": 0.0, "below_threshold": 0.0, "size_cap": 0.0, "returned_to_victim": 0.0}
    truncated = False
    for t in txs:
        if (t["ts"], t["id"]) <= pos0: continue
        if t["ts"] > e0["ts"] + window: break
        x, y, a = t["from"], t["to"], t["amount"]
        if x == y: continue
        x_act, y_act = x in hop, y in hop
        if not x_act and not y_act: continue
        a_star, u = (allocate(ledgers[x], a, method) if x_act else (0.0, 0.0))
        status = None
        if a_star > 1e-12:
            if y_act:
                hop[y] = min(hop[y], hop[x] + 1)  # money stays inside the traced set
                status = "TRACED"
            elif y == victim:  # checked before the other exits: returned money is always counted as returned
                exits["returned_to_victim"] += a_star; status = "EXIT_RETURNED_TO_VICTIM"
            elif hop[x] >= hop_limit:
                exits["hop_limit"] += a_star; status = "EXIT_HOP_LIMIT"
            elif not y_act and a_star < eps:
                exits["below_threshold"] += a_star; status = "EXIT_BELOW_THRESHOLD"
            elif not y_act and len(hop) >= max_accounts:
                exits["size_cap"] += a_star; status = "EXIT_SIZE_CAP"; truncated = True
            else:
                if not y_act:
                    add_lot(y, opening_balance(txs, y, (t["ts"], t["id"]), opening_mode), False)
                    hop[y] = hop[x] + 1
                else:
                    hop[y] = min(hop[y], hop[x] + 1)
                status = "TRACED"
            edges.append({"tx": t["id"], "from": x, "to": y, "observed": a, "attributed": round(a_star, 6),
                          "unattributed": round(a - a_star - u, 6), "unresolved": round(u, 6),
                          "hop": hop[x] + 1, "status": status})
        if y in hop and (status == "TRACED"):
            add_lot(y, a_star, True); add_lot(y, a - a_star, False)
        elif y in hop:
            add_lot(y, a - a_star, False)  # unsuspected credit (mixing) or exit case where y already active
    held = {acct: round(sum(l[0] for l in ledgers[acct] if l[1]), 6) for acct in hop}
    held = {k: v for k, v in held.items() if v > 1e-9}
    total = sum(held.values()) + sum(exits.values())
    return {"source_amount": a0, "held_at_window_end": held,
            "exits": {k: round(v, 6) for k, v in exits.items()},
            "conservation_ok": abs(total - a0) < 1e-6, "truncated": truncated,
            "trace_edges": [e for e in edges if e["status"] in ("SOURCE", "TRACED")],
            "exit_edges": [e for e in edges if e["status"].startswith("EXIT")]}

if __name__ == "__main__":
    case = json.load(open(sys.argv[1]))
    for m in ["proportional", "fifo", "suspected_first"]:
        r = trace(case["transactions"], case["source_tx_id"], method=m, **case.get("params", {}))
        print(m, json.dumps({k: r[k] for k in ["held_at_window_end", "exits", "conservation_ok", "truncated"]}),
              [(e["tx"], e["attributed"], e["unresolved"]) for e in r["trace_edges"]])
