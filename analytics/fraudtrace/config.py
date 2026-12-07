"""All configurable defaults live here (CLAUDE.md). Later milestones add their own sections."""
import os
from pathlib import Path

# --- Paths -----------------------------------------------------------------------
# Repository root = three levels above this file (analytics/fraudtrace/config.py).
REPO_ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = REPO_ROOT / "data" / "raw"
PROCESSED_DIR = REPO_ROOT / "data" / "processed"
DUCKDB_PATH = Path(os.environ.get("DUCKDB_PATH", PROCESSED_DIR / "fraudtrace.duckdb"))
if not DUCKDB_PATH.is_absolute():
    DUCKDB_PATH = REPO_ROOT / DUCKDB_PATH

# The only three IBM AML files we use (03_DATA §1).
RAW_FILES = {
    "transactions": "HI-Small_Trans.csv",
    "patterns": "HI-Small_Patterns.txt",
    "accounts": "HI-Small_accounts.csv",
}
DATASET_URL = "https://www.kaggle.com/datasets/ealtman2019/ibm-transactions-for-anti-money-laundering-aml"

# --- DuckDB resource caps (D19) -----------------------------------------------------
DUCKDB_BUILD_MEMORY_LIMIT = "3GB"   # offline build: make data / make train
DUCKDB_BUILD_THREADS = 4
DUCKDB_API_MEMORY_LIMIT = "4GB"     # read-only API connection (M4)

# --- Data rules ------------------------------------------------------------------
DATASET_START = "2022-09-01 00:00:00"   # ts_min = minutes since this moment
RAW_TIMESTAMP_FORMAT = "%Y/%m/%d %H:%M"
USD = "US Dollar"

# Bump when the pipeline's output changes; it is part of data_version (D23).
PIPELINE_VERSION = "1.0.0"
