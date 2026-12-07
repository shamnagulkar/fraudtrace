"""Read-only queries behind the API's lookup endpoints.

Ground-truth safety (FR14): every query lists its columns explicitly. `is_laundering` is never
selected, and the attempts tables are never read here.
"""
from fraudtrace.api.schemas import AccountSummary, SearchFilters, TransactionRecord
from fraudtrace.tracing.timefmt import iso_from_minutes

RECORD_COLUMNS = ("tx_id, ts_min, from_bank, from_account, from_key, to_bank, to_account, to_key, "
                  "amount_paid, payment_currency, amount_received, receiving_currency, payment_format, "
                  "amount_usd, is_self")


def record(row) -> TransactionRecord:
    (tx_id, ts_min, from_bank, from_account, from_key, to_bank, to_account, to_key,
     amount_paid, pay_cur, amount_received, recv_cur, fmt, amount_usd, is_self) = row
    return TransactionRecord(
        tx_id=tx_id, ts=iso_from_minutes(ts_min), from_bank=from_bank, from_account=from_account,
        from_key=from_key, to_bank=to_bank, to_account=to_account, to_key=to_key,
        amount_paid=amount_paid, payment_currency=pay_cur, amount_received=amount_received,
        receiving_currency=recv_cur, payment_format=fmt, amount_usd=amount_usd, is_self_transfer=is_self)


def transaction(con, tx_id: int):
    row = con.execute(f"SELECT {RECORD_COLUMNS} FROM transactions WHERE tx_id = ?", [tx_id]).fetchone()
    return record(row) if row else None


def search(con, f: SearchFilters, limit: int, offset: int) -> tuple:
    """Transactions matching every given filter, oldest first. Returns (total, records).
    bank/account match either side of the transfer; together they must match the same side."""
    where, args = [], []
    if f.bank is not None and f.account is not None:
        where.append("((from_bank = ? AND from_account = ?) OR (to_bank = ? AND to_account = ?))")
        args += [f.bank, f.account, f.bank, f.account]
    elif f.bank is not None:
        where.append("(from_bank = ? OR to_bank = ?)")
        args += [f.bank, f.bank]
    elif f.account is not None:
        where.append("(from_account = ? OR to_account = ?)")
        args += [f.account, f.account]
    for clause, value in (("ts >= ?", f.from_ts), ("ts <= ?", f.to_ts),
                          ("amount_usd >= ?", f.min_usd), ("amount_usd <= ?", f.max_usd)):
        if value is not None:
            where.append(clause)
            args.append(value)
    condition = " AND ".join(where) or "TRUE"
    total, = con.execute(f"SELECT count(*) FROM transactions WHERE {condition}", args).fetchone()
    rows = con.execute(f"SELECT {RECORD_COLUMNS} FROM transactions WHERE {condition} "
                       f"ORDER BY ts_min, tx_id LIMIT ? OFFSET ?", args + [limit, offset]).fetchall()
    return total, [record(r) for r in rows]


def account_summary(con, account_key: str):
    """Totals use the non-self edge tables; self-transfers are counted separately (R7)."""
    info = con.execute("SELECT bank, account, bank_name, entity_name FROM accounts WHERE account_key = ?",
                       [account_key]).fetchone()
    flows = {}
    for side, table in (("in", "in_edges"), ("out", "out_edges")):
        flows[side] = con.execute(f"SELECT count(*), coalesce(sum(amount_usd), 0), min(ts_min), max(ts_min) "
                                  f"FROM {table} WHERE acct = ?", [account_key]).fetchone()
    self_count, self_first, self_last = con.execute(
        "SELECT count(*), min(ts_min), max(ts_min) FROM transactions WHERE from_key = ? AND is_self",
        [account_key]).fetchone()
    if info is None and flows["in"][0] == 0 and flows["out"][0] == 0 and self_count == 0:
        return None                                              # unknown account
    times = [t for t in (flows["in"][2], flows["in"][3], flows["out"][2], flows["out"][3], self_first, self_last)
             if t is not None]
    bank, account = (info[0], info[1]) if info else account_key.split("-", 1)
    return AccountSummary(
        account_key=account_key, bank=bank, account=account,
        bank_name=info[2] if info else None, entity_name=info[3] if info else None,
        first_seen=iso_from_minutes(min(times)) if times else None,
        last_seen=iso_from_minutes(max(times)) if times else None,
        in_count=flows["in"][0], in_usd=flows["in"][1], out_count=flows["out"][0], out_usd=flows["out"][1],
        self_transfer_count=self_count)
