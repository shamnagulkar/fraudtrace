"""M1 data tests on the real DuckDB built by `make data` (06_TESTING §1.2).

Skipped when the database has not been built (e.g. on a fresh clone without the raw data).
"""
import duckdb
import pytest

from fraudtrace import config
from fraudtrace.data.patterns import parse_patterns

pytestmark = pytest.mark.skipif(not config.DUCKDB_PATH.is_file(),
                                reason="data/processed/fraudtrace.duckdb not built: run `make data`")


@pytest.fixture(scope="module")
def con():
    c = duckdb.connect(str(config.DUCKDB_PATH), read_only=True)
    c.execute(f"SET memory_limit='{config.DUCKDB_BUILD_MEMORY_LIMIT}'")
    yield c
    c.close()


def one(con, sql):
    return con.execute(sql).fetchone()


def test_row_counts(con):
    assert one(con, "SELECT count(*) FROM transactions") == (5_078_345,)
    assert one(con, "SELECT sum(is_laundering) FROM transactions") == (5_177,)
    n_non_self, = one(con, "SELECT count(*) FROM transactions WHERE NOT is_self")
    assert one(con, "SELECT count(*) FROM out_edges") == (n_non_self,)
    assert one(con, "SELECT count(*) FROM in_edges") == (n_non_self,)


def test_pattern_join_matches_each_row_exactly_once(con):
    manifest = dict(con.execute("SELECT key, value FROM build_manifest").fetchall())
    assert manifest["pattern_rows.total"] == manifest["pattern_rows.matched_once"] == "3209"
    assert one(con, "SELECT count(*), count(DISTINCT tx_id) FROM attempt_transactions") == (3209, 3209)
    assert one(con, "SELECT count(*) FROM attempts") == (370,)


def test_fifteen_currencies_have_fx_rates(con):
    assert one(con, "SELECT count(*), count(*) FILTER (WHERE usd_rate > 0) FROM fx_rates") == (15, 15)
    currencies, = one(con, "SELECT count(*) FROM (SELECT payment_currency FROM transactions "
                           "UNION SELECT receiving_currency FROM transactions)")
    assert currencies == 15


def test_no_null_keys_and_keys_contain_the_bank(con):
    assert one(con, """SELECT count(*) FROM transactions
                       WHERE from_key IS NULL OR to_key IS NULL
                          OR from_key <> from_bank || '-' || from_account
                          OR to_key <> to_bank || '-' || to_account""") == (0,)
    assert one(con, "SELECT count(*) FROM accounts WHERE account_key <> bank || '-' || account") == (0,)


def test_amount_usd_is_positive(con):
    assert one(con, "SELECT count(*) FROM transactions WHERE amount_usd IS NULL OR amount_usd <= 0") == (0,)


def test_every_account_has_bank_and_entity(con):
    assert one(con, "SELECT count(*) FROM accounts WHERE bank_name IS NULL OR entity_id IS NULL") == (0,)


def test_first_csv_row_is_tx_1(con):
    raw = config.RAW_DIR / config.RAW_FILES["transactions"]
    with open(raw) as f:
        next(f)
        first = next(f).strip().split(",")
    got = one(con, "SELECT strftime(ts, '%Y/%m/%d %H:%M'), from_bank, from_account FROM transactions WHERE tx_id = 1")
    assert got == (first[0], first[1], first[2])


def test_attempt_start_is_earliest_even_when_file_order_differs(con):
    """Rows inside some blocks (e.g. STACK) are not in time order; the start must not be the first row."""
    attempts = parse_patterns(config.RAW_DIR / config.RAW_FILES["patterns"])
    out_of_order = [a for a in attempts if [r[0] for r in a.rows] != sorted(r[0] for r in a.rows)]
    assert out_of_order, "expected some blocks whose rows are not in time order"
    for a in out_of_order:
        start_ts, = one(con, f"""SELECT strftime(t.ts, '%Y/%m/%d %H:%M') FROM attempts x
                                 JOIN transactions t ON t.tx_id = x.start_tx_id WHERE x.attempt_id = {a.attempt_id}""")
        assert start_ts == min(r[0] for r in a.rows)


def test_account_lookup_uses_sorted_edge_table(con):
    acct, = one(con, "SELECT acct FROM out_edges WHERE rowid = 1000")
    got = con.execute(f"SELECT ts_min, tx_id FROM out_edges WHERE acct = '{acct}' ORDER BY rowid").fetchall()
    assert got and got == sorted(got)
