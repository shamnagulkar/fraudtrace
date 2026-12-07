"""Simulated victim payment for a laundering attempt (D38). Used by the seed cases (M6) and the
evaluation E2/E3 (M10). It reads ground truth (attempt membership), so it must NEVER be called
by the tracing engine or the investigator API.

This is a SIMULATION ASSUMPTION, and reports must say so: the IBM data has no victims, because
an attempt starts with money already inside the mule network. To simulate "a victim paid a mule",
we pick a payment that brought money INTO the attempt:

  entry account = the sender of the attempt's earliest transaction ("start", by (ts_min, tx_id))
  look-back     = non-self payments into the entry account in the 120 h before the start
                  (strictly before the start's position)
  1. inflow_ge_first : the LATEST look-back payment with amount_usd >= the start's amount_usd
  2. inflow_largest  : otherwise the LARGEST look-back payment (ties: the latest)
  3. fallback_start  : otherwise the start itself (the entry account then plays the victim)

Why a minimum amount: a tiny inflow is used up by the first transfer out, so most of the attempt
could never be traced from it (O-D). One rule for every typology; the rule used is stored per case.
"""
from typing import NamedTuple

RULE_INFLOW_GE_FIRST = "inflow_ge_first"
RULE_INFLOW_LARGEST = "inflow_largest"
RULE_FALLBACK_START = "fallback_start"
RULES = [RULE_INFLOW_GE_FIRST, RULE_INFLOW_LARGEST, RULE_FALLBACK_START]
LOOKBACK_MIN = 120 * 60        # the default trace window, 120 h


class VictimPayment(NamedTuple):
    attempt_id: int
    entry_account: str
    attempt_start_tx_id: int     # earliest transaction of the attempt
    source_tx_id: int            # the simulated victim payment (= start tx in the fallback)
    rule: str                    # one of RULES


def victim_payment(con, attempt_id: int) -> VictimPayment:
    start_tx, ts_min, entry, start_usd = con.execute("""
        SELECT a.start_tx_id, t.ts_min, t.from_key, t.amount_usd
        FROM attempts a JOIN transactions t ON t.tx_id = a.start_tx_id
        WHERE a.attempt_id = ?""", [attempt_id]).fetchone()
    # in_edges holds only non-self transactions. Look-back: [start - 120 h, start position).
    lookback = con.execute("""
        SELECT tx_id, ts_min, amount_usd FROM in_edges
        WHERE acct = ? AND ts_min >= ? AND (ts_min < ? OR (ts_min = ? AND tx_id < ?))""",
        [entry, ts_min - LOOKBACK_MIN, ts_min, ts_min, start_tx]).fetchall()

    big_enough = [r for r in lookback if r[2] >= start_usd]
    if big_enough:
        latest = max(big_enough, key=lambda r: (r[1], r[0]))                # latest position
        return VictimPayment(attempt_id, entry, start_tx, latest[0], RULE_INFLOW_GE_FIRST)
    if lookback:
        largest = max(lookback, key=lambda r: (r[2], r[1], r[0]))           # largest; ties -> latest
        return VictimPayment(attempt_id, entry, start_tx, largest[0], RULE_INFLOW_LARGEST)
    return VictimPayment(attempt_id, entry, start_tx, start_tx, RULE_FALLBACK_START)


def all_victim_payments(con) -> list:
    ids = [r[0] for r in con.execute("SELECT attempt_id FROM attempts ORDER BY attempt_id").fetchall()]
    return [victim_payment(con, i) for i in ids]
