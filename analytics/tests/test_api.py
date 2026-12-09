"""Analytics API tests (milestone M4): internal key, contract, bounds, errors, label leakage,
OpenAPI file. Most run on an in-memory benchmark case; the last group uses the real database."""
import json

import pytest
from fastapi.testclient import TestClient

from benchmark_adapter import METHODS, BenchmarkCase, case_paths, load_case
from fraudtrace import config
from fraudtrace.api.export_openapi import OUT as OPENAPI_FILE, openapi_text
from fraudtrace.api.main import create_app
from fraudtrace.tracing.engine import trace
from fraudtrace.tracing.models import Method, TraceParams

KEY = "k" * 32
AUTH = {config.API_KEY_HEADER: KEY}
# Words that would reveal ground truth (FR14, CLAUDE.md rule 5). No response key may contain them.
FORBIDDEN = ("laundering", "attempt", "typology", "label", "ground_truth")


def bench(case_id: str) -> BenchmarkCase:
    return BenchmarkCase(load_case(next(p for p in case_paths() if p.stem == case_id)))


@pytest.fixture(scope="module")
def b12():
    return bench("B12")


@pytest.fixture(scope="module")
def client(b12):
    with TestClient(create_app(con=b12.con, internal_key=KEY)) as c:
        yield c


def every_endpoint(b: BenchmarkCase, account_key: str, source_tx: int) -> list:
    """(method, path, json body) for one valid call of every endpoint."""
    return [("GET", "/health", None),
            ("GET", "/transactions/search?limit=5", None),
            ("GET", f"/transactions/{source_tx}", None),
            ("GET", f"/accounts/{account_key}/summary", None),
            ("POST", "/trace", {"source_tx_id": source_tx}),
            ("POST", "/trace/sensitivity", {"source_tx_id": source_tx}),
            ("POST", "/risk/explain", {"tx_ids": [source_tx]}),
            ("POST", "/message/analyze", {"text": "Your account will be blocked, update KYC at http://x.in/a"})]


def call(client, method, path, body=None, headers=AUTH):
    return client.request(method, path, json=body, headers=headers)


def all_keys(value, found=None) -> set:
    found = set() if found is None else found
    if isinstance(value, dict):
        for k, v in value.items():
            found.add(str(k).lower())
            all_keys(v, found)
    elif isinstance(value, list):
        for v in value:
            all_keys(v, found)
    return found


def assert_no_ground_truth(payload) -> None:
    leaks = sorted(k for k in all_keys(payload) if any(w in k for w in FORBIDDEN))
    assert not leaks, f"ground-truth field(s) in a response: {leaks}"


def assert_error_shape(resp, status):
    assert resp.status_code == status, resp.text
    body = resp.json()
    assert set(body) == {"timestamp", "status", "error", "message", "path"} and body["status"] == status


# ------------------------------------------------------------------ the internal key
def test_the_test_list_covers_every_route(client):
    """If someone adds an endpoint, it must be added to every_endpoint (so key and leak tests cover it)."""
    paths = client.app.openapi()["paths"]                   # every route the app publishes
    routes = {(method.upper(), path) for path, ops in paths.items() for method in ops}
    tested = {("GET", "/health"), ("GET", "/transactions/search"), ("GET", "/transactions/{tx_id}"),
              ("GET", "/accounts/{account_key}/summary"), ("POST", "/trace"), ("POST", "/trace/sensitivity"),
              ("POST", "/risk/explain"), ("POST", "/message/analyze")}
    assert routes == tested


@pytest.mark.parametrize("headers", [{}, {config.API_KEY_HEADER: "wrong-key-wrong-key-wrong"},
                                     {config.API_KEY_HEADER: KEY[:-1]}, {"X-Other-Key": KEY}],
                         ids=["missing", "wrong", "one-char-short", "other-header"])
def test_every_endpoint_rejects_a_missing_or_wrong_key(client, b12, headers):
    for method, path, body in every_endpoint(b12, "A", b12.int_id["t0"]):
        resp = call(client, method, path, body, headers=headers)
        assert_error_shape(resp, 401)
        assert config.API_KEY_HEADER in resp.json()["message"]


def test_every_endpoint_accepts_the_right_key(b12, monkeypatch, tmp_path):
    """The benchmark DB has no risk model and the models folder is empty (as on a fresh clone), so
    /risk/explain and /message/analyze answer 503 (but not 401), whatever this laptop has trained."""
    monkeypatch.setattr(config, "MODELS_DIR", tmp_path)
    with TestClient(create_app(con=b12.con, internal_key=KEY)) as c:
        for method, path, body in every_endpoint(b12, "A", b12.int_id["t0"]):
            expected = 503 if path in ("/risk/explain", "/message/analyze") else 200
            assert call(c, method, path, body).status_code == expected, path


@pytest.mark.parametrize("bad", [None, "", "change-me", "short"])
def test_service_refuses_to_start_without_a_proper_key(b12, bad, monkeypatch):
    monkeypatch.delenv(config.API_KEY_ENV, raising=False)
    with pytest.raises(RuntimeError, match=config.API_KEY_ENV):
        create_app(con=b12.con, internal_key=bad)


def test_key_is_read_from_the_environment(b12, monkeypatch):
    monkeypatch.setenv(config.API_KEY_ENV, KEY)
    with TestClient(create_app(con=b12.con)) as c:
        assert c.get("/health", headers=AUTH).status_code == 200


def test_no_docs_pages_are_served(client):
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert client.get(path, headers=AUTH).status_code == 404


# ------------------------------------------------------------------ contract and behaviour
def test_trace_endpoint_returns_exactly_the_engine_result(client, b12):
    resp = call(client, "POST", "/trace", {"source_tx_id": b12.int_id["t0"], "method": "FIFO",
                                           "max_accounts": 10, "min_follow_usd": 1.0})
    assert resp.status_code == 200
    got = resp.json()
    params = TraceParams(source_tx_id=b12.int_id["t0"], method=Method.FIFO, max_accounts=10, min_follow_usd=1.0)
    expected = json.loads(trace(b12.store, params).to_json())
    got["summary"].pop("runtime_ms"), expected["summary"].pop("runtime_ms")
    assert got == expected
    assert "from" in got["edges"][0] and "from_" not in got["edges"][0]      # JSON field name is "from"
    assert {p["type"] for p in got["patterns"]} >= {"FAN_OUT", "FAN_IN", "SPLIT_MERGE"}


def test_sensitivity_endpoint(client, b12):
    resp = call(client, "POST", "/trace/sensitivity", {"source_tx_id": b12.int_id["t0"], "max_accounts": 10})
    body = resp.json()
    assert resp.status_code == 200 and set(body) == {"proportional", "fifo", "suspected_first", "ranges"}
    assert [body[k]["params"]["method"] for k in ("proportional", "fifo", "suspected_first")] == \
        ["PROPORTIONAL", "FIFO", "SUSPECTED_FIRST"]
    assert body["ranges"]["total_held"]["min"] == pytest.approx(3000)


def test_trace_is_deterministic_through_the_api(client, b12):
    def once():
        body = call(client, "POST", "/trace", {"source_tx_id": b12.int_id["t0"]}).json()
        body["summary"].pop("runtime_ms")
        return json.dumps(body, sort_keys=True)
    assert once() == once()


@pytest.mark.parametrize("change, field", [
    ({"window_hours": 0.5}, "window_hours"), ({"window_hours": 721}, "window_hours"),
    ({"hop_limit": 0}, "hop_limit"), ({"hop_limit": 11}, "hop_limit"),
    ({"max_accounts": 9}, "max_accounts"), ({"max_accounts": 1001}, "max_accounts"),
    ({"min_follow_usd": -1}, "min_follow_usd"), ({"method": "RANDOM"}, "method"),
    ({"opening_balance_mode": "GUESS"}, "opening_balance_mode"), ({"windw_hours": 24}, "windw_hours"),
])
def test_trace_parameter_bounds(client, b12, change, field):
    """02 §7 / D31: the API enforces the user-facing bounds and rejects unknown fields."""
    resp = call(client, "POST", "/trace", {"source_tx_id": b12.int_id["t0"], **change})
    assert_error_shape(resp, 422)
    assert field in resp.json()["message"]


def test_bounds_edges_are_allowed(client, b12):
    for body in ({"window_hours": 1, "hop_limit": 1, "max_accounts": 10},
                 {"window_hours": 720, "hop_limit": 10, "max_accounts": 1000, "min_follow_usd": 0}):
        assert call(client, "POST", "/trace", {"source_tx_id": b12.int_id["t0"], **body}).status_code == 200


def test_sensitivity_rejects_a_method(client, b12):
    resp = call(client, "POST", "/trace/sensitivity", {"source_tx_id": b12.int_id["t0"], "method": "FIFO"})
    assert_error_shape(resp, 422)


def test_unknown_and_self_transfer_sources():
    b08 = bench("B08")                                       # t1 is the self-transfer A->A
    with TestClient(create_app(con=b08.con, internal_key=KEY)) as c:
        assert_error_shape(call(c, "POST", "/trace", {"source_tx_id": 999}), 404)
        assert_error_shape(call(c, "GET", "/transactions/999"), 404)
        assert_error_shape(call(c, "GET", "/accounts/NOPE/summary"), 404)
        resp = call(c, "POST", "/trace", {"source_tx_id": b08.int_id["t1"]})
        assert_error_shape(resp, 422)
        assert "self-transfer" in resp.json()["message"]
        assert call(c, "GET", f"/transactions/{b08.int_id['t1']}").json()["is_self_transfer"] is True
        assert call(c, "GET", "/accounts/A/summary").json()["self_transfer_count"] == 1


def test_search_filters_and_paging(client, b12):
    page = call(client, "GET", "/transactions/search?account=D&limit=2").json()
    assert page["total"] == 3 and [i["to_account"] for i in page["items"]] == ["D", "D"]
    rest = call(client, "GET", "/transactions/search?account=D&limit=2&offset=2").json()
    assert len(rest["items"]) == 1
    assert call(client, "GET", "/transactions/search?min_usd=2000").json()["total"] == 1      # only V->A 3000
    assert_error_shape(call(client, "GET", f"/transactions/search?limit={config.API_SEARCH_LIMIT_MAX + 1}"), 422)


def test_risk_score_is_not_available_rather_than_zero(client, b12):
    """Without a trained model: NOT_AVAILABLE (never 0 or "safe"), and /risk/explain says why."""
    rec = call(client, "GET", f"/transactions/{b12.int_id['t1']}").json()
    assert rec["risk_score"] is None and rec["risk_score_status"] == "NOT_AVAILABLE"
    resp = call(client, "POST", "/risk/explain", {"tx_ids": [b12.int_id["t1"]]})
    assert_error_shape(resp, 503)
    assert "make train" in resp.json()["message"]


def test_health(client):
    body = call(client, "GET", "/health").json()
    assert body["status"] == "ok" and body["data_version"] == "benchmark"
    assert body["engine_version"] == config.ENGINE_VERSION and body["model_version"] is None


# ------------------------------------------------------------------ label leakage and the contract
def test_no_ground_truth_in_any_response_benchmark(client, b12):
    for method, path, body in every_endpoint(b12, "A", b12.int_id["t0"]):
        assert_no_ground_truth(call(client, method, path, body).json())
    assert_no_ground_truth(call(client, "POST", "/trace", {"source_tx_id": 999}).json())   # errors too


def test_openapi_contract_has_no_ground_truth_fields():
    """Covers every response model, including fields a test call might not fill."""
    assert_no_ground_truth(json.loads(openapi_text())["components"])


def test_openapi_file_is_up_to_date():
    assert OPENAPI_FILE.read_text() == openapi_text(), "run `make openapi` and commit docs/openapi-analytics.json"


# ------------------------------------------------------------------ on the real database
real = pytest.mark.skipif(not config.DUCKDB_PATH.is_file(), reason="run `make data` first")


@pytest.fixture(scope="module")
def real_client():
    with TestClient(create_app(internal_key=KEY)) as c:
        yield c


@real
def test_no_ground_truth_in_any_response_real_data(real_client):
    """Use transactions that ARE labelled laundering (picked here with ground truth, test-only):
    their records and traces must still show no label."""
    from fraudtrace.tracing import store as store_mod
    con = store_mod.connect()
    laundering = [r[0] for r in con.execute(
        "SELECT tx_id FROM transactions WHERE is_laundering = 1 AND NOT is_self ORDER BY tx_id LIMIT 3").fetchall()]
    account, = con.execute("SELECT to_key FROM transactions WHERE tx_id = ?", [laundering[0]]).fetchone()
    con.close()
    for tx in laundering:
        for method, path, body in every_endpoint(None, account, tx):
            resp = call(real_client, method, path, body)
            assert resp.status_code == 200, (path, resp.text)
            assert_no_ground_truth(resp.json())
    rec = call(real_client, "GET", f"/transactions/{laundering[0]}").json()
    assert set(rec) == {"tx_id", "ts", "from_bank", "from_account", "from_key", "to_bank", "to_account", "to_key",
                        "amount_paid", "payment_currency", "amount_received", "receiving_currency",
                        "payment_format", "amount_usd", "is_self_transfer", "risk_score", "risk_score_status",
                        "risk_model_version"}


@real
def test_real_lookups_match_the_database(real_client):
    from fraudtrace.tracing import store as store_mod
    con = store_mod.connect()
    tx_id, bank, account, key = con.execute(
        "SELECT tx_id, from_bank, from_account, from_key FROM transactions WHERE NOT is_self ORDER BY tx_id LIMIT 1").fetchone()
    n_in, = con.execute("SELECT count(*) FROM in_edges WHERE acct = ?", [key]).fetchone()
    n_out, = con.execute("SELECT count(*) FROM out_edges WHERE acct = ?", [key]).fetchone()
    data_version, = con.execute("SELECT value FROM build_manifest WHERE key = 'data_version'").fetchone()
    con.close()
    summary = call(real_client, "GET", f"/accounts/{key}/summary").json()
    assert (summary["in_count"], summary["out_count"], summary["bank"], summary["account"]) == (n_in, n_out, bank, account)
    page = call(real_client, "GET", f"/transactions/search?bank={bank}&account={account}&limit=200").json()
    assert page["total"] >= n_in + n_out and all(key in (i["from_key"], i["to_key"]) for i in page["items"])
    times = [i["ts"] for i in page["items"]]
    assert times == sorted(times)
    assert call(real_client, "GET", "/health").json()["data_version"] == data_version
    window = call(real_client, "GET", "/transactions/search?from_ts=2022-09-05T10:00&to_ts=2022-09-05T10:05&limit=200").json()
    assert window["total"] > 0 and all("2022-09-05T10:00" <= i["ts"] <= "2022-09-05T10:05" for i in window["items"])
