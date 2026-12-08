"""Simulated victim payment rule (D38, 3-step order), on the real DuckDB."""
import pytest

from fraudtrace import config
from fraudtrace.data.victim_payment import (LOOKBACK_MIN, RULE_FALLBACK_START, RULE_INFLOW_GE_FIRST,
                                            RULE_INFLOW_LARGEST, RULES, all_victim_payments)
from fraudtrace.tracing import store as store_mod

pytestmark = pytest.mark.skipif(not config.DUCKDB_PATH.is_file(), reason="run `make data` first")


@pytest.fixture(scope="module")
def con():
    c = store_mod.connect()
    yield c
    c.close()


@pytest.fixture(scope="module")
def payments(con):
    return all_victim_payments(con)


def tx(con, tx_id):
    return con.execute("SELECT ts_min, tx_id, from_key, to_key, is_self, amount_usd FROM transactions WHERE tx_id = ?",
                       [tx_id]).fetchone()


def lookback(con, p):
    """Eligible payments into the entry account in [start - 120 h, start position): non-self,
    not laundering, sender in no attempt (O-E). Written independently of the module (SQL only)."""
    ts, tid, *_ = tx(con, p.attempt_start_tx_id)
    return con.execute("""
        WITH acc AS (SELECT t.from_key AS k FROM attempt_transactions JOIN transactions t USING (tx_id)
                     UNION SELECT t.to_key FROM attempt_transactions JOIN transactions t USING (tx_id))
        SELECT t.tx_id, t.ts_min, t.amount_usd FROM transactions t
        WHERE t.to_key = ? AND NOT t.is_self AND t.is_laundering = 0 AND t.ts_min >= ?
          AND (t.ts_min, t.tx_id) < (?, ?) AND t.from_key NOT IN (SELECT k FROM acc)""",
        [p.entry_account, ts - LOOKBACK_MIN, ts, tid]).fetchall()


def test_inflow_sources_are_ordinary_payments_from_accounts_outside_every_attempt(con, payments):
    """O-E: the simulated victim is never another network's account and the payment is not laundering."""
    acc = {r[0] for r in con.execute("""SELECT t.from_key FROM attempt_transactions JOIN transactions t USING (tx_id)
                                         UNION SELECT t.to_key FROM attempt_transactions JOIN transactions t USING (tx_id)""").fetchall()}
    for p in [p for p in payments if p.rule != RULE_FALLBACK_START]:
        frm, laundering = con.execute("SELECT from_key, is_laundering FROM transactions WHERE tx_id = ?",
                                      [p.source_tx_id]).fetchone()
        assert frm not in acc and laundering == 0


def test_every_attempt_gets_one_source_and_a_rule(payments):
    assert len(payments) == 370
    assert {p.rule for p in payments} <= set(RULES)
    assert all(p.rule in RULES for p in payments)


def test_entry_account_is_the_sender_of_the_earliest_attempt_transaction(con, payments):
    for p in payments:
        earliest = con.execute("""SELECT t.tx_id, t.from_key FROM attempt_transactions a
                                  JOIN transactions t USING (tx_id) WHERE a.attempt_id = ?
                                  ORDER BY t.ts_min, t.tx_id LIMIT 1""", [p.attempt_id]).fetchone()
        assert earliest == (p.attempt_start_tx_id, p.entry_account)


def test_inflow_ge_first_is_the_latest_large_enough_payment(con, payments):
    for p in [p for p in payments if p.rule == RULE_INFLOW_GE_FIRST]:
        ts, tid, frm, to, is_self, amount = tx(con, p.source_tx_id)
        start = tx(con, p.attempt_start_tx_id)
        assert to == p.entry_account and not is_self and frm != to
        assert (ts, tid) < start[:2] and ts >= start[0] - LOOKBACK_MIN
        assert amount >= start[5]
        later_big = [r for r in lookback(con, p) if r[2] >= start[5] and (r[1], r[0]) > (ts, tid)]
        assert later_big == []


def test_inflow_largest_only_when_no_payment_is_large_enough(con, payments):
    for p in [p for p in payments if p.rule == RULE_INFLOW_LARGEST]:
        start = tx(con, p.attempt_start_tx_id)
        rows = lookback(con, p)
        assert rows and all(r[2] < start[5] for r in rows)
        assert tx(con, p.source_tx_id)[5] == max(r[2] for r in rows)


def test_fallback_only_when_the_lookback_is_empty(con, payments):
    for p in [p for p in payments if p.rule == RULE_FALLBACK_START]:
        assert p.source_tx_id == p.attempt_start_tx_id
        assert lookback(con, p) == []
