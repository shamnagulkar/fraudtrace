"""M6 seed cases (03 §7, D38): selection rules, and that nothing sent to the backend can reveal
the answer. Runs on the real data (skipped before `make data`)."""
import re

import pytest

from fraudtrace import config
from fraudtrace.data.victim_payment import victim_payment
from fraudtrace.seed import make_seed_cases as seed
from fraudtrace.tracing import store as store_module

pytestmark = pytest.mark.skipif(not config.DUCKDB_PATH.is_file(), reason="run `make data` first")


@pytest.fixture(scope="module")
def con():
    c = store_module.connect()
    yield c
    c.close()


@pytest.fixture(scope="module")
def built(con):
    return seed.build(con)


def test_selection_is_deterministic(con, built):
    assert seed.build(con) == built


def test_thirty_positives_stratified_over_all_typologies_preferring_inflow_ge_first(con, built):
    _, entries = built
    positives = [e for e in entries if e["kind"] == "POSITIVE"]
    assert len(positives) == 30
    counts = {}
    for e in positives:
        counts[e["typology"]] = counts.get(e["typology"], 0) + 1
    assert counts == config.SEED_TYPOLOGY_QUOTA and len(counts) == 8
    # every typology has >= 7 inflow_ge_first attempts (D38 + O-E), so the preferred rule always suffices
    assert {e["victim_payment_rule"] for e in positives} == {"inflow_ge_first"}
    for e in positives:                       # the stored source really is the D38 victim payment
        vp = victim_payment(con, e["attempt_id"])
        assert (vp.source_tx_id, vp.rule, vp.entry_account) == (e["source_tx_id"], e["victim_payment_rule"], e["entry_account"])


def test_ten_negative_controls_are_ordinary_and_similar_to_a_positive(con, built):
    _, entries = built
    negatives = [e for e in entries if e["kind"] == "NEGATIVE_CONTROL"]
    assert len(negatives) == 10
    attempt_accounts = {r[0] for r in con.execute("""
        SELECT t.from_key FROM attempt_transactions JOIN transactions t USING (tx_id)
        UNION SELECT t.to_key FROM attempt_transactions JOIN transactions t USING (tx_id)""").fetchall()}
    for e in negatives:
        tx = con.execute("SELECT is_self, is_laundering, ts_min, amount_usd, from_key, to_key FROM transactions WHERE tx_id = ?",
                         [e["source_tx_id"]]).fetchone()
        anchor = con.execute("SELECT ts_min, amount_usd FROM transactions WHERE tx_id = ?",
                             [e["paired_with_source_tx_id"]]).fetchone()
        assert tx[0] is False and tx[1] == 0
        assert tx[4] not in attempt_accounts and tx[5] not in attempt_accounts
        assert abs(tx[2] - anchor[0]) <= config.SEED_NEG_TIME_WINDOW_MIN
        assert abs(tx[3] - anchor[1]) <= config.SEED_NEG_AMOUNT_TOLERANCE * anchor[1] + 1e-9


def test_sources_are_unique_and_not_self_transfers(con, built):
    payload, _ = built
    ids = [p["sourceTxId"] for p in payload]
    assert len(set(ids)) == 40
    assert con.execute("SELECT count(*) FROM transactions WHERE tx_id IN (SELECT unnest(?::BIGINT[])) AND NOT is_self",
                       [ids]).fetchone()[0] == 40


def test_payload_cannot_reveal_the_answer(built):
    """Only {sourceTxId, complaintSummary}; one neutral template for every case; mixed order."""
    payload, entries = built
    assert all(set(p) == {"sourceTxId", "complaintSummary"} for p in payload)
    template = re.compile(r"Customer reports a transfer of [\d,]+\.\d\d [A-Za-z ]+ from account \S+ on "
                          r"\d{4}-\d\d-\d\d \d\d:\d\d and asks the bank to trace where the money went\.")
    assert all(template.fullmatch(p["complaintSummary"]) for p in payload)
    words = " ".join(p["complaintSummary"].lower() for p in payload)
    for hint in ("launder", "attempt", "typology", "mule", "fraud", "control", "positive", "fan", "cycle"):
        assert hint not in words
    kinds = [e["kind"] for e in entries]
    assert kinds != sorted(kinds) and kinds != sorted(kinds, reverse=True)     # shuffled, not grouped
