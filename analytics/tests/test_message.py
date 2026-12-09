"""Optional O1: scam-message checker (04 §5). TC2/TC3 as amended in D52, identifier extraction,
cues, the /message/analyze endpoint and TC15 (no link to a transaction).

TC2/TC3 (D52): the model is trained on UK spam, not Indian scam SMS, and its SCORE does not separate a
KYC scam from a genuine bank alert (both about 0.6-0.7; reported in E6). The tests therefore check what
the design promises: the CUES flag the scam and stay silent on genuine alerts; the score is shown last,
with its caveat. Tests marked `trained` use the real model from `make train-message`.
"""
import pytest
from fastapi.testclient import TestClient
from sklearn.pipeline import Pipeline

from fraudtrace import config
from fraudtrace.api.main import create_app
from fraudtrace.message.checker import SCORE_TITLE, MessageChecker, band_for, build_pipeline
from fraudtrace.message.cues import find_cues
from fraudtrace.message.identifiers import classify_number, find_identifiers
from test_api import AUTH, KEY, assert_error_shape, assert_no_ground_truth, bench

KYC_SCAM = ("Dear Customer, your SBI account will be blocked today due to pending KYC. Update your PAN immediately "
            "at http://sbi-kyc-update.in/verify to avoid suspension.")
OTP_ALERT = ("123456 is your OTP for a transaction of Rs 2,500.00 at AMAZON on HDFC Bank card XX1234. Valid for 10 mins. "
             "Do not share this OTP with anyone. -HDFC Bank")
CREDIT_ALERT = "Rs 5,000.00 credited to your a/c XX4321 on 08-12-26 by UPI ref 634512345678. Avl bal Rs 12,340.50. -SBI"

trained = pytest.mark.skipif(not (config.MODELS_DIR / config.MESSAGE_MODEL_FILE).is_file(),
                             reason="run `make train-message` first")


def codes(text):
    return {c["code"] for c in find_cues(text)}


@pytest.fixture(scope="module")
def tiny_checker():
    """A checker fitted on a few lines: enough for API tests that must not depend on `make train-message`."""
    texts = ["WIN a prize now call 09061701461", "claim your free reward txt WIN", "urgent prize claim now",
             "see you at lunch", "ok I will call you later", "are we meeting tomorrow"] * 2
    model: Pipeline = build_pipeline().set_params(tfidf__min_df=1).fit(texts, [1, 1, 1, 0, 0, 0] * 2)
    return MessageChecker(model, "msg-test")


@pytest.fixture()
def api(tiny_checker):
    with TestClient(create_app(con=bench("B12").con, internal_key=KEY)) as c:
        c.app.state.message_checker = tiny_checker
        yield c


# ---------------------------------------------------------------- TC2 / TC3 (amended, D52)
def test_tc2_kyc_scam_with_link_raises_the_scam_cues():
    assert {"LINK", "URGENCY", "ACCOUNT_THREAT"} <= codes(KYC_SCAM)


def test_tc3_genuine_bank_alerts_raise_no_cue():
    assert codes(OTP_ALERT) == set()          # "Do not share this OTP" is a warning, not a request
    assert codes(CREDIT_ALERT) == set()


@trained
def test_tc2_tc3_with_the_trained_model_cues_come_first_and_the_score_carries_its_caveat():
    checker = MessageChecker.load()
    scam = checker.analyze(KYC_SCAM)
    assert list(scam)[:3] == ["cues", "identifiers", "score"]          # display order: cues, identifiers, score
    assert scam["score_band"] != "LIKELY_GENUINE"
    assert scam["score_title"] == SCORE_TITLE and "not calibrated for Indian bank messages" in SCORE_TITLE
    assert {"type": "URL", "value": "http://sbi-kyc-update.in/verify"} in scam["identifiers"]
    for genuine in (OTP_ALERT, CREDIT_ALERT):
        assert checker.analyze(genuine)["cues"] == []


def test_credential_cue_needs_a_request_not_a_warning():
    assert "CREDENTIAL_REQUEST" in codes("Please share the OTP you received to complete KYC verification")
    assert "CREDENTIAL_REQUEST" in codes("Send your UPI PIN to receive the refund")
    assert "CREDENTIAL_REQUEST" not in codes("Never share your PIN or OTP with anyone, bank staff will never ask for it")


@pytest.mark.parametrize("text, code", [
    ("Congratulations! You have won Rs 25,00,000 in the KBC lucky draw", "PRIZE_OR_REFUND"),
    ("Your income tax refund of Rs 15,490 is approved, claim now", "PRIZE_OR_REFUND"),
    ("Pay Rs 49 delivery fee to release your parcel", "PAYMENT_REQUEST"),
    ("Please approve the collect request on your UPI app to receive cashback", "PAYMENT_REQUEST"),
    ("Your account will be suspended within 24 hours", "URGENCY"),
    ("Your SIM card will be blocked, update Aadhaar", "ACCOUNT_THREAT"),
    ("Visit bit.ly/3xYz now", "LINK"),
])
def test_each_cue(text, code):
    assert code in codes(text)


def test_cue_quotes_its_evidence():
    cue = next(c for c in find_cues(KYC_SCAM) if c["code"] == "ACCOUNT_THREAT")
    assert cue["evidence"].lower() in KYC_SCAM.lower() and cue["description"]


# ---------------------------------------------------------------- identifiers
def test_identifiers_urls_phones_upi_and_account_numbers():
    text = ("Update KYC at http://sbi-kyc-update.in/verify, www.hdfc-help.com or bit.ly/abc. Call +91 98765 43210 "
            "or 09061701461 or 9123456789. Pay Rs 49 to indiapost.help@ybl. Transfer to account 50100234567890, "
            "card ****1234, a/c XX4321. Mail help@indiapost.gov.in.")
    got = {(i["type"], i["value"]) for i in find_identifiers(text)}
    assert got == {("URL", "http://sbi-kyc-update.in/verify"), ("URL", "www.hdfc-help.com"), ("URL", "bit.ly/abc"),
                   ("PHONE", "+91 98765 43210"), ("PHONE", "09061701461"), ("PHONE", "9123456789"),
                   ("UPI_ID", "indiapost.help@ybl"), ("ACCOUNT_NUMBER", "50100234567890"),
                   ("ACCOUNT_NUMBER", "****1234"), ("ACCOUNT_NUMBER", "a/c XX4321")}


def test_identifiers_ignore_amounts_otps_dates_and_email_addresses():
    text = "OTP 123456 for Rs 2,500.00 on 08-12-26 at 10:45. Balance Rs 12,340.50. Write to care@hdfcbank.com"
    assert find_identifiers(text) == []


def test_identifiers_order_of_appearance_and_no_duplicates():
    text = "Call 9123456789 now. Again: 9123456789. Link http://x.in/a"
    assert find_identifiers(text) == [{"type": "PHONE", "value": "9123456789"}, {"type": "URL", "value": "http://x.in/a"}]


def test_identifier_url_drops_trailing_punctuation():
    assert find_identifiers("Go to http://x.in/claim.") == [{"type": "URL", "value": "http://x.in/claim"}]


@pytest.mark.parametrize("raw, kind", [("+44 7700 900123", "PHONE"), ("919876543210", "PHONE"), ("022 2345 6789", "PHONE"),
                                       ("123456789", "ACCOUNT_NUMBER"), ("4111 1111 1111 1111", "ACCOUNT_NUMBER"),
                                       ("12345678", None), ("5123456789", "ACCOUNT_NUMBER")])
def test_number_classification(raw, kind):
    assert classify_number(raw) == kind


# ---------------------------------------------------------------- the model's output
def test_score_bands():
    assert band_for(0.7) == "LIKELY_SCAM" and band_for(0.69) == "UNCLEAR" and band_for(0.3) == "LIKELY_GENUINE"


def test_top_terms_are_words_of_this_message(tiny_checker):
    terms = tiny_checker.analyze("WIN a prize now")["top_terms"]
    assert terms and all(set(t["term"].split()) <= {"win", "prize", "now"} for t in terms)
    assert terms[0]["weight"] > 0


# ---------------------------------------------------------------- API, TC15
def test_analyze_endpoint_contract(api):
    r = api.post("/message/analyze", json={"text": KYC_SCAM}, headers=AUTH)
    assert r.status_code == 200, r.text
    body = r.json()
    assert list(body) == ["cues", "identifiers", "score", "score_title", "score_band", "top_terms", "checker_version", "note"]
    assert 0 <= body["score"] <= 1 and body["checker_version"] == "msg-test"
    assert_no_ground_truth(body)


def test_tc15_analyze_takes_only_text_and_never_mentions_a_transaction(api):
    for extra in ({"tx_id": 1}, {"case_id": 1}, {"tx_ids": [1]}):
        assert_error_shape(api.post("/message/analyze", json={"text": "hi", **extra}, headers=AUTH), 422)
    body = api.post("/message/analyze", json={"text": "Transfer 500 to account 50100234567890"}, headers=AUTH).json()
    assert "tx" not in str(sorted(_keys(body)))


def _keys(obj):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield k
            yield from _keys(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _keys(v)


def test_tc15_no_api_route_joins_messages_and_transactions(api):
    paths = list(api.app.openapi()["paths"])
    assert [p for p in paths if "message" in p] == ["/message/analyze"]
    assert not [p for p in paths if "transaction" in p and "message" in p]


def test_analyze_bounds_and_key(api):
    assert_error_shape(api.post("/message/analyze", json={"text": ""}, headers=AUTH), 422)
    assert_error_shape(api.post("/message/analyze", json={"text": "x" * (config.MESSAGE_MAX_CHARS + 1)}, headers=AUTH), 422)
    assert_error_shape(api.post("/message/analyze", json={"text": "hi"}), 401)


def test_untrained_checker_is_503_not_a_score(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "MODELS_DIR", tmp_path)
    with TestClient(create_app(con=bench("B12").con, internal_key=KEY)) as c:
        assert_error_shape(c.post("/message/analyze", json={"text": "hi"}, headers=AUTH), 503)
