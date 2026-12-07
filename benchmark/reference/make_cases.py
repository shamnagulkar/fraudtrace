"""Builds benchmark/cases/*.json with answer keys computed by ref_tracer.py."""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ref_tracer import trace

D = 1440  # minutes per day
H = 60
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "cases")  # works from any folder
os.makedirs(OUT, exist_ok=True)

def tx(i, f, t, amt, ts):
    return {"id": i, "from": f, "to": t, "amount": amt, "ts": ts}

T0 = 2 * D  # reported transaction happens on day 2 so that "before" history can exist

cases = [
 dict(id="B01", name="Simple chain", tests="basic forward tracing, all methods equal",
      transactions=[tx("t0","V","A",1000,T0), tx("t1","A","B",1000,T0+H), tx("t2","B","C",1000,T0+2*H)],
      source_tx_id="t0", expected_patterns=[]),
 dict(id="B02", name="Mixed balance (report TC11)", tests="allocation methods differ; opening balance estimated from history",
      transactions=[tx("p1","X","A",10000,T0-D), tx("t0","V","A",20000,T0), tx("t1","A","B",15000,T0+H)],
      source_tx_id="t0", expected_patterns=[]),
 dict(id="B03", name="Split-and-merge (report TC8)", tests="SPLIT_MERGE detected with both branches; FAN_OUT not detected (only 2 receivers)",
      transactions=[tx("t0","V","A",900,T0), tx("t1","A","B",400,T0+H), tx("t2","A","C",500,T0+2*H),
                    tx("t3","B","D",400,T0+3*H), tx("t4","C","D",500,T0+4*H), tx("t5","D","E",900,T0+5*H)],
      source_tx_id="t0", expected_patterns=[{"type":"SPLIT_MERGE","source":"A","merge":"D","branches":[["t1","t3"],["t2","t4"]]}]),
 dict(id="B04", name="Fan-out 1->5 (report TC7)", tests="FAN_OUT at A with 5 receivers",
      transactions=[tx("t0","V","A",5000,T0)] + [tx(f"t{i}","A",f"B{i}",1000,T0+i*H) for i in range(1,6)],
      source_tx_id="t0", expected_patterns=[{"type":"FAN_OUT","account":"A","tx_ids":["t1","t2","t3","t4","t5"]}]),
 dict(id="B05", name="Cycle A->B->C->A then out (report TC12)", tests="terminates, CYCLE reported, nothing double-counted",
      transactions=[tx("t0","V","A",1000,T0), tx("t1","A","B",1000,T0+H), tx("t2","B","C",1000,T0+2*H),
                    tx("t3","C","A",1000,T0+3*H), tx("t4","A","D",1000,T0+4*H)],
      source_tx_id="t0", expected_patterns=[{"type":"CYCLE","accounts":["A","B","C"],"tx_ids":["t1","t2","t3"]}]),
 dict(id="B06", name="Time order (report TC9)", tests="edge before the reported txn is never traced; it lowers A's estimated opening balance to 0",
      transactions=[tx("p1","A","B",1000,T0-D), tx("t0","V","A",1000,T0), tx("t1","A","C",600,T0+H)],
      source_tx_id="t0", expected_patterns=[]),
 dict(id="B07a", name="Time window (report TC10)", tests="C->D happens after t0+5 days, so it is excluded; C still holds the funds",
      transactions=[tx("t0","V","A",1000,T0), tx("t1","A","B",1000,T0+D), tx("t2","B","C",1000,T0+2*D), tx("t3","C","D",1000,T0+8*D)],
      source_tx_id="t0", expected_patterns=[]),
 dict(id="B07b", name="Hop limit (report TC10)", tests="hop_limit=2: B->C leaves the trace and is counted as EXIT_HOP_LIMIT",
      params={"hop_limit": 2},
      transactions=[tx("t0","V","A",1000,T0), tx("t1","A","B",1000,T0+H), tx("t2","B","C",1000,T0+2*H), tx("t3","C","D",1000,T0+3*H)],
      source_tx_id="t0", expected_patterns=[]),
 dict(id="B08", name="Self-transfer", tests="A->A is ignored (not a hop, not an exit)",
      transactions=[tx("t0","V","A",1000,T0), tx("t1","A","A",500,T0+H), tx("t2","A","B",1000,T0+2*H)],
      source_tx_id="t0", expected_patterns=[]),
 dict(id="B09", name="Unexplained shortfall (report TC13)", tests="A sends more than its known balance: 500 recorded as unresolved; evidence completeness flag raised",
      transactions=[tx("t0","V","A",1000,T0), tx("t1","A","B",1500,T0+H)],
      source_tx_id="t0", expected_patterns=[], expected_flags=["UNEXPLAINED_SHORTFALL"]),
 dict(id="B10", name="Downstream mixing", tests="unrelated inflow into a traced account dilutes it; methods differ",
      transactions=[tx("t0","V","A",1000,T0), tx("t1","A","B",1000,T0+H), tx("t2","X","B",3000,T0+2*H), tx("t3","B","C",2000,T0+3*H)],
      source_tx_id="t0", expected_patterns=[]),
 dict(id="B11", name="Below follow-threshold", tests="tiny attributed share (0.5 < 1.0) is not followed; counted as EXIT_BELOW_THRESHOLD",
      transactions=[tx("p1","X","B",99000,T0-D), tx("t0","V","B",1000,T0), tx("t1","B","C",50,T0+H)],
      source_tx_id="t0", expected_patterns=[]),
 dict(id="B12", name="Fan-out + fan-in + split-merge with 3 branches", tests="FAN_OUT at A, FAN_IN at D, SPLIT_MERGE A->D with 3 branches",
      transactions=[tx("t0","V","A",3000,T0), tx("t1","A","B1",1000,T0+H), tx("t2","A","B2",1000,T0+2*H), tx("t3","A","B3",1000,T0+3*H),
                    tx("t4","B1","D",1000,T0+4*H), tx("t5","B2","D",1000,T0+5*H), tx("t6","B3","D",1000,T0+6*H)],
      source_tx_id="t0", expected_patterns=[{"type":"FAN_OUT","account":"A","tx_ids":["t1","t2","t3"]},
                                            {"type":"FAN_IN","account":"D","tx_ids":["t4","t5","t6"]},
                                            {"type":"SPLIT_MERGE","source":"A","merge":"D","branches":[["t1","t4"],["t2","t5"],["t3","t6"]]}]),
 dict(id="B13", name="Size cap", tests="max_accounts=3: the 4th account cannot be added; trace marked truncated, amount counted as EXIT_SIZE_CAP",
      params={"max_accounts": 3},
      transactions=[tx("t0","V","A",1000,T0), tx("t1","A","B",500,T0+H), tx("t2","A","C",300,T0+2*H), tx("t3","A","E",200,T0+3*H)],
      source_tx_id="t0", expected_patterns=[]),
 dict(id="B14", name="Money sent back to the victim", tests="A->V is EXIT_RETURNED_TO_VICTIM (D20): V is never activated, 300 counts as returned_to_victim",
      transactions=[tx("t0","V","A",1000,T0), tx("t1","A","V",300,T0+H), tx("t2","A","B",700,T0+2*H)],
      source_tx_id="t0", expected_patterns=[]),
 dict(id="B15", name="Fan-in 5->1 (report TC7)", tests="FAN_IN at D with 5 senders; a chain, so no SPLIT_MERGE (all routes share B-accounts) and no FAN_OUT (each B pays 2 accounts)",
      transactions=[tx("t0","V","A",5000,T0), tx("t1","A","B1",5000,T0+H),
                    tx("t2","B1","D",1000,T0+2*H), tx("t3","B1","B2",4000,T0+3*H),
                    tx("t4","B2","D",1000,T0+4*H), tx("t5","B2","B3",3000,T0+5*H),
                    tx("t6","B3","D",1000,T0+6*H), tx("t7","B3","B4",2000,T0+7*H),
                    tx("t8","B4","D",1000,T0+8*H), tx("t9","B4","B5",1000,T0+9*H),
                    tx("t10","B5","D",1000,T0+10*H)],
      source_tx_id="t0", expected_patterns=[{"type":"FAN_IN","account":"D","tx_ids":["t2","t4","t6","t8","t10"]}]),
]

summary = []
for c in cases:
    exp = {}
    for m in ["proportional", "fifo", "suspected_first"]:
        r = trace(c["transactions"], c["source_tx_id"], method=m, **c.get("params", {}))
        assert r["conservation_ok"], (c["id"], m)
        # returned_to_victim (D20) is written only when non-zero, so the keys of cases made before
        # it existed stay byte-identical; the test adapter treats a missing value as 0.
        exits = {k: v for k, v in r["exits"].items() if k != "returned_to_victim" or v}
        exp[m] = {"held_at_window_end": r["held_at_window_end"], "exits": exits, "truncated": r["truncated"],
                  "trace_edges": [{k: e[k] for k in ["tx","observed","attributed","unattributed","unresolved","hop"]} for e in r["trace_edges"]],
                  "exit_edges": [{k: e[k] for k in ["tx","attributed","status"]} for e in r["exit_edges"]]}
    c["expected"] = exp
    c.setdefault("params", {})
    c["pattern_types_checked"] = ["FAN_OUT","FAN_IN","CYCLE","SPLIT_MERGE"]
    c["pattern_note"] = "expected_patterns lists ALL patterns of the checked types (exact match). RAPID_PASS_THROUGH is tested separately in test_patterns.py."
    c.setdefault("expected_flags", [])
    c["note"] = "Amounts are USD. ts = minutes since dataset start. Expected values computed by the reference semantics in docs/04_ALGORITHMS.md."
    json.dump(c, open(f"{OUT}/{c['id']}.json", "w"), indent=2)
    summary.append((c["id"], {m: (exp[m]["held_at_window_end"], {k:v for k,v in exp[m]["exits"].items() if v}) for m in exp}))

for s in summary:
    print(s[0]); [print("   ", m, v) for m, v in s[1].items()]
