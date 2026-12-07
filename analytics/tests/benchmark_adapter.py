"""Load a benchmark case (benchmark/cases/*.json) into an in-memory DuckDB with the production
schema, so that the PRODUCTION engine is the code under test (06_TESTING §1.1, D27).

The case files keep the reference tracer's format. This adapter translates it:
  - string transaction IDs ("t0", "t1", ...) -> integer tx_ids in (ts, id) order
  - account names ("A", "V")                 -> used directly as account keys
  - params: min_amount -> min_follow_usd; window (minutes) -> window_hours
"""
import json
from pathlib import Path

import duckdb

from fraudtrace import config
from fraudtrace.data.ingest import ACCOUNTS_DDL, TRANSACTIONS_DDL, build_edge_tables
from fraudtrace.tracing.models import Method, TraceParams
from fraudtrace.tracing.store import TransactionStore

CASES_DIR = config.REPO_ROOT / "benchmark" / "cases"
METHODS = {"proportional": Method.PROPORTIONAL, "fifo": Method.FIFO, "suspected_first": Method.SUSPECTED_FIRST}


def case_paths() -> list:
    return sorted(CASES_DIR.glob("B*.json"))


def load_case(path: Path) -> dict:
    return json.loads(path.read_text())


class BenchmarkCase:
    def __init__(self, case: dict):
        self.case = case
        ordered = sorted(case["transactions"], key=lambda t: (t["ts"], t["id"]))
        self.int_id = {t["id"]: i for i, t in enumerate(ordered, start=1)}
        self.str_id = {i: s for s, i in self.int_id.items()}
        self.con = duckdb.connect()                    # in-memory
        self._load(ordered)
        self.store = TransactionStore(self.con)

    def _load(self, ordered: list) -> None:
        self.con.execute(TRANSACTIONS_DDL)
        self.con.execute(ACCOUNTS_DDL)
        self.con.execute("CREATE TABLE build_manifest (key VARCHAR PRIMARY KEY, value VARCHAR NOT NULL)")
        self.con.execute("INSERT INTO build_manifest VALUES ('data_version', 'benchmark')")
        rows = []
        for t in ordered:
            rows.append((self.int_id[t["id"]], t["ts"], t["from"], t["to"], float(t["amount"]), t["from"] == t["to"]))
        self.con.executemany(f"""
            INSERT INTO transactions VALUES
            ($1, TIMESTAMP '{config.DATASET_START}' + to_minutes(CAST($2 AS BIGINT)), $2,
             'BENCH', $3, $3, 'BENCH', $4, $4, $5, 'US Dollar', $5, 'US Dollar', 'ACH', $5, $6, 0)""", rows)
        self.con.execute("""INSERT INTO accounts SELECT DISTINCT k, 'BENCH', k, 'Bench bank', k, k FROM
                            (SELECT from_key AS k FROM transactions UNION SELECT to_key FROM transactions)""")
        build_edge_tables(self.con)

    def params(self, method: Method) -> TraceParams:
        p = self.case.get("params", {})
        kwargs = {"source_tx_id": self.int_id[self.case["source_tx_id"]], "method": method}
        if "hop_limit" in p:
            kwargs["hop_limit"] = p["hop_limit"]
        if "max_accounts" in p:
            kwargs["max_accounts"] = p["max_accounts"]
        if "min_amount" in p:
            kwargs["min_follow_usd"] = p["min_amount"]
        if "window" in p:
            kwargs["window_hours"] = p["window"] / 60
        if "opening_mode" in p:
            kwargs["opening_balance_mode"] = p["opening_mode"].upper()
        return TraceParams(**kwargs)
