"""Risk-model features (04_ALGORITHMS §4), computed in DuckDB with window functions.

The no-future rule (CLAUDE.md rule 4, D30): every feature of a transaction at minute t uses only
NON-SELF transactions in EARLIER minutes (ts_min < t). Same-minute transactions are left out,
because their order within a minute is unknown. In SQL this is the window frame
    RANGE BETWEEN ... PRECEDING AND 1 PRECEDING   (ordered by ts_min)
which stops one minute before t. The temporal-leakage test (TC5) checks it on real data.

How it works: each account gets one time-ordered stream of its events, "out" (it paid someone)
and "in" (someone paid it). Windows over that stream give the sender's history for each
outgoing payment, and the receiver's history for each incoming payment. A transaction's
features = its sender-side row + its receiver-side row (joined on tx_id).

Self-transfers get no features and no score (D42): they move no money between accounts.
"""
import time

from fraudtrace import config

# Model inputs, in a fixed order (the model file stores them too).
NUMERIC_FEATURES = [
    "log_amount_usd", "amount_vs_sender_mean", "is_new_payee",
    "sender_out_count_24h", "sender_in_count_24h",
    "sender_distinct_receivers_24h", "receiver_distinct_senders_24h",
    "sender_passthrough_ratio_24h", "minutes_since_sender_last_inflow",
    "sender_account_age_min", "hour_of_day", "cross_bank", "cross_currency",
]
PAYMENT_FORMATS = ["ACH", "Bitcoin", "Cash", "Cheque", "Credit Card", "Reinvestment", "Wire"]
FORMAT_FEATURES = [f"format_{f.lower().replace(' ', '_')}" for f in PAYMENT_FORMATS]
FEATURES_B = NUMERIC_FEATURES                           # deployed model: no payment format
FEATURES_A = NUMERIC_FEATURES + FORMAT_FEATURES         # comparison only (ACH artefact)
# Comparison only (D43): B without sender_account_age_min, which measures time since the dataset
# start (1 Sep), not real account age. Without it PR-AUC drops from 0.35 to 0.13, so B stays deployed.
FEATURES_B2 = [f for f in NUMERIC_FEATURES if f != "sender_account_age_min"]

EARLIER = "RANGE BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING"   # every earlier minute
DAY_BEFORE = "RANGE BETWEEN 1440 PRECEDING AND 1 PRECEDING"     # [t - 24 h, t - 1 min]


def feature_sql(transactions: str = "transactions") -> str:
    """SELECT giving one feature row per non-self transaction of the table `transactions`.
    Takes the table name so the leakage test can run the SAME SQL on a truncated copy."""
    format_cols = ",\n".join(f"        (t.payment_format = '{f}')::TINYINT AS {col}"
                             for f, col in zip(PAYMENT_FORMATS, FORMAT_FEATURES))
    return f"""
    WITH tx AS (
        SELECT * FROM {transactions} WHERE NOT is_self
    ),
    events AS (                                  -- each account's own stream of payments
        SELECT from_key AS acct, ts_min, tx_id, 'out' AS dir, to_key AS other, amount_usd FROM tx
        UNION ALL
        SELECT to_key AS acct, ts_min, tx_id, 'in' AS dir, from_key AS other, amount_usd FROM tx
    ),
    history AS (                                 -- what the account had done BEFORE this minute
        SELECT acct, tx_id, dir, ts_min,
            count(*) FILTER (WHERE dir = 'out')               OVER earlier   AS out_count_before,
            sum(amount_usd) FILTER (WHERE dir = 'out')        OVER earlier   AS out_usd_before,
            count(*)                                          OVER earlier   AS events_before,
            min(ts_min)                                       OVER earlier   AS first_seen,
            max(ts_min) FILTER (WHERE dir = 'in')             OVER earlier   AS last_inflow,
            count(*) FILTER (WHERE dir = 'out')               OVER day_before AS out_count_24h,
            count(*) FILTER (WHERE dir = 'in')                OVER day_before AS in_count_24h,
            sum(amount_usd) FILTER (WHERE dir = 'out')        OVER day_before AS out_usd_24h,
            sum(amount_usd) FILTER (WHERE dir = 'in')         OVER day_before AS in_usd_24h,
            count(DISTINCT other) FILTER (WHERE dir = 'out')  OVER day_before AS distinct_receivers_24h,
            count(DISTINCT other) FILTER (WHERE dir = 'in')   OVER day_before AS distinct_senders_24h
        FROM events
        WINDOW earlier    AS (PARTITION BY acct ORDER BY ts_min {EARLIER}),
               day_before AS (PARTITION BY acct ORDER BY ts_min {DAY_BEFORE})
    ),
    pair AS (                                    -- has this sender paid this receiver before?
        SELECT tx_id, count(*) OVER (PARTITION BY from_key, to_key ORDER BY ts_min {EARLIER}) AS paid_before
        FROM tx
    )
    SELECT
        t.tx_id,
        ln(1 + t.amount_usd)                                              AS log_amount_usd,
        CASE WHEN s.out_count_before >= 3
             THEN t.amount_usd / (s.out_usd_before / s.out_count_before) END AS amount_vs_sender_mean,
        (p.paid_before = 0)::TINYINT                                      AS is_new_payee,
        s.out_count_24h                                                   AS sender_out_count_24h,
        s.in_count_24h                                                    AS sender_in_count_24h,
        s.distinct_receivers_24h                                          AS sender_distinct_receivers_24h,
        r.distinct_senders_24h                                            AS receiver_distinct_senders_24h,
        CASE WHEN s.in_usd_24h > 0
             THEN coalesce(s.out_usd_24h, 0) / s.in_usd_24h END          AS sender_passthrough_ratio_24h,
        t.ts_min - s.last_inflow                                          AS minutes_since_sender_last_inflow,
        t.ts_min - coalesce(s.first_seen, t.ts_min)                       AS sender_account_age_min,
        (t.ts_min % 1440) // 60                                           AS hour_of_day,
        (t.from_bank <> t.to_bank)::TINYINT                               AS cross_bank,
        (t.payment_currency <> t.receiving_currency)::TINYINT             AS cross_currency,
{format_cols},
        s.events_before                                                   AS sender_prior_tx_count  -- not a model input (TC6)
    FROM tx t
    JOIN history s ON s.tx_id = t.tx_id AND s.dir = 'out'
    JOIN history r ON r.tx_id = t.tx_id AND r.dir = 'in'
    JOIN pair p    ON p.tx_id = t.tx_id
    """


def build_tx_features(con) -> float:
    """(Re)create tx_features in the database of `con` (read-write). Returns seconds taken."""
    started = time.perf_counter()
    con.execute("DROP TABLE IF EXISTS tx_features")
    con.execute(f"CREATE TABLE tx_features AS {feature_sql()} ORDER BY tx_id")
    con.execute("ALTER TABLE tx_features ADD PRIMARY KEY (tx_id)")
    return time.perf_counter() - started


def open_for_build():
    """Read-write connection with the offline build caps (D19). The API must not be running."""
    import duckdb
    con = duckdb.connect(str(config.DUCKDB_PATH))
    con.execute(f"SET memory_limit='{config.DUCKDB_BUILD_MEMORY_LIMIT}'")
    con.execute(f"SET threads={config.DUCKDB_BUILD_THREADS}")
    return con
