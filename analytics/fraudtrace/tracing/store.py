"""Every database query the tracing engine needs, in one place.

The engine never loads the 5M transactions. It asks only for:
  - the source transaction,
  - an account's opening balance at the moment it is activated,
  - an account's transactions from its activation until the end of the window,
  - how busy an account is in the window,
  - display details for the transactions and accounts that end up in the trace.
Each of these is a lookup on one account, served by the sorted, indexed edge tables.
"""
import math
from typing import NamedTuple

import duckdb

from fraudtrace import config


class Event(NamedTuple):
    """One transaction as the tracer sees it. Ordered by (ts_min, tx_id) = its position."""
    ts_min: int
    tx_id: int
    sender: str
    receiver: str
    amount: float          # amount_usd (R6: the same value is debited and credited)


class SourceNotFound(ValueError):
    """The source transaction does not exist (API: 404)."""


class SelfTransferSource(ValueError):
    """A self-transfer cannot be a trace source: it moves no money between accounts (API: 422)."""


def connect(db_path=config.DUCKDB_PATH) -> duckdb.DuckDBPyConnection:
    """Read-only connection with the API memory cap (D19)."""
    con = duckdb.connect(str(db_path), read_only=True)
    con.execute(f"SET memory_limit='{config.DUCKDB_API_MEMORY_LIMIT}'")
    return con


# "Strictly after position (t, id)" and "strictly before position (t, id)". Transactions in the
# same minute are ordered by tx_id (the data has minute resolution only).
AFTER = "(ts_min > ? OR (ts_min = ? AND tx_id > ?))"
BEFORE = "(ts_min < ? OR (ts_min = ? AND tx_id < ?))"


class TransactionStore:
    def __init__(self, con: duckdb.DuckDBPyConnection):
        self.con = con

    def source(self, tx_id: int) -> Event:
        row = self.con.execute("""SELECT ts_min, tx_id, from_key, to_key, amount_usd, is_self
                                  FROM transactions WHERE tx_id = ?""", [tx_id]).fetchone()
        if row is None:
            raise SourceNotFound(f"transaction {tx_id} does not exist")
        if row[5]:
            raise SelfTransferSource(f"transaction {tx_id} is a self-transfer and cannot be a trace source")
        return Event(*row[:5])

    def opening_balance(self, account: str, ts_min: int, tx_id: int) -> float:
        """Estimated lower bound (04 §2.3): max(0, received − sent) before the position, using
        all non-self transactions since the dataset start (i.e. assuming a zero balance on 1 Sep).

        The sums use math.fsum, which is exactly rounded and therefore does not depend on the
        order in which the database returns the rows: the same input always gives the same value.
        """
        position = [account, ts_min, ts_min, tx_id]
        received = self.con.execute(f"SELECT amount_usd FROM in_edges WHERE acct = ? AND {BEFORE}", position).fetchall()
        sent = self.con.execute(f"SELECT amount_usd FROM out_edges WHERE acct = ? AND {BEFORE}", position).fetchall()
        return max(0.0, math.fsum(r[0] for r in received) - math.fsum(r[0] for r in sent))

    def events_after(self, account: str, ts_min: int, tx_id: int, end_min: float) -> list:
        """All non-self transactions of `account` strictly after the position and up to end_min."""
        args = [account, end_min, ts_min, ts_min, tx_id]
        rows = self.con.execute(f"""
            SELECT ts_min, tx_id, acct, other, amount_usd FROM out_edges
            WHERE acct = ? AND ts_min <= ? AND {AFTER}
            UNION ALL
            SELECT ts_min, tx_id, other, acct, amount_usd FROM in_edges
            WHERE acct = ? AND ts_min <= ? AND {AFTER}""", args + args).fetchall()
        return [Event(*r) for r in rows]

    def activity_count(self, account: str, start_min: int, end_min: float) -> int:
        """Number of non-self transactions of the account inside the trace window."""
        args = [account, start_min, end_min]
        return self.con.execute("""
            SELECT (SELECT count(*) FROM out_edges WHERE acct = ? AND ts_min BETWEEN ? AND ?)
                 + (SELECT count(*) FROM in_edges  WHERE acct = ? AND ts_min BETWEEN ? AND ?)""",
                                args + args).fetchone()[0]

    def transaction_details(self, tx_ids) -> dict:
        """Display fields for the given transactions. Never includes is_laundering (FR14)."""
        if not tx_ids:
            return {}
        rows = self.con.execute("""
            SELECT tx_id, payment_format, amount_paid, payment_currency, amount_received, receiving_currency
            FROM transactions WHERE tx_id IN (SELECT unnest(?))""", [list(tx_ids)]).fetchall()
        return {r[0]: r[1:] for r in rows}

    def account_details(self, accounts) -> dict:
        if not accounts:
            return {}
        rows = self.con.execute("""SELECT account_key, bank, entity_name FROM accounts
                                   WHERE account_key IN (SELECT unnest(?))""", [list(accounts)]).fetchall()
        return {r[0]: r[1:] for r in rows}

    def data_version(self) -> str:
        row = self.con.execute("SELECT value FROM build_manifest WHERE key = 'data_version'").fetchone()
        return row[0] if row else "unknown"

    def risk_score_coverage(self, tx_ids) -> tuple:
        """(number of these transactions with a stored risk score, model_version), or None if the
        risk model has not been trained (no tx_scores table). Read only for the evidence
        checklist: risk scores never change tracing (CLAUDE.md rule 7)."""
        exists, = self.con.execute(
            "SELECT count(*) FROM information_schema.tables WHERE table_name = 'tx_scores'").fetchone()
        if not exists:
            return None
        ids = list(tx_ids)
        if not ids:
            return 0, None
        placeholders = ", ".join("?" * len(ids))
        n, version = self.con.execute(f"SELECT count(*), any_value(model_version) FROM tx_scores "
                                      f"WHERE tx_id IN ({placeholders})", ids).fetchone()
        return n, version
