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

# --- Tracing engine (04_ALGORITHMS §2, D8) -------------------------------------------
ENGINE_VERSION = "1.0.0"
TRACE_METHOD = "PROPORTIONAL"            # PROPORTIONAL | FIFO | SUSPECTED_FIRST
TRACE_WINDOW_HOURS = 120                 # 5 days: 90% of IBM attempts finish within ~4.6 days
TRACE_HOP_LIMIT = 6                      # the reported transaction is hop 1
TRACE_MIN_FOLLOW_USD = None              # None -> max(floor, fraction x source amount), below
TRACE_MIN_FOLLOW_FLOOR_USD = 1.0
TRACE_MIN_FOLLOW_FRACTION = 0.001
TRACE_MAX_ACCOUNTS = 300                 # reaching it marks the trace "truncated"
TRACE_OPENING_BALANCE_MODE = "ESTIMATED" # ESTIMATED | ZERO
HIGH_ACTIVITY_TX_COUNT = 200             # more transactions than this in the window -> HIGH_ACTIVITY_ACCOUNT

# Numerical tolerances. The first two are the same values the reference tracer uses, so the
# production engine makes exactly the same "is this zero?" decisions.
AMOUNT_EPS = 1e-12        # an amount at or below this is treated as zero
LOT_DUST_EPS = 1e-9       # a lot at or below this is removed from a ledger after a withdrawal
CONSERVATION_REL_TOL = 1e-6   # conservation must hold within 1e-6 x source amount (D27)

# --- Pattern detection (04_ALGORITHMS §3, milestone M3) ----------------------------
# Patterns are found on the SOURCE and TRACED edges of one trace only (D24).
PATTERN_FAN_K_OUT = 3                   # FAN_OUT: >= 3 distinct receivers ...
PATTERN_FAN_K_IN = 3                    # FAN_IN: >= 3 distinct senders ...
PATTERN_FAN_WINDOW_MIN = 24 * 60        # ... within any 24 h window (inclusive)
PATTERN_CYCLE_MAX_LEN = 6               # CYCLE: closed time-respecting path of at most 6 transfers
PATTERN_SPLIT_MIN_BRANCHES = 2          # SPLIT_MERGE: >= 2 node-disjoint routes; route length 2..hop_limit
PATTERN_PATH_CAP = 10_000               # max paths explored per start (else PATTERN_SEARCH_TRUNCATED)
PATTERN_RAPID_WINDOW_MIN = 24 * 60      # RAPID_PASS_THROUGH: look at [t1, t1 + 24 h] (inclusive) ...
PATTERN_RAPID_SHARE = 0.8               # ... and flag if sent >= 80% of received (D26)

# --- Analytics API (02_ARCHITECTURE §4 and §7, milestone M4) -------------------------
API_HOST = "127.0.0.1"                  # never reachable from other machines
API_PORT = 8001
API_KEY_HEADER = "X-Internal-Key"
API_KEY_ENV = "ANALYTICS_INTERNAL_KEY"  # shared secret with Spring Boot, from .env
API_KEY_MIN_LENGTH = 16                 # refuse to start with a short or placeholder key
# User-facing parameter bounds (D31): checked here and in the backend, not in the engine.
API_WINDOW_HOURS_RANGE = (1, 720)
API_HOP_LIMIT_RANGE = (1, 10)
API_MAX_ACCOUNTS_RANGE = (10, 1000)
API_SEARCH_LIMIT_MAX = 200
API_SEARCH_LIMIT_DEFAULT = 50

# --- Risk model (04_ALGORITHMS §4, milestone M5) --------------------------------------
MODELS_DIR = REPO_ROOT / "data" / "models"          # git-ignored; `make train` recreates it
RESULTS_DIR = REPO_ROOT / "results"
RISK_TRAIN_DAYS = (1, 6)                            # 1-6 Sep: training
RISK_VALID_DAYS = (7, 8)                            # 7-8 Sep: early stopping + grid choice
RISK_TEST_DAYS = (9, 10)                            # 9-10 Sep: reported metrics only
RISK_GRID = {"max_depth": [4, 6, 8], "learning_rate": [0.05, 0.1], "min_child_weight": [1, 10]}
RISK_MAX_TREES = 2000
RISK_EARLY_STOPPING = 50
RISK_SEED = 2026
RISK_THREADS = 4
RISK_RULE_AMOUNT_RATIO = 3.0                        # rule baseline: new payee AND amount > 3x sender mean
RISK_LEAKAGE_GUARD_PR_AUC = 0.9                     # test PR-AUC above this -> stop and investigate leakage
RISK_EXPLAIN_MAX_TX = 500
RISK_TOP_REASONS = 3
RISK_TC6_MIN_PRIOR_TX = 20                          # "established sender" for TC6

# --- Seed cases (M6, 03 §7) -------------------------------------------------------
# 30 simulated complaints from laundering attempts (D38 victim payment), stratified by typology:
# more of the typologies 03 §7 prefers, a few of the others; every typology appears.
SEED_TYPOLOGY_QUOTA = {
    "FAN-OUT": 5, "SCATTER-GATHER": 5, "GATHER-SCATTER": 4, "STACK": 4, "CYCLE": 4,
    "FAN-IN": 3, "BIPARTITE": 3, "RANDOM": 2,
}
SEED_RULE_PREFERENCE = ["inflow_ge_first", "inflow_largest", "fallback_start"]   # user decision (M6)
SEED_NEGATIVES = 10                     # negative controls: ordinary, non-laundering payments
SEED_NEG_AMOUNT_TOLERANCE = 0.20        # a control's USD amount is within ±20% of its paired positive ...
SEED_NEG_TIME_WINDOW_MIN = 24 * 60      # ... and its time within ±24 h of it
SEED_RANDOM_SEED = 2026
SEED_BACKEND_URL = "http://127.0.0.1:8080"
SEED_ANSWER_KEY = RESULTS_DIR / "seed_answer_key.json"

# --- Scam-message checker (04_ALGORITHMS §5, optional O1) -------------------------------
# UCI SMS Spam Collection: spam vs ham SMS, NOT scam-specific (a stated limitation).
MESSAGE_DATA_URL = "https://archive.ics.uci.edu/static/public/228/sms+spam+collection.zip"
MESSAGE_DATA_DIR = RAW_DIR / "sms"                      # git-ignored, recreated by `make train-message`
MESSAGE_DATA_FILE = "SMSSpamCollection"
MESSAGE_DATA_SHA256 = "7d039a24a6083ed9ef0f806ebad56bbb976e3aeb8de05669173bfdc4996c239d"
MESSAGE_MODEL_FILE = "message_checker.joblib"           # in MODELS_DIR
MESSAGE_TEST_SHARE = 0.2                                # stratified 80/20 split
MESSAGE_SEED = 2026
MESSAGE_NGRAMS = (1, 2)                                 # TF-IDF word 1-2 grams
MESSAGE_MIN_DF = 2                                      # ignore n-grams seen in only one training message
MESSAGE_LIKELY_SCAM = 0.7                               # score >= 0.7 -> LIKELY_SCAM
MESSAGE_LIKELY_GENUINE = 0.3                            # score <= 0.3 -> LIKELY_GENUINE; between -> UNCLEAR
MESSAGE_TOP_TERMS = 5
MESSAGE_MAX_CHARS = 2000                                # one SMS/WhatsApp message, pasted by the investigator
