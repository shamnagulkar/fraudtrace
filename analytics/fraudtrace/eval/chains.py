"""Ground truth and baselines for E2/E3 (06 §2). EVALUATION ONLY: reads attempt membership and labels.

- `load_attempts`: the 370 named laundering attempts, their own transactions, and the simulated
  victim payment of each (D38 + D46; a simulation assumption).
- `reachable`: the attempt transactions a perfect tracer could reach. Time-respecting paths that use
  only the attempt's own transactions, starting at the entry account at the source time.
- `naive_bfs`: the baseline. Follow EVERY outgoing transaction (time-respecting, same window and hop
  limit, no amounts, no follow threshold, no size cap).
"""
from collections import defaultdict
from typing import NamedTuple

from fraudtrace.data.victim_payment import RULE_FALLBACK_START, all_victim_payments

# A transaction's position (ts_min, tx_id) as one sortable integer. tx_id < 10^7 on HI-Small.
POS_FACTOR = 10_000_000


def pos(ts_min: int, tx_id: int) -> int:
    return ts_min * POS_FACTOR + tx_id


class AttemptEdge(NamedTuple):
    tx_id: int
    sender: str
    receiver: str
    ts_min: int
    amount_usd: float


class Attempt(NamedTuple):
    attempt_id: int
    typology: str
    rule: str                    # how the victim payment was chosen (D38/D46)
    source_tx_id: int            # the simulated victim payment
    source_pos: int
    entry_account: str
    edges: list                  # the attempt's own NON-self transactions (self-transfers move no money, R7)
    accounts: set                # every account of the attempt (senders and receivers)


def load_attempts(con) -> list:
    payments = {p.attempt_id: p for p in all_victim_payments(con)}
    typology = dict(con.execute("SELECT attempt_id, typology FROM attempts").fetchall())
    edges = defaultdict(list)
    accounts = defaultdict(set)
    for aid, tx, s, r, ts, usd, is_self in con.execute("""
            SELECT a.attempt_id, t.tx_id, t.from_key, t.to_key, t.ts_min, t.amount_usd, t.is_self
            FROM attempt_transactions a JOIN transactions t USING (tx_id) ORDER BY t.ts_min, t.tx_id""").fetchall():
        accounts[aid] |= {s, r}
        if not is_self:
            edges[aid].append(AttemptEdge(tx, s, r, ts, usd))
    src_ts = dict(con.execute(f"""SELECT tx_id, ts_min FROM transactions
                                  WHERE tx_id IN ({",".join(str(p.source_tx_id) for p in payments.values())})""").fetchall())
    return [Attempt(aid, typology[aid], p.rule, p.source_tx_id, pos(src_ts[p.source_tx_id], p.source_tx_id),
                    p.entry_account, edges[aid], accounts[aid])
            for aid, p in sorted(payments.items())]


def reachable(attempt: Attempt) -> tuple:
    """(reachable tx_ids, reachable accounts) of one attempt, by a separate simple sweep.

    Walk the attempt's transactions in time order. The entry account holds suspected money from the
    source position on; an attempt transaction is reachable if its sender holds suspected money
    at an EARLIER position (the entry account: at or after the source, 06 §2 E2), and then its
    receiver holds suspected money from that transaction on. Accounts = the receivers reached, plus
    the entry account when it is not the victim (in fallback_start the entry account IS the
    victim, which the engine never traces)."""
    since = {attempt.entry_account: attempt.source_pos}
    tx_ids, receivers = set(), set()
    for e in attempt.edges:                                   # already in (ts_min, tx_id) order
        p = pos(e.ts_min, e.tx_id)
        start = since.get(e.sender)
        if start is None:
            continue
        ok = p >= start if e.sender == attempt.entry_account else p > start
        if ok:
            tx_ids.add(e.tx_id)
            receivers.add(e.receiver)
            if e.receiver not in since or p < since[e.receiver]:
                since[e.receiver] = p
    accounts = set(receivers)
    if attempt.rule == RULE_FALLBACK_START:
        accounts.discard(attempt.entry_account)    # the victim: money sent back to it is an exit (D20)
    else:
        accounts.add(attempt.entry_account)        # v0, the receiver of the victim payment
    return tx_ids, accounts


def naive_bfs(con, source_tx_id: int, window_hours: float, hop_limit: int,
              attempt_tx_ids: set, attempt_accounts: set) -> dict:
    """Baseline: time-respecting BFS that follows every outgoing transaction.

    The source is transaction 1, so its receiver v0 is at hop 1. arr[a] = the earliest position at
    which account a is reached by a time-respecting path of at most k transactions; it is relaxed
    level by level (Bellman-Ford), only from accounts whose arrival improved. As in the engine, an
    account at the hop limit does not pass money on: the shown edges are those SENT by accounts
    reached with at most hop_limit - 1 transactions, after they were reached, inside the window.
    Done in DuckDB, because the reached set can be very large."""
    ts0, v0 = con.execute("SELECT ts_min, to_key FROM transactions WHERE tx_id = ?", [source_tx_id]).fetchone()
    end = ts0 + int(window_hours * 60)
    con.execute(f"""CREATE OR REPLACE TEMP TABLE win AS
        SELECT tx_id, acct, other, ts_min::BIGINT * {POS_FACTOR} + tx_id AS pos FROM out_edges
        WHERE ts_min BETWEEN {ts0} AND {end}""")
    con.execute("CREATE OR REPLACE TEMP TABLE arr (acct VARCHAR PRIMARY KEY, pos BIGINT)")
    con.execute("INSERT INTO arr VALUES (?, ?)", [v0, pos(ts0, source_tx_id)])
    con.execute("CREATE OR REPLACE TEMP TABLE frontier AS SELECT * FROM arr")
    for _ in range(hop_limit - 2):                        # arr: accounts reached with <= hop_limit-1 transactions
        con.execute("""CREATE OR REPLACE TEMP TABLE cand AS
            SELECT w.other AS acct, min(w.pos) AS pos FROM win w JOIN frontier f ON w.acct = f.acct
            WHERE w.pos > f.pos GROUP BY w.other""")
        con.execute("""CREATE OR REPLACE TEMP TABLE frontier AS
            SELECT c.acct, c.pos FROM cand c LEFT JOIN arr a ON a.acct = c.acct WHERE a.acct IS NULL OR c.pos < a.pos""")
        if con.execute("SELECT count(*) FROM frontier").fetchone()[0] == 0:
            break
        con.execute("INSERT OR REPLACE INTO arr SELECT acct, pos FROM frontier")
    con.execute("""CREATE OR REPLACE TEMP TABLE shown AS
        SELECT w.tx_id, w.other FROM win w JOIN arr a ON w.acct = a.acct WHERE w.pos > a.pos""")
    con.execute("CREATE OR REPLACE TEMP TABLE att_tx (tx_id BIGINT)")
    con.execute("CREATE OR REPLACE TEMP TABLE att_acct (acct VARCHAR)")
    con.executemany("INSERT INTO att_tx VALUES (?)", [[x] for x in attempt_tx_ids] or [[-1]])
    con.executemany("INSERT INTO att_acct VALUES (?)", [[x] for x in attempt_accounts] or [[""]])
    edges, = con.execute("SELECT count(*) FROM shown").fetchone()
    con.execute("CREATE OR REPLACE TEMP TABLE reached AS SELECT acct FROM arr UNION SELECT other FROM shown")
    accounts, = con.execute("SELECT count(*) FROM reached").fetchone()
    tx_hits = {r[0] for r in con.execute("SELECT tx_id FROM shown JOIN att_tx USING (tx_id)").fetchall()}
    if source_tx_id in attempt_tx_ids:
        tx_hits.add(source_tx_id)
    acct_hits = {r[0] for r in con.execute("SELECT acct FROM reached JOIN att_acct USING (acct)").fetchall()}
    return {"accounts": accounts, "edges": edges + 1, "tx_hits": tx_hits, "account_hits": acct_hits}
