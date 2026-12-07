"""Re-check the known facts about HI-Small (03_DATA §2) and the data rules R1–R9 on the built database.

Prints the expected value next to the actual value for every fact. Exit code 1 if any fact
differs or any integrity check fails: then do NOT silently continue. Record the real value in
docs/DECISION_LOG.md and continue only if the design is unaffected (03_DATA §2).

Facts marked "~" in 03_DATA are approximate (they come from third-party analyses). The
tolerance used for each one is printed next to it.
"""
import argparse
import csv
import sys
from dataclasses import dataclass
from itertools import zip_longest
from pathlib import Path

import duckdb

from fraudtrace import config
from fraudtrace.data.ingest import TX_COLS, data_version_of, sql_str


@dataclass
class Result:
    name: str
    expected: str
    actual: str
    ok: bool
    note: str = ""


def _fmt_int(n) -> str:
    return f"{int(n):,}"


def _pct(x) -> str:
    return f"{100 * x:.2f}%"


def check_facts(con, raw_tx_csv: Path) -> list:
    """The facts table of 03_DATA §2, in the same order."""
    q1 = lambda sql: con.execute(sql).fetchone()
    out = []

    n_tx = q1("SELECT count(*) FROM transactions")[0]
    out.append(Result("Transactions", "5,078,345", _fmt_int(n_tx), n_tx == 5_078_345))

    n_l = q1("SELECT sum(is_laundering) FROM transactions")[0]
    out.append(Result("Labelled laundering", "5,177 (~0.10%)", f"{_fmt_int(n_l)} ({_pct(n_l / n_tx)})",
                      n_l == 5_177, "count must match exactly"))

    d0, d1 = q1("SELECT min(ts)::DATE, max(ts)::DATE FROM transactions")
    out.append(Result("Date range", "2022-09-01 to 2022-09-18", f"{d0} to {d1}",
                      (str(d0), str(d1)) == ("2022-09-01", "2022-09-18"),
                      f"first/last timestamp: {q1('SELECT min(ts) FROM transactions')[0]} / {q1('SELECT max(ts) FROM transactions')[0]}"))

    # "Normal traffic stops after 2022-09-10. 11–18 Sep has only ~1,100 rows, ~60% laundering"
    med_normal, = q1("""SELECT median(n) FROM (SELECT ts::DATE d, count(*) n FROM transactions
                        WHERE is_laundering = 0 AND ts < TIMESTAMP '2022-09-11' GROUP BY d)""")
    max_after, = q1("""SELECT coalesce(max(n), 0) FROM (SELECT ts::DATE d, count(*) n FROM transactions
                       WHERE is_laundering = 0 AND ts >= TIMESTAMP '2022-09-11' GROUP BY d)""")
    out.append(Result("Normal traffic stops after 2022-09-10",
                      "busiest day after 10 Sep < 1% of a normal day",
                      f"busiest day after 10 Sep: {_fmt_int(max_after)} normal rows vs median {_fmt_int(med_normal)}/day on 1–10 Sep",
                      max_after < 0.01 * med_normal, "tolerance: < 1% of the median daily normal rows on 1–10 Sep"))
    n_late, l_late = q1("SELECT count(*), sum(is_laundering) FROM transactions WHERE ts >= TIMESTAMP '2022-09-11'")
    out.append(Result("Rows on 11–18 Sep", "~1,100", _fmt_int(n_late), abs(n_late - 1100) <= 110, "tolerance ±10%"))
    out.append(Result("Laundering share on 11–18 Sep", "~60%", _pct(l_late / n_late),
                      abs(l_late / n_late - 0.60) <= 0.05, "tolerance ±5 percentage points"))

    n_cur, = q1("SELECT count(*) FROM (SELECT payment_currency FROM transactions UNION SELECT receiving_currency FROM transactions)")
    n_fmt, = q1("SELECT count(DISTINCT payment_format) FROM transactions")
    out.append(Result("Currencies / payment formats", "15 / 7", f"{n_cur} / {n_fmt}", (n_cur, n_fmt) == (15, 7)))

    m = dict(con.execute("SELECT key, value FROM build_manifest").fetchall())
    n_att, n_rows, n_once = int(m["rows.attempts"]), int(m["pattern_rows.total"]), int(m["pattern_rows.matched_once"])
    out.append(Result("Pattern file", "370 attempts, 3,209 rows, each matching exactly 1 transaction",
                      f"{n_att} attempts, {_fmt_int(n_rows)} rows, {_fmt_int(n_once)} matching exactly 1 "
                      f"({m['pattern_rows.unmatched']} unmatched, {m['pattern_rows.matched_several']} matching several)",
                      (n_att, n_rows, n_once) == (370, 3209, 3209)))

    n_not, = q1("""SELECT count(*) FROM transactions WHERE is_laundering = 1
                   AND tx_id NOT IN (SELECT tx_id FROM attempt_transactions)""")
    out.append(Result("Laundering not in any named attempt", "~38%", f"{_pct(n_not / n_l)} ({_fmt_int(n_not)} of {_fmt_int(n_l)})",
                      abs(n_not / n_l - 0.38) <= 0.02, "tolerance ±2 percentage points"))

    # Exact duplicates are counted on the raw text of all 11 columns (not on parsed values).
    cols = "{" + ", ".join(f"{sql_str(c)}: 'VARCHAR'" for c in TX_COLS) + "}"
    all_cols = ", ".join(TX_COLS)
    n_raw, n_distinct, n_groups = q1(f"""
        SELECT sum(n), count(*), count(*) FILTER (WHERE n > 1)       -- one row per distinct raw row
        FROM (SELECT {all_cols}, count(*) AS n
              FROM read_csv({sql_str(raw_tx_csv)}, header=true, auto_detect=false,
                            delim=',', quote='"', escape='"', columns={cols})
              GROUP BY {all_cols})""")
    out.append(Result("Exact duplicate rows", "9", _fmt_int(n_raw - n_distinct), n_raw - n_distinct == 9,
                      f"= extra copies (rows − distinct rows); they form {n_groups} groups of identical rows"))

    med, p90 = q1("""SELECT quantile_cont(d, 0.5), quantile_cont(d, 0.9) FROM
                     (SELECT date_diff('minute', start_ts, end_ts) / 1440.0 AS d FROM attempts)""")
    out.append(Result("Attempt duration", "median ~3.1 days, 90% within ~4.6 days",
                      f"median {med:.2f} days, 90th percentile {p90:.2f} days",
                      abs(med - 3.1) <= 0.2 and abs(p90 - 4.6) <= 0.2,
                      "duration = last − first transaction of the attempt; tolerance ±0.2 days"))

    ach, = q1("SELECT avg(CASE WHEN payment_format = 'ACH' THEN 1.0 ELSE 0 END) FROM transactions WHERE is_laundering = 1")
    out.append(Result("ACH share of laundering", "~87%", _pct(ach), abs(ach - 0.87) <= 0.02, "tolerance ±2 percentage points"))
    return out


def _fetch_rows(cur, batch=200_000):
    """Yield query rows one by one while fetching them from DuckDB in batches."""
    while rows := cur.fetchmany(batch):
        yield from rows


def check_rules(con, raw_tx_csv: Path) -> list:
    """Integrity checks for data rules R1–R9 and the pipeline itself."""
    q1 = lambda sql: con.execute(sql).fetchone()
    out = []
    m = dict(con.execute("SELECT key, value FROM build_manifest").fetchall())

    # R2: tx_id is the 1-based CSV row number. Checked independently of DuckDB's CSV reader:
    # stream the file with Python's csv module and compare every row with the table.
    cur = con.execute("""SELECT tx_id, strftime(ts, '%Y/%m/%d %H:%M'), from_bank, from_account, to_bank, to_account,
                                amount_received, receiving_currency, amount_paid, payment_currency,
                                payment_format, is_laundering FROM transactions ORDER BY tx_id""")
    n_checked, first_bad = 0, None
    with open(raw_tx_csv, newline="", encoding="utf-8") as f:
        reader = csv.reader(f)
        next(reader)                                   # skip the header
        pairs = zip_longest(enumerate(reader, start=1), _fetch_rows(cur))
        for numbered_raw, row in pairs:
            expected_id, raw = numbered_raw if numbered_raw else (None, None)
            same = (raw is not None and row is not None and row[0] == expected_id
                    and row[1] == raw[0] and list(row[2:6]) == raw[1:5]
                    and row[6] == float(raw[5]) and row[7] == raw[6] and row[8] == float(raw[7])
                    and row[9] == raw[8] and row[10] == raw[9] and row[11] == int(raw[10]))
            if not same and first_bad is None:
                first_bad = expected_id if expected_id is not None else row[0]
            n_checked += 1
    out.append(Result("R2 tx_id = CSV row number (every row, parsed independently)", "all rows match",
                      f"{_fmt_int(n_checked)} rows checked, first mismatch: {first_bad}", first_bad is None and n_checked == int(m["rows.transactions"])))

    bad_keys, = q1("""SELECT count(*) FROM transactions WHERE from_key IS NULL OR to_key IS NULL
                      OR from_key <> from_bank || '-' || from_account OR to_key <> to_bank || '-' || to_account""")
    out.append(Result("R1 account key = '{bank}-{account}', no NULL keys", "0 bad keys", _fmt_int(bad_keys), bad_keys == 0))
    zeros, = q1("SELECT count(*) FROM transactions WHERE from_bank LIKE '0%' OR to_bank LIKE '0%'")
    out.append(Result("IDs kept as text (bank IDs with leading zeros survive)", "> 0 rows", _fmt_int(zeros), zeros > 0))
    no_entity = int(m["rows.accounts_without_entity"])
    out.append(Result("Every account in the transactions has a bank/entity row (banks compared without leading zeros)",
                      "0 missing", f"{no_entity} missing; {_fmt_int(m['rows.accounts'])} accounts in transactions, "
                      f"{_fmt_int(m['rows.accounts_file'])} in the accounts file", no_entity == 0))

    n_att_tx, n_lab1, = q1("""SELECT count(*), sum(t.is_laundering) FROM attempt_transactions a JOIN transactions t USING (tx_id)""")
    out.append(Result("R3 every attempt transaction is labelled laundering", f"{_fmt_int(n_att_tx)} of {_fmt_int(n_att_tx)}",
                      f"{_fmt_int(n_lab1)} of {_fmt_int(n_att_tx)}", n_att_tx == n_lab1))
    dup_member, = q1("SELECT count(*) - count(DISTINCT tx_id) FROM attempt_transactions")
    out.append(Result("R3 no transaction belongs to two attempts", "0", _fmt_int(dup_member), dup_member == 0))
    bad_start, = q1("""SELECT count(*) FROM attempts a JOIN transactions s ON s.tx_id = a.start_tx_id
                       WHERE EXISTS (SELECT 1 FROM attempt_transactions x JOIN transactions t USING (tx_id)
                                     WHERE x.attempt_id = a.attempt_id AND (t.ts_min, t.tx_id) < (s.ts_min, s.tx_id))""")
    no_start, = q1("SELECT count(*) FROM attempts WHERE start_tx_id IS NULL")
    out.append(Result("R3 attempt start = earliest transaction by (ts_min, tx_id)", "0 wrong", f"{bad_start} wrong, {no_start} missing",
                      bad_start == 0 and no_start == 0))

    n_fx, = q1("SELECT count(*) FROM fx_rates")
    usd, = q1("SELECT usd_rate FROM fx_rates WHERE currency = 'US Dollar'")
    out.append(Result("R6 USD rate for every currency", "15 rates, US Dollar = 1", f"{n_fx} rates, US Dollar = {usd}", n_fx == 15 and usd == 1.0))
    bad_usd, = q1("SELECT count(*) FROM transactions WHERE amount_usd IS NULL OR NOT (amount_usd > 0)")
    out.append(Result("R6 amount_usd > 0 on every row", "0 bad", _fmt_int(bad_usd), bad_usd == 0))
    usd_same, = q1("SELECT count(*) FROM transactions WHERE payment_currency = 'US Dollar' AND amount_usd <> amount_paid")
    out.append(Result("R6 amount_usd = amount_paid when paid in USD", "0 differ", _fmt_int(usd_same), usd_same == 0))

    n_self, n_non_self = q1("SELECT sum(is_self::INT), sum((NOT is_self)::INT) FROM transactions")
    n_out, n_in = int(m["rows.out_edges"]), int(m["rows.in_edges"])
    out.append(Result("R7 self-transfers kept, left out of edge tables",
                      f"out_edges = in_edges = non-self rows ({_fmt_int(n_non_self)})",
                      f"{_fmt_int(n_self)} self-transfers; out_edges {_fmt_int(n_out)}, in_edges {_fmt_int(n_in)}",
                      n_out == n_in == n_non_self))
    for t in ("out_edges", "in_edges"):
        unsorted, = q1(f"""SELECT count(*) FROM (SELECT acct, ts_min, tx_id,
                              lag(acct) OVER w AS pa, lag(ts_min) OVER w AS pt, lag(tx_id) OVER w AS pi
                           FROM {t} WINDOW w AS (ORDER BY rowid))
                           -- the first row has no previous row; DuckDB would treat its NULLs as "larger"
                           WHERE pa IS NOT NULL AND (acct, ts_min, tx_id) < (pa, pt, pi)""")
        out.append(Result(f"{t} physically sorted by (acct, ts_min, tx_id)", "0 out of order", _fmt_int(unsorted), unsorted == 0))

    recomputed = data_version_of(m)
    out.append(Result("data_version = hash of manifest without build time (D23)", m["data_version"][:16],
                      recomputed[:16], recomputed == m["data_version"]))
    return out


def print_results(title: str, results: list) -> None:
    print(f"\n{title}")
    print("-" * len(title))
    for r in results:
        print(f"[{'OK' if r.ok else 'DIFF':<4}] {r.name}")
        print(f"         expected: {r.expected}")
        print(f"         actual  : {r.actual}")
        if r.note:
            print(f"         note    : {r.note}")


def run(db_path: Path, raw_dir: Path) -> tuple:
    con = duckdb.connect(str(db_path), read_only=True)
    con.execute(f"SET memory_limit={sql_str(config.DUCKDB_BUILD_MEMORY_LIMIT)}")
    con.execute(f"SET threads={config.DUCKDB_BUILD_THREADS}")
    raw_tx = raw_dir / config.RAW_FILES["transactions"]
    facts, rules = check_facts(con, raw_tx), check_rules(con, raw_tx)
    fx = con.execute("SELECT currency, usd_rate, n_obs, method FROM fx_rates ORDER BY currency").fetchall()
    manifest = con.execute("SELECT key, value FROM build_manifest ORDER BY key").fetchall()
    con.close()
    return facts, rules, fx, manifest


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Verify the built DuckDB against 03_DATA §2 and rules R1–R9")
    ap.add_argument("--db", type=Path, default=config.DUCKDB_PATH)
    ap.add_argument("--raw-dir", type=Path, default=config.RAW_DIR)
    args = ap.parse_args(argv)
    if not args.db.is_file():
        print(f"{args.db} not found: run `make data` first.", file=sys.stderr)
        return 1

    facts, rules, fx, manifest = run(args.db, args.raw_dir)
    print(f"FraudTrace data verification: {args.db}")
    print_results("Known facts (03_DATA §2): expected vs actual", facts)
    print_results("Data rules R1–R9 and pipeline integrity", rules)

    print("\nUSD rates derived from the data (03_DATA §5)")
    print("--------------------------------------------")
    for cur, rate, n, method in fx:
        print(f"  {cur:<18} {rate:>14.6f}  n_obs {n:>6,}  {method}")
    print("\nBuild manifest")
    print("--------------")
    for k, v in manifest:
        print(f"  {k:<34} {v}")

    n_diff = sum(not r.ok for r in facts + rules)
    print(f"\nSummary: {len(facts) - sum(not r.ok for r in facts)}/{len(facts)} facts OK, "
          f"{len(rules) - sum(not r.ok for r in rules)}/{len(rules)} integrity checks OK.")
    if n_diff:
        print("Some values differ. Do not silently continue: record the real values in docs/DECISION_LOG.md "
              "and continue only if the design is unaffected (03_DATA §2).")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
