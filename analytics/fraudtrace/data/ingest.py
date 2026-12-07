"""Build data/processed/fraudtrace.duckdb from the three raw IBM files (03_DATA, rules R1–R9).

Run with `make data` (which then runs verify.py). Everything is done in DuckDB SQL straight
from the CSV files; the 5M rows never go through pandas (CLAUDE.md rule 3).

Steps
  1. raw_tx      : every CSV row as text, tx_id = 1-based row number (R2)
  2. typed       : parsed timestamps and amounts
  3. fx_rates    : dataset-derived USD rates (R6, fx.py)
  4. transactions: one row per CSV row with keys (R1), amount_usd (R6), is_self (R7)
  5. out_edges / in_edges: non-self transactions sorted by (acct, ts_min, tx_id) for fast lookups
  6. accounts    : every account that appears in a transaction, with bank and entity names
  7. attempts / attempt_transactions: the pattern file joined to transactions (R3)
  8. build_manifest + data_version (D23)
The database is written to a temporary file first and renamed only when the build succeeds.
"""
import argparse
import csv
import datetime as dt
import hashlib
import shutil
import sys
import time
from pathlib import Path

import duckdb

from fraudtrace import config
from fraudtrace.data.fx import build_fx_table
from fraudtrace.data.patterns import parse_patterns

# Raw transaction columns, by POSITION: the header has two columns both called "Account".
TX_HEADER = ["Timestamp", "From Bank", "Account", "To Bank", "Account", "Amount Received",
             "Receiving Currency", "Amount Paid", "Payment Currency", "Payment Format", "Is Laundering"]
TX_COLS = ["ts_raw", "from_bank", "from_account", "to_bank", "to_account", "amount_received_raw",
           "receiving_currency", "amount_paid_raw", "payment_currency", "payment_format", "is_laundering_raw"]
# Columns that identify a transaction in the pattern file (R3): everything except the label.
MATCH_COLS = TX_COLS[:10]

# Accounts file: map by header NAME (03_DATA §3: inspect the header, do not assume it).
ACCOUNT_COLUMNS = {"Bank Name": "bank_name", "Bank ID": "bank_id", "Account Number": "account",
                   "Entity ID": "entity_id", "Entity Name": "entity_name"}


# Table definitions shared with the benchmark tests, which build a tiny in-memory database with
# exactly the production schema (06_TESTING §1.1).
TRANSACTIONS_DDL = """
    CREATE TABLE transactions (
        tx_id BIGINT PRIMARY KEY, ts TIMESTAMP NOT NULL, ts_min INTEGER NOT NULL,
        from_bank VARCHAR NOT NULL, from_account VARCHAR NOT NULL, from_key VARCHAR NOT NULL,
        to_bank VARCHAR NOT NULL, to_account VARCHAR NOT NULL, to_key VARCHAR NOT NULL,
        amount_paid DOUBLE NOT NULL, payment_currency VARCHAR NOT NULL,
        amount_received DOUBLE NOT NULL, receiving_currency VARCHAR NOT NULL,
        payment_format VARCHAR NOT NULL, amount_usd DOUBLE NOT NULL, is_self BOOLEAN NOT NULL,
        is_laundering TINYINT NOT NULL)   -- GROUND TRUTH: never returned by investigator APIs"""
ACCOUNTS_DDL = """
    CREATE TABLE accounts (account_key VARCHAR PRIMARY KEY, bank VARCHAR NOT NULL, account VARCHAR NOT NULL,
                           bank_name VARCHAR, entity_id VARCHAR, entity_name VARCHAR)"""


def build_edge_tables(con) -> None:
    """out_edges / in_edges: non-self transactions sorted by (acct, ts_min, tx_id), indexed on acct.

    "All transactions of account X after time t" is then a fast lookup. Self-transfers are left
    out because the tracer ignores them (R7).
    """
    for name, acct, other in (("out_edges", "from_key", "to_key"), ("in_edges", "to_key", "from_key")):
        con.execute(f"""
            CREATE TABLE {name} AS
            SELECT tx_id, {acct} AS acct, {other} AS other, ts_min, amount_usd
            FROM transactions WHERE NOT is_self
            ORDER BY acct, ts_min, tx_id""")
        con.execute(f"CREATE INDEX {name}_acct_idx ON {name}(acct)")


def log(msg: str) -> None:
    print(f"[{dt.datetime.now():%H:%M:%S}] {msg}", flush=True)


def raw_paths(raw_dir: Path) -> dict:
    """Paths of the 3 raw files. Exits with download instructions if any is missing."""
    paths = {k: raw_dir / name for k, name in config.RAW_FILES.items()}
    missing = [p.name for p in paths.values() if not p.is_file()]
    if missing:
        print(f"Missing raw data in {raw_dir}: {', '.join(missing)}\n"
              f"Download only these files from {config.DATASET_URL}\n"
              f"  {', '.join(config.RAW_FILES.values())}\n"
              f"and put them in {raw_dir}/ (see README.md, 'Get the data').", file=sys.stderr)
        sys.exit(1)
    return paths


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def read_header(path: Path) -> list:
    with open(path, newline="", encoding="utf-8") as f:
        return next(csv.reader(f))


def sql_str(s) -> str:
    """Quote a value as a SQL string literal (used only for file paths and constants)."""
    return "'" + str(s).replace("'", "''") + "'"


def sql_ident(name: str) -> str:
    """Quote a column name that contains spaces, e.g. "Bank Name"."""
    return '"' + name.replace('"', '""') + '"'


def data_version_of(manifest: dict) -> str:
    """SHA-256 over all manifest entries except the build time (D23)."""
    text = "".join(f"{k}={manifest[k]}\n" for k in sorted(manifest) if k not in ("build_time", "data_version"))
    return hashlib.sha256(text.encode()).hexdigest()


def build(raw_dir: Path, db_path: Path, memory_limit=config.DUCKDB_BUILD_MEMORY_LIMIT,
          threads=config.DUCKDB_BUILD_THREADS) -> dict:
    """Build the DuckDB database and return its manifest."""
    t_start = time.time()
    paths = raw_paths(raw_dir)

    header = read_header(paths["transactions"])
    if header != TX_HEADER:
        raise ValueError(f"Unexpected transactions header: {header}")
    acc_header = read_header(paths["accounts"])
    if sorted(acc_header) != sorted(ACCOUNT_COLUMNS):
        raise ValueError(f"Unexpected accounts header: {acc_header} (expected the columns {list(ACCOUNT_COLUMNS)})")

    db_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_db = db_path.with_name(db_path.name + ".building")
    tmp_dir = db_path.with_name("duckdb_tmp")
    for p in (tmp_db, tmp_db.with_name(tmp_db.name + ".wal")):
        p.unlink(missing_ok=True)

    con = duckdb.connect(str(tmp_db))
    con.execute(f"SET memory_limit={sql_str(memory_limit)}")
    con.execute(f"SET threads={int(threads)}")
    con.execute(f"SET temp_directory={sql_str(tmp_dir)}")
    con.execute("SET preserve_insertion_order=true")  # keeps CSV row order, so tx_id = row number (R2)

    # 1. Raw text, every ID as text (bank IDs have leading zeros). tx_id = CSV row number (R2).
    log("1/8 reading transactions CSV")
    columns = "{" + ", ".join(f"{sql_str(c)}: 'VARCHAR'" for c in TX_COLS) + "}"
    con.execute(f"""
        CREATE TEMP TABLE raw_tx AS
        SELECT row_number() OVER () AS tx_id, *
        FROM read_csv({sql_str(paths['transactions'])}, header=true, auto_detect=false,
                      delim=',', quote='"', escape='"', columns={columns})""")

    # 2. Parse timestamps and amounts. CAST (not TRY_CAST): a malformed value stops the build.
    log("2/8 parsing timestamps and amounts")
    con.execute(f"""
        CREATE TEMP TABLE typed AS
        SELECT tx_id,
               strptime(ts_raw, {sql_str(config.RAW_TIMESTAMP_FORMAT)}) AS ts,
               from_bank, from_account, to_bank, to_account,
               CAST(amount_paid_raw AS DOUBLE)     AS amount_paid, payment_currency,
               CAST(amount_received_raw AS DOUBLE) AS amount_received, receiving_currency,
               payment_format, CAST(is_laundering_raw AS TINYINT) AS is_laundering
        FROM raw_tx""")

    # 3. USD rates from the data itself.
    log("3/8 deriving USD exchange rates")
    build_fx_table(con, "typed")

    # 4. Final transactions table, physically sorted by tx_id.
    log("4/8 writing transactions")
    con.execute(TRANSACTIONS_DDL)
    con.execute(f"""
        INSERT INTO transactions
        SELECT t.tx_id, t.ts,
               CAST(date_diff('minute', TIMESTAMP {sql_str(config.DATASET_START)}, t.ts) AS INTEGER),
               t.from_bank, t.from_account, t.from_bank || '-' || t.from_account,      -- R1
               t.to_bank, t.to_account, t.to_bank || '-' || t.to_account,
               t.amount_paid, t.payment_currency, t.amount_received, t.receiving_currency,
               t.payment_format,
               t.amount_paid * fx.usd_rate,                                            -- R6
               (t.from_bank || '-' || t.from_account) = (t.to_bank || '-' || t.to_account),  -- R7
               t.is_laundering
        FROM typed t JOIN fx_rates fx ON fx.currency = t.payment_currency
        ORDER BY t.tx_id""")

    # 5. Edge tables sorted by (acct, ts_min, tx_id): "transactions of account X between t1 and t2"
    #    becomes a fast range lookup. Self-transfers are left out (R7: the tracer ignores them).
    log("5/8 writing out_edges / in_edges")
    build_edge_tables(con)

    # 6. Accounts that appear in transactions. The accounts file writes bank IDs without
    #    leading zeros ('10' for '010'), so banks are compared with the zeros stripped.
    log("6/8 writing accounts")
    sel = ", ".join(f"{sql_ident(src)} AS {dst}" for src, dst in ACCOUNT_COLUMNS.items())
    con.execute(f"""
        CREATE TEMP TABLE raw_accounts AS
        SELECT {sel} FROM read_csv({sql_str(paths['accounts'])}, header=true, all_varchar=true)""")
    con.execute(ACCOUNTS_DDL)
    con.execute("""
        INSERT INTO accounts
        SELECT k.bank || '-' || k.account, k.bank, k.account, a.bank_name, a.entity_id, a.entity_name
        FROM (SELECT from_bank AS bank, from_account AS account FROM transactions
              UNION SELECT to_bank, to_account FROM transactions) k
        LEFT JOIN raw_accounts a ON ltrim(a.bank_id, '0') = ltrim(k.bank, '0') AND a.account = k.account
        ORDER BY 1""")

    # 7. Laundering attempts (R3). Rows are matched on all ten text fields; the attempt's start
    #    is its earliest transaction by (ts_min, tx_id), never simply its first row in the file.
    log("7/8 parsing and joining the pattern file")
    attempts = parse_patterns(paths["patterns"])
    con.execute("CREATE TEMP TABLE pattern_rows (attempt_id INTEGER, file_pos INTEGER, "
                + ", ".join(f"{c} VARCHAR" for c in TX_COLS) + ")")
    con.executemany(f"INSERT INTO pattern_rows VALUES ({', '.join(['?'] * (2 + len(TX_COLS)))})",
                    [(a.attempt_id, i, *row) for a in attempts for i, row in enumerate(a.rows, start=1)])
    on = " AND ".join(f"p.{c} = r.{c}" for c in MATCH_COLS)
    con.execute(f"""
        CREATE TEMP TABLE pattern_matches AS
        SELECT p.attempt_id, p.file_pos, r.tx_id
        FROM pattern_rows p LEFT JOIN raw_tx r ON {on}""")
    con.execute("""
        CREATE TEMP TABLE pattern_match_counts AS
        SELECT attempt_id, file_pos, count(tx_id) AS n_matches FROM pattern_matches GROUP BY ALL""")
    con.execute("""
        CREATE TABLE attempt_transactions AS          -- GROUND TRUTH
        SELECT m.attempt_id, m.tx_id,
               CAST(row_number() OVER (PARTITION BY m.attempt_id ORDER BY t.ts_min, t.tx_id) AS INTEGER) AS seq
        FROM pattern_matches m
        JOIN pattern_match_counts c USING (attempt_id, file_pos)
        JOIN transactions t ON t.tx_id = m.tx_id
        WHERE c.n_matches = 1
        ORDER BY m.attempt_id, seq""")
    con.execute("CREATE TEMP TABLE attempt_meta (attempt_id INTEGER, typology VARCHAR, header VARCHAR, n_tx INTEGER)")
    con.executemany("INSERT INTO attempt_meta VALUES (?, ?, ?, ?)",
                    [(a.attempt_id, a.typology, a.header, len(a.rows)) for a in attempts])
    con.execute("""
        CREATE TABLE attempts (attempt_id INTEGER PRIMARY KEY, typology VARCHAR NOT NULL, header VARCHAR NOT NULL,
                               n_tx INTEGER NOT NULL, start_tx_id BIGINT, start_ts TIMESTAMP, end_ts TIMESTAMP)""")
    con.execute("""
        INSERT INTO attempts
        SELECT m.attempt_id, m.typology, m.header, m.n_tx,
               max(CASE WHEN atx.seq = 1 THEN atx.tx_id END), min(t.ts), max(t.ts)
        FROM attempt_meta m
        LEFT JOIN attempt_transactions atx USING (attempt_id)
        LEFT JOIN transactions t ON t.tx_id = atx.tx_id
        GROUP BY ALL ORDER BY m.attempt_id""")
    counts = dict(con.execute("""SELECT CASE WHEN n_matches = 0 THEN 'unmatched' WHEN n_matches = 1 THEN 'matched_once'
                                            ELSE 'matched_several' END, count(*)
                                 FROM pattern_match_counts GROUP BY 1""").fetchall())

    # 8. Manifest and data_version.
    log("8/8 writing build_manifest")
    q1 = lambda sql: con.execute(sql).fetchone()[0]
    manifest = {
        "pipeline_version": config.PIPELINE_VERSION,
        "duckdb_version": duckdb.__version__,
        "dataset_start": config.DATASET_START,
        "rows.transactions": q1("SELECT count(*) FROM transactions"),
        "rows.out_edges": q1("SELECT count(*) FROM out_edges"),
        "rows.in_edges": q1("SELECT count(*) FROM in_edges"),
        "rows.accounts": q1("SELECT count(*) FROM accounts"),
        "rows.accounts_without_entity": q1("SELECT count(*) FROM accounts WHERE entity_id IS NULL"),
        "rows.accounts_file": q1("SELECT count(*) FROM raw_accounts"),
        "rows.fx_rates": q1("SELECT count(*) FROM fx_rates"),
        "rows.attempts": q1("SELECT count(*) FROM attempts"),
        "rows.attempt_transactions": q1("SELECT count(*) FROM attempt_transactions"),
        "pattern_rows.total": sum(len(a.rows) for a in attempts),
        "pattern_rows.matched_once": counts.get("matched_once", 0),
        "pattern_rows.unmatched": counts.get("unmatched", 0),
        "pattern_rows.matched_several": counts.get("matched_several", 0),
    }
    for key, p in paths.items():
        manifest[f"raw.{key}.file"] = p.name
        manifest[f"raw.{key}.bytes"] = p.stat().st_size
        manifest[f"raw.{key}.sha256"] = sha256_file(p)
    manifest["build_time"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    manifest["data_version"] = data_version_of(manifest)
    con.execute("CREATE TABLE build_manifest (key VARCHAR PRIMARY KEY, value VARCHAR NOT NULL)")
    con.executemany("INSERT INTO build_manifest VALUES (?, ?)", [(k, str(v)) for k, v in sorted(manifest.items())])

    con.execute("CHECKPOINT")
    con.close()
    tmp_db.replace(db_path)               # only now does the new database replace the old one
    shutil.rmtree(tmp_dir, ignore_errors=True)

    if manifest["pattern_rows.matched_once"] != manifest["pattern_rows.total"]:
        log("WARNING: not every pattern row matched exactly one transaction (rule R3); see verify.py")
    log(f"done in {time.time() - t_start:.0f} s: {db_path} ({db_path.stat().st_size / 1e6:.0f} MB), "
        f"data_version {manifest['data_version'][:12]}")
    return manifest


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--raw-dir", type=Path, default=config.RAW_DIR)
    ap.add_argument("--db", type=Path, default=config.DUCKDB_PATH)
    args = ap.parse_args(argv)
    build(args.raw_dir, args.db)


if __name__ == "__main__":
    main()
