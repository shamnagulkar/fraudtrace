"""Simulated victim payment rule (D38), on the real DuckDB."""
import pytest

from fraudtrace import config
from fraudtrace.data.victim_payment import (RULE_ENTRY_INFLOW, RULE_FALLBACK_START, all_victim_payments)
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


def position(con, tx_id):
    return con.execute("SELECT ts_min, tx_id FROM transactions WHERE tx_id = ?", [tx_id]).fetchone()


def test_every_attempt_gets_a_source(payments):
    assert len(payments) == 370
    assert {p.rule for p in payments} <= {RULE_ENTRY_INFLOW, RULE_FALLBACK_START}


def test_entry_inflow_is_the_latest_payment_into_the_entry_account_before_the_start(con, payments):
    for p in [p for p in payments if p.rule == RULE_ENTRY_INFLOW][:60]:
        frm, to, is_self = con.execute("SELECT from_key, to_key, is_self FROM transactions WHERE tx_id = ?",
                                       [p.source_tx_id]).fetchone()
        assert to == p.entry_account and frm != to and not is_self
        assert position(con, p.source_tx_id) < position(con, p.attempt_start_tx_id)       # strictly before
        # nothing later (but still before the start) flows into the entry account
        src_ts, src_id = position(con, p.source_tx_id)
        st_ts, st_id = position(con, p.attempt_start_tx_id)
        later, = con.execute("""SELECT count(*) FROM in_edges WHERE acct = ?
                                AND (ts_min, tx_id) > (?, ?) AND (ts_min, tx_id) < (?, ?)""",
                             [p.entry_account, src_ts, src_id, st_ts, st_id]).fetchone()
        assert later == 0


def test_entry_account_is_the_sender_of_the_earliest_attempt_transaction(con, payments):
    for p in payments[:60]:
        earliest = con.execute("""SELECT t.tx_id, t.from_key FROM attempt_transactions a
                                  JOIN transactions t USING (tx_id) WHERE a.attempt_id = ?
                                  ORDER BY t.ts_min, t.tx_id LIMIT 1""", [p.attempt_id]).fetchone()
        assert earliest == (p.attempt_start_tx_id, p.entry_account)


def test_fallback_uses_the_attempt_start_and_has_no_earlier_inflow(con, payments):
    fallbacks = [p for p in payments if p.rule == RULE_FALLBACK_START]
    assert fallbacks
    for p in fallbacks:
        assert p.source_tx_id == p.attempt_start_tx_id
        ts, tx = position(con, p.attempt_start_tx_id)
        earlier, = con.execute("""SELECT count(*) FROM in_edges WHERE acct = ?
                                  AND (ts_min < ? OR (ts_min = ? AND tx_id < ?))""",
                               [p.entry_account, ts, ts, tx]).fetchone()
        assert earlier == 0
