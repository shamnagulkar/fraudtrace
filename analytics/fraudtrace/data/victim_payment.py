"""Simulated victim payment for a laundering attempt (D38). Used by the seed cases (M6) and the
evaluation E2/E3 (M10). It reads ground truth (attempt membership), so it must NEVER be called
by the tracing engine or the investigator API.

The IBM data has no victims: an attempt starts with money already inside the mule network.
To simulate "a victim paid a mule", we pick the payment that brought money INTO the attempt:

  entry account   = the sender of the attempt's earliest transaction (by (ts_min, tx_id))
  victim payment  = the latest non-self transaction INTO the entry account strictly before
                    that earliest transaction
  fallback        = if there is none, the earliest attempt transaction itself, marked
                    "fallback_start" (then the entry account plays the victim and is never traced)

One rule for every typology. With it, the entry account becomes v0, so e.g. all branches of a
FAN-OUT are followed (with the old rule the fan-out account was the "victim").
"""
from typing import NamedTuple

RULE_ENTRY_INFLOW = "entry_inflow"
RULE_FALLBACK_START = "fallback_start"


class VictimPayment(NamedTuple):
    attempt_id: int
    entry_account: str
    attempt_start_tx_id: int     # earliest transaction of the attempt
    source_tx_id: int            # the simulated victim payment (= start tx in the fallback)
    rule: str                    # RULE_ENTRY_INFLOW or RULE_FALLBACK_START


def victim_payment(con, attempt_id: int) -> VictimPayment:
    start_tx, ts_min, entry = con.execute("""
        SELECT a.start_tx_id, t.ts_min, t.from_key
        FROM attempts a JOIN transactions t ON t.tx_id = a.start_tx_id
        WHERE a.attempt_id = ?""", [attempt_id]).fetchone()
    # in_edges holds only non-self transactions; "strictly before" uses the (ts_min, tx_id) order.
    inflow = con.execute("""
        SELECT tx_id FROM in_edges
        WHERE acct = ? AND (ts_min < ? OR (ts_min = ? AND tx_id < ?))
        ORDER BY ts_min DESC, tx_id DESC LIMIT 1""", [entry, ts_min, ts_min, start_tx]).fetchone()
    if inflow:
        return VictimPayment(attempt_id, entry, start_tx, inflow[0], RULE_ENTRY_INFLOW)
    return VictimPayment(attempt_id, entry, start_tx, start_tx, RULE_FALLBACK_START)


def all_victim_payments(con) -> list:
    ids = [r[0] for r in con.execute("SELECT attempt_id FROM attempts ORDER BY attempt_id").fetchall()]
    return [victim_payment(con, i) for i in ids]
