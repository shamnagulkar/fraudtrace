"""M1 pipeline tests on tiny hand-made raw files: the production build code runs end to end.

The fixture covers: rows not in time order, two columns named "Account", leading zeros in
bank IDs, an exact duplicate row, a self-transfer, a currency that needs a chained FX rate,
an accounts file with columns in a different order and bank IDs without leading zeros, and a
STACK block whose rows are not in time order.
"""
import duckdb
import pytest

from fraudtrace.data import ingest, verify
from fraudtrace.data.fx import compute_usd_rates
from fraudtrace.data.patterns import parse_patterns

HEADER = ("Timestamp,From Bank,Account,To Bank,Account,Amount Received,Receiving Currency,"
          "Amount Paid,Payment Currency,Payment Format,Is Laundering")
R1 = "2022/09/01 00:20,010,8000A,020,8000B,100.00,US Dollar,100.00,US Dollar,ACH,0"
R2 = "2022/09/01 00:05,020,8000B,020,8000B,50.00,US Dollar,50.00,US Dollar,Reinvestment,0"  # self, earlier than R1
R3 = "2022/09/01 01:00,020,8000B,030,8000C,85.00,Euro,100.00,US Dollar,ACH,1"            # USD -> Euro: 0.85
R4 = "2022/09/02 02:00,030,8000C,010,8000A,80.00,Yuan,10.00,Euro,ACH,1"                  # Euro -> Yuan: 8
R5 = R1                                                                                   # exact duplicate
R6 = "2022/09/02 03:00,010,8000A,030,8000C,40.00,Yuan,40.00,Yuan,Cheque,0"
TRANSACTIONS = [R1, R2, R3, R4, R5, R6]

PATTERNS = f"""BEGIN LAUNDERING ATTEMPT - STACK
{R4}
{R3}
END LAUNDERING ATTEMPT - STACK

BEGIN LAUNDERING ATTEMPT - FAN-OUT:  Max 2-degree Fan-Out
{R6}
END LAUNDERING ATTEMPT - FAN-OUT

BEGIN LAUNDERING ATTEMPT - CYCLE:  Max 3 hops
{R1}
END LAUNDERING ATTEMPT - CYCLE
"""
# Different column order than the real file, and bank IDs without leading zeros.
ACCOUNTS = """Account Number,Bank Name,Bank ID,Entity ID,Entity Name
8000A,Bank Ten,10,E1,Person #1
8000B,Bank Twenty,20,E2,Company #2
8000C,Bank Thirty,30,E3,Company #3
8000Z,Bank Forty,40,E9,Unused #9
"""

EURO = 1 / 0.85          # USD per euro
YUAN = EURO / 8          # chained: 1 yuan = 1/8 euro


@pytest.fixture(scope="module")
def small_db(tmp_path_factory):
    raw = tmp_path_factory.mktemp("raw")
    (raw / "HI-Small_Trans.csv").write_text(HEADER + "\n" + "\n".join(TRANSACTIONS) + "\n")
    (raw / "HI-Small_Patterns.txt").write_text(PATTERNS)
    (raw / "HI-Small_accounts.csv").write_text(ACCOUNTS)
    db = tmp_path_factory.mktemp("processed") / "fraudtrace.duckdb"
    manifest = ingest.build(raw, db, memory_limit="1GB", threads=1)
    con = duckdb.connect(str(db), read_only=True)
    yield con, manifest, raw, db
    con.close()


def rows(con, sql):
    return con.execute(sql).fetchall()


def test_tx_id_is_csv_row_number_even_when_rows_are_not_in_time_order(small_db):
    con, *_ = small_db
    got = rows(con, "SELECT tx_id, strftime(ts, '%H:%M') FROM transactions ORDER BY tx_id")
    assert got == [(1, "00:20"), (2, "00:05"), (3, "01:00"), (4, "02:00"), (5, "00:20"), (6, "03:00")]


def test_ts_min_counts_minutes_from_dataset_start(small_db):
    con, *_ = small_db
    assert rows(con, "SELECT ts_min FROM transactions WHERE tx_id IN (1, 4) ORDER BY tx_id") == [(20,), (1440 + 120,)]


def test_ids_stay_text_with_leading_zeros(small_db):
    con, *_ = small_db
    assert rows(con, "SELECT from_bank, from_key, to_key FROM transactions WHERE tx_id = 1") == [("010", "010-8000A", "020-8000B")]


def test_exact_duplicates_are_kept_as_separate_transactions(small_db):
    con, *_ = small_db
    assert rows(con, "SELECT count(*) FROM transactions WHERE from_key = '010-8000A' AND to_key = '020-8000B'") == [(2,)]


def test_self_transfers_are_kept_but_not_in_edge_tables(small_db):
    con, *_ = small_db
    assert rows(con, "SELECT tx_id FROM transactions WHERE is_self") == [(2,)]
    for table in ("out_edges", "in_edges"):
        assert rows(con, f"SELECT count(*), count(*) FILTER (WHERE tx_id = 2) FROM {table}") == [(5, 0)]


def test_edge_tables_are_sorted_by_account_time_and_id(small_db):
    con, *_ = small_db
    got = rows(con, "SELECT acct, ts_min, tx_id FROM out_edges ORDER BY rowid")
    assert got == sorted(got)


def test_fx_direct_inverse_and_chained(small_db):
    con, *_ = small_db
    fx = {c: (r, m) for c, r, m in rows(con, "SELECT currency, usd_rate, method FROM fx_rates")}
    assert fx["US Dollar"][0] == 1.0
    assert fx["Euro"][0] == pytest.approx(EURO) and fx["Euro"][1].startswith("1 / median")
    assert fx["Yuan"][0] == pytest.approx(YUAN) and "chained via" in fx["Yuan"][1]


def test_amount_usd_uses_the_payment_currency(small_db):
    con, *_ = small_db
    got = dict(rows(con, "SELECT tx_id, amount_usd FROM transactions"))
    assert got[3] == 100.0                           # paid in USD
    assert got[4] == pytest.approx(10 * EURO)        # paid in euro
    assert got[6] == pytest.approx(40 * YUAN)        # paid in yuan (chained rate)


def test_accounts_join_ignores_leading_zeros_and_header_order(small_db):
    con, *_ = small_db
    got = rows(con, "SELECT account_key, bank_name, entity_id FROM accounts ORDER BY 1")
    assert got == [("010-8000A", "Bank Ten", "E1"), ("020-8000B", "Bank Twenty", "E2"), ("030-8000C", "Bank Thirty", "E3")]


def test_attempt_start_is_earliest_transaction_not_first_file_row(small_db):
    con, *_ = small_db
    # The STACK block lists R4 (02:00) before R3 (01:00): the start must be R3 = tx 3.
    assert rows(con, "SELECT typology, header, n_tx, start_tx_id FROM attempts WHERE attempt_id = 1") == [("STACK", "STACK", 2, 3)]
    assert rows(con, "SELECT tx_id, seq FROM attempt_transactions WHERE attempt_id = 1 ORDER BY seq") == [(3, 1), (4, 2)]
    assert rows(con, "SELECT typology, header FROM attempts WHERE attempt_id = 2") == [("FAN-OUT", "FAN-OUT:  Max 2-degree Fan-Out")]


def test_pattern_row_matching_a_duplicated_transaction_is_reported_not_guessed(small_db):
    con, manifest, *_ = small_db
    # The CYCLE block's row equals R1 and its duplicate R5: it matches 2 transactions (R3 violated).
    assert manifest["pattern_rows.matched_several"] == 1
    assert manifest["pattern_rows.matched_once"] == 3
    assert rows(con, "SELECT count(*) FROM attempt_transactions WHERE attempt_id = 3") == [(0,)]


def test_data_version_ignores_build_time(small_db, tmp_path):
    _, manifest, raw, _ = small_db
    again = ingest.build(raw, tmp_path / "again.duckdb", memory_limit="1GB", threads=1)
    assert again["data_version"] == manifest["data_version"]
    changed = dict(manifest, **{"rows.transactions": 7})
    assert ingest.data_version_of(changed) != manifest["data_version"]


def test_verify_rules_pass_on_small_db(small_db):
    con, _, raw, _ = small_db
    results = {r.name: r for r in verify.check_rules(con, raw / "HI-Small_Trans.csv")}
    for name in ("R2 tx_id = CSV row number (every row, parsed independently)",
                 "R1 account key = '{bank}-{account}', no NULL keys",
                 "R6 amount_usd > 0 on every row",
                 "out_edges physically sorted by (acct, ts_min, tx_id)",
                 "data_version = hash of manifest without build time (D23)"):
        assert results[name].ok, results[name]
    # The CYCLE block matches two duplicate rows, so that attempt has no start: verify must catch it.
    start = results["R3 attempt start = earliest transaction by (ts_min, tx_id)"]
    assert not start.ok and start.actual == "0 wrong, 1 missing"


def test_missing_raw_file_stops_with_instructions(tmp_path, capsys):
    with pytest.raises(SystemExit):
        ingest.build(tmp_path, tmp_path / "x.duckdb")
    assert "Download only these files" in capsys.readouterr().err


def test_fx_missing_rate_fails_loudly():
    with pytest.raises(ValueError, match="No USD rate"):
        compute_usd_rates(["US Dollar", "Euro", "Rupee"], {("Euro", "US Dollar"): (1.1, 5)})


def test_fx_picks_the_direction_with_more_observations():
    pairs = {("Euro", "US Dollar"): (1.2, 3), ("US Dollar", "Euro"): (0.8, 10)}
    rate, n, method = compute_usd_rates(["US Dollar", "Euro"], pairs)["Euro"]
    assert (rate, n) == (pytest.approx(1 / 0.8), 10) and method.startswith("1 / median")


@pytest.mark.parametrize("text, error", [
    ("2022/09/01 00:20,a,b\n", "outside a block"),
    ("BEGIN LAUNDERING ATTEMPT - STACK\n" + R1 + "\nEND LAUNDERING ATTEMPT - CYCLE\n", "does not match"),
    ("BEGIN LAUNDERING ATTEMPT - STACK\n2022/09/01 00:20,a,b\nEND LAUNDERING ATTEMPT - STACK\n", "expected 11 fields"),
    ("BEGIN LAUNDERING ATTEMPT - STACK\n" + R1 + "\n", "open block"),
])
def test_pattern_parser_rejects_malformed_files(tmp_path, text, error):
    p = tmp_path / "p.txt"
    p.write_text(text)
    with pytest.raises(ValueError, match=error):
        parse_patterns(p)
