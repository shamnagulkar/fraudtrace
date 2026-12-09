# FraudTrace — Decision Log

Status: **CONFIRMED** = agreed by the team · **DECIDED** = settled in planning (7 Dec 2026) on the team's instruction to choose what is best; it stands unless the team overrides it · **OPEN** = not yet settled.
Rule for Claude Code: do not contradict an entry silently. To change one, add a new entry that references it.

## D1 Core scope — CONFIRMED (5 Dec 2026)
The core is bank-side mule-chain tracing from a reported transaction: forward, time-respecting, multi-hop. It detects patterns, reports observed/attributable/unresolved amounts under stated assumptions, and gives evidence linked to records. A human decides.

## D2 Transaction risk score — CONFIRMED
XGBoost + SHAP. Every transaction is scored. Scores and reasons are shown beside traced edges as supporting evidence. They never change tracing or amounts.

## D3 Scam message — CONFIRMED (optional)
Victim-supplied text, pasted by the investigator, checked separately, and stored as its own evidence section. The system never infers a message–transaction link. If absent → NOT AVAILABLE.

## D4 Build priority — CONFIRMED
Tracing → risk + SHAP → dashboard + report → message checker.

## D5 Constraints — CONFIRMED
₹0 cost; free tools and data; 8 GB laptop + free Colab; everything explainable in the viva.

## D6 Dataset — DECIDED (replaces AMLSim)
IBM Transactions for AML (AMLworld), HI-Small, plus our own 13-case hand-built benchmark. Why: ready-made, minute timestamps, a hop-by-hop attempts file (ground truth for chains), 8 typologies including split-and-merge, the same IBM research line as AMLSim, and free. Data rules R1–R9 are in 03_DATA. Facts about the data come from published analyses and are re-verified on load (03_DATA §2).

## D7 Architecture — DECIDED (keeps the Stage I stack)
React+TS+Vite+Tailwind+Cytoscape / Spring Boot 3 + Security(JWT) + Flyway + MySQL 8 / Python FastAPI. **Added:** DuckDB as a read-only analytical store for the 5M transactions. Why: file-based, no server, fast indexed lookups, fits 8 GB RAM. A NetworkX graph of all 5M edges would not fit. Spring Boot persists every trace run, so results are reproducible.

## D8 Tracing defaults — DECIDED (to be re-checked by evaluation E2 sweep)
PROPORTIONAL by default; window 120 h; hop limit 6 (max 10); follow threshold max(1 USD, 0.1% of the source); max 300 accounts; estimated opening balance. Why: 90% of IBM attempts finish within ~4.6 days; the threshold and cap stop busy accounts from exploding the trace.

## D9 Allocation methods — DECIDED (change from Stage I)
PROPORTIONAL, FIFO, **SUSPECTED_FIRST** (replaces "poison-type"). Why: the report's example gives the same answer (15,000), but poison-type can attribute more money than the victim lost and breaks the report's own invariant. SUSPECTED_FIRST is the upper bound that still conserves money. Poison-style "account touched by suspected funds" is still visible as a node flag.

## D10 Opening balance — DECIDED
Estimated lower bound = max(0, net inflow since the dataset start, before activation). ZERO mode is available for comparison. Shown as an assumption and a flag.

## D11 Currency — DECIDED
Convert to USD with dataset-derived median rates; one `amount_usd` per transaction (= paid × rate) used for both debit and credit, so that money is conserved exactly. Never filter to one currency (chains cross currencies).

## D12 Event-heap tracing — DECIDED
Load an account's transactions only when it becomes active. This is mathematically equivalent to the report's full chronological scan (Alg. 9.3), and the equivalence is tested.

## D13 Patterns — DECIDED
FAN_OUT, FAN_IN, CYCLE, SPLIT_MERGE (report Alg. 9.2), plus new RAPID_PASS_THROUGH (the mule behaviour "money in, money out fast"). They run on the traced subgraph only. They are called "leads".

## D14 Risk model details — DECIDED
1–10 Sep only; time split 1–6 / 7–8 / 9–10; past-only features; variants with and without payment format (ACH artefact); the deployed model is **without** it; baselines are a rule and logistic regression.

## D15 Message checker — DECIDED (change from Stage I)
TF-IDF + Logistic Regression on the UCI SMS Spam Collection first (fast, CPU, explainable). DistilBERT becomes the stretch goal O2 on free Colab. Why: time; the module is optional; the baseline is enough to demonstrate the evidence flow.

## D16 No combined "fusion" score — DECIDED
Evidence sources stay separate (as in Stage I report §9.6). The case queue is ordered by the source transaction's risk score. No arbitrary weighted sum.

## D17 Demo cases — DECIDED
30 simulated complaints (first transactions of named attempts, across typologies) + 10 negative controls. Labels are hidden from the UI; the answer key is kept only in `results/`.

## D18 Hardware, hosting and timeline — DECIDED (7 Dec 2026)
Primary dev machine: MacBook Air M4, 16 GB RAM, 256 GB SSD (sufficient; the 8 GB teammate case is still supported via memory caps). MySQL via Homebrew rather than Docker, to save RAM/disk. Code lives in a private GitHub repo (data excluded). No calendar timeline: build continuously, milestone by milestone, as fast as possible (07_ROADMAP).

## D19 DuckDB memory caps — CONFIRMED (7 Dec 2026)
CLAUDE.md said `memory_limit='4GB'` and 03_DATA said `'3GB'`. Now: the offline build (`make data`, `make train`) uses `memory_limit='3GB'; threads=4`, and the read-only API connection is capped at `4GB`. Why: the build is the heaviest step and must fit on an 8 GB laptop next to the OS.

## D20 Money sent back to the victim — CONFIRMED (7 Dec 2026)
The victim account (sender of the reported transaction) is never activated. A traced transfer to it gets status `EXIT_RETURNED_TO_VICTIM` and adds to a new `returned_to_victim` amount, which is part of the conservation equation. This check comes before the hop-limit, threshold and size-cap exits. The reference tracer implements it; benchmark case B14 tests it. Why: returned money is recovered, not laundered, and tracing the victim's own account would pull unrelated activity into the trace.

## D21 Hop semantics follow the reference tracer — CONFIRMED (7 Dec 2026)
An account's hop is set when it is activated and lowered when a later traced edge reaches it from a lower-hop account. The lowered value is not passed downstream. 04_ALGORITHMS §2.4 used to say "the smallest number of transfers", which the oracle does not compute. The doc was reworded to match the oracle.

## D22 Ground-truth label is never part of a "raw record" — CONFIRMED (7 Dec 2026)
FR7 and `GET /transactions/{tx_id}` promise "all original fields". The original CSV contains `Is Laundering`, so that column is excluded everywhere investigator-facing (FR14, CLAUDE.md rule 5).

## D23 `data_version` excludes the build time — CONFIRMED (7 Dec 2026)
`build_manifest` still stores the build time, but `data_version` hashes every other entry (raw-file SHA-256s, row counts, pipeline version). Why: NFR4. Identical raw data must give the same `data_version` on every laptop and every rebuild.

## D24 Patterns use the SOURCE and TRACED edges only — CONFIRMED (7 Dec 2026)
"Trace edges with a* > 0" could have included exit edges. Benchmark B13 shows they must be excluded (A pays 3 accounts within 24 h, 2 traced, no FAN_OUT expected).

## D25 Time order in patterns — CONFIRMED (7 Dec 2026)
"Time-respecting" in CYCLE and SPLIT_MERGE uses the tracing order `(ts_min, tx_id)`. SPLIT_MERGE's greedy "earliest first" orders candidate paths by the position of their first edge, then of their next edges. A CYCLE's canonical rotation starts at the sender of its earliest edge.

## D26 RAPID_PASS_THROUGH definition — CONFIRMED (7 Dec 2026)
With `t1` = the account's first attributed receipt: flagged if the attributed amount sent in `[t1, t1 + 24 h]` (inclusive) is ≥ 80% of the attributed amount received in the same interval.

## D27 Benchmark adapter and conservation tolerance — CONFIRMED (7 Dec 2026)
The benchmark files keep the reference tracer's format (string IDs, minutes, `min_amount`, flat pattern shape). The test adapter translates them (06 §1.1). Conservation uses a relative tolerance `1e-6 × a0` on real data and the oracle's absolute `1e-6` in benchmark tests.

## D28 Unresolved money is credited to the receiver — CONFIRMED (7 Dec 2026), deliberate change from Stage I
Stage I Alg. 9.3 line 11 credited the receiver with `a* + (a − a* − u)`, leaving out the unresolved part `u`. The spec and the reference tracer credit `a − a*`, which includes `u`, as non-victim money. Why: the receiver really received `a`. Leaving `u` out makes its ledger too small, so when it sends the money on, the same missing amount is flagged as a shortfall again (double counting of the shortfall).

## D29 NetworkX MultiDiGraph for patterns — CONFIRMED (7 Dec 2026)
04 §2.5 said `DiGraph`, which merges parallel transfers between the same two accounts and loses their transaction IDs. Stage I §9.4 already specified a MultiDiGraph. The spec now uses `MultiDiGraph` with key = `tx_id`.

## D30 Risk features use strictly earlier minutes — CONFIRMED (7 Dec 2026), change from Stage I
Stage I §9.3 allowed transactions with timestamp `≤ t`. Features now use only `ts_min < t`. Same-minute transactions are excluded because their order within a minute is unknown. This is the safe side of the no-future-information rule.

## D31 Parameter bounds live in the API layers — CONFIRMED (7 Dec 2026)
The bounds in 02 §7 (window 1–720 h, hop 1–10, max_accounts 10–1000) are enforced by the backend and the analytics API. The engine accepts any positive values, so benchmark cases such as B13 (`max_accounts = 3`) run on the production engine.

## D32 Extra tests and checks taken from the Stage I report — CONFIRMED (7 Dec 2026)
- **B15**: fan-in 5→1 (Stage I TC7). Built as a chain so that no SPLIT_MERGE or FAN_OUT appears; only FAN_IN at D.
- **TC6** added to M5 (ordinary large or new-payee payments are not automatically ranked high). The pass threshold (fewer than half in the top 1%) is the spec's choice and can be changed.
- **Per-account check** "attributed sent ≤ attributed received" (Stage I §9.5.2) added to the benchmark tests.
- **Backend validation of analytics responses** (Stage I §5.5) added to M6 (02 §7).

## D33 Repository and workflow — CONFIRMED (7 Dec 2026)
- Commit locally after each working step; push to GitHub automatically at the end of each milestone, and only after all tests pass.
- No `docker-compose.yml`. MySQL comes from Homebrew (macOS) or apt (WSL2/Ubuntu).
- `results/` is committed, including `seed_answer_key.json` (the repo is private).
- `seed/make_cases.py` is renamed `seed/make_seed_cases.py`, to avoid confusion with `benchmark/reference/make_cases.py`.
- Make targets `setup`, `test`, `test-backend`, `test-frontend`, `train`, `seed` and `benchmark-keys` are added to the CLAUDE.md command list.
- The Stage I report is committed as `docs/reference/stage1_report.pdf`.
- Supported platforms: macOS (primary) and Windows via WSL2 (Ubuntu), following the Linux steps. The README covers both; the Makefile is kept.

## D34 Spring Boot version — CONFIRMED (7 Dec 2026)
Spring Boot 3.5.16 chosen to match Stage I and for wider tutorial/library compatibility; it is past free OSS support, which is acceptable for a local academic demo, and this is noted in the README.

## D35 Toolchain pins (M0) — DECIDED (7 Dec 2026)
Python 3.11.18; Java 21 LTS (OpenJDK 21.0.13); Maven 3.9.11 via the Maven wrapper; Node 26 LTS (26.14.0); MySQL 8.4 LTS on macOS (Ubuntu 24.04's apt package is MySQL 8.0, which is also MySQL 8 and is accepted for WSL2 teammates). Exact library versions are pinned in `analytics/pyproject.toml` + `analytics/requirements.lock`, `backend/pom.xml` and `frontend/package.json` + `package-lock.json`, and listed in the README. The Makefile selects these tools explicitly, so a different default in a developer's shell (conda Python, another JDK, an nvm Node) is not used by accident. Backend Java package: `edu.vpkbiet.fraudtrace`. The frontend keeps the Vite template's linter (oxlint).

## D36 Data pipeline details found while building M1 — DECIDED (7 Dec 2026)
- **All 12 facts of 03_DATA §2 were confirmed** on the real files (verify.py, 7 Dec 2026); no design change was needed.
- **Bank IDs in the accounts file have no leading zeros** ('10' for the transactions' '010'). The accounts join compares banks with leading zeros stripped. Checked: 58 numeric banks appear in the transactions under two zero-padded spellings (e.g. '010' and '0010'), but no account number ever appears under two spellings of the same bank. So R1's text key gives exactly the same 515,088 accounts as a zero-stripped key, and R1 stands unchanged.
- 8 account numbers occur under two *different* banks, with different bank names and entities. They are different accounts, which is why R1 includes the bank.
- `accounts` holds the 515,088 accounts that appear in transactions; the other 3,493 accounts in the file never transact and are left out.
- A pattern row that matches no transaction, or several (possible only for exact duplicates), is never guessed. It is counted in `build_manifest` and left out of `attempt_transactions`, and verify.py fails (R3). On the real data all 3,209 rows match exactly once.
- Exact duplicates are counted on the raw text of all 11 columns (extra copies = rows − distinct rows): 9 extra copies in 9 groups.
- Tolerances for the approximate (~) facts: counts ±10%, shares ±2 percentage points (±5 for the "~60%" share on 11–18 Sep), attempt durations ±0.2 days. "Normal traffic stops" = the busiest day after 10 Sep has < 1% of the median daily normal rows on 1–10 Sep.
- The attempt start is the earliest transaction by `(ts_min, tx_id)`. Rows inside some blocks (e.g. STACK) are not in time order, and a test checks this on the real file.

## D37 Tracing engine details (M2) — DECIDED (7 Dec 2026)
- **Structure:** the engine (`tracing/engine.py`) applies the 04 §2.4 rules to events from an *event source*. Production uses the event heap (`tracing/events.py`); the equivalence test plugs in a full scan of the window (`tests/full_scan.py`). All database access is in `tracing/store.py`.
- **Exact agreement with the oracle:** `allocation.py` mirrors `ref_tracer.py` step by step, including its tolerances (`AMOUNT_EPS = 1e-12`, `LOT_DUST_EPS = 1e-9`, in config.py). All 16 case files × 3 methods match the answer keys; no key was edited.
- **Opening balance sums** use `math.fsum` (exactly rounded), so the value does not depend on the order in which DuckDB returns rows (NFR4).
- **HIGH_ACTIVITY_ACCOUNT** = more than 200 non-self transactions of the account between the source time and the window end.
- **Flags:** UNEXPLAINED_SHORTFALL (per transfer), HOP_LIMIT_REACHED and SIZE_CAP_REACHED (per account), OPENING_BALANCE_ESTIMATED (every account in ESTIMATED mode), HIGH_ACTIVITY_ACCOUNT.
- **Evidence completeness:** "Opening balances known" = NO if any UNEXPLAINED_SHORTFALL (Stage I TC13: missing history lowers completeness), else ESTIMATED (ESTIMATED mode) or ASSUMED_ZERO (ZERO mode). "All suspected funds followed" = NO if any money left at the hop limit, threshold or size cap (money returned to the victim counts as followed). "Risk scores available" = NOT_AVAILABLE until M5. The score counts YES and ESTIMATED, as in the 02 §6 example.
- **Equivalence-test sources:** most money in this data stays within 1–2 accounts for 24 h, so a purely random source rarely tests anything. The 20 random sources (fixed seed) are therefore drawn from three groups: 8 transactions whose receiver passes money on within 24 h, 8 attempt starts, and 4 transactions into the 10 busiest sending hubs (before 11 Sep). A guard test requires at least 8 of the 20 to reach ≥ 3 accounts. Two extra attempt starts are also checked with the default 120 h window.

## D38 Simulated victim payment for an attempt — DECIDED (7 Dec 2026), revised the same day (closes O-C.1 and O-D); look-back amended by D46
A **simulation assumption** (the data has no victims); the evaluation and the report must call it that. Used by the seed cases (M6) and E2/E3 (M10); **the engine does not change**. Implemented in `data/victim_payment.py`; it reads ground truth, so the engine and the investigator API never call it.
- entry account = the sender of the attempt's earliest transaction (*start*, by `(ts_min, tx_id)`);
- look-back = non-self payments into the entry account from `start − 120 h` up to, strictly before, the start's position;
- (1) `inflow_ge_first`: the latest look-back payment with `amount_usd` ≥ the start's `amount_usd`; (2) `inflow_largest`: otherwise the largest look-back payment (ties: the latest); (3) `fallback_start`: otherwise the start itself.
- The rule used is stored for every case. E2/E3 report counts per rule and per typology (06 §2).

Why: the first rule ("source = the attempt's earliest transaction") made the fan-out account the victim in FAN-OUT attempts (O-C.1). Its replacement ("the latest inflow, any size", O-D) often picked a payment too small to fund the attempt: median 10.5% of what the entry account then sent into the attempt. The amount condition prefers an inflow that could have funded the first attempt transfer; the 120 h look-back matches the default trace window.

Counts on HI-Small (before D46; current counts in D46):

| Typology | inflow_ge_first | inflow_largest | fallback_start | total |
|---|---|---|---|---|
| BIPARTITE | 30 | 9 | 10 | 49 |
| CYCLE | 25 | 11 | 18 | 54 |
| FAN-IN | 14 | 16 | 10 | 40 |
| FAN-OUT | 19 | 19 | 10 | 48 |
| GATHER-SCATTER | 18 | 21 | 12 | 51 |
| RANDOM | 19 | 14 | 8 | 41 |
| SCATTER-GATHER | 18 | 14 | 12 | 44 |
| STACK | 23 | 12 | 8 | 43 |
| All | 166 | 116 | 88 | 370 |

Effect on the 38 FAN-OUT attempts that are inflow-based under either rule (attempt transactions that appear as TRACED edges, default parameters; "latest inflow" → this rule): PROPORTIONAL 69/250 → 67/250, SUSPECTED_FIRST 30/250 → 41/250. Split by the new rule: `inflow_ge_first` (19 attempts) PROP 49/86 → 47/86, SF 16/86 → 27/86; `inflow_largest` (19) PROP 20/164 → 20/164, SF 14/164 → 14/164. So the rule helps where a large enough inflow exists. For the `inflow_largest` attempts, no payment in the 120 h before the start is as large as the first attempt transfer: the money they fan out is not visible as an inflow in the data (it shows as UNEXPLAINED_SHORTFALL), and no choice of source can trace it. E2 must report this per rule.

## D39 UNEXPLAINED_SHORTFALL message — DECIDED (7 Dec 2026), closes O-C.2
Early-September traces nearly always show this flag because the dataset starts on 1 Sep 2022. The flag and the algorithm stay as they are. Its message now says why: "Account sent X USD more than its known balance. Its balance before 1 Sep 2022 is not in the dataset, so money it held earlier cannot be seen." The standard assumptions list of every trace now includes: "Balances before 1 Sep 2022 are not in the dataset: money an account held before then cannot be seen. A transfer larger than the known balance is recorded as unresolved and flagged UNEXPLAINED_SHORTFALL."

## D40 Pattern detection and sensitivity details (M3) — DECIDED (7 Dec 2026)
04 §3 leaves a few details open. Chosen, with the reason:
- **FAN_OUT / FAN_IN** are reported once per account (not once per window), listing every transfer that lies in some 24 h window with ≥ 3 distinct counterparties. Why: one lead per account is what the investigator needs; the window count would only repeat it.
- **CYCLE**: the search starts from each transfer as the cycle's earliest transfer, so each closed path is found once and already in its canonical rotation (D25). If the same ring of accounts closes again later, it is counted in `details.occurrences` instead of being reported again. Why: avoids repeated leads for one ring.
- **SPLIT_MERGE** routes are 2..`hop_limit` transfers long (the trace's hop limit, default 6). A direct transfer s→m is not a route, which is why B15 has no SPLIT_MERGE.
- **Search cap** of 10,000 paths applies to each start of a CYCLE or SPLIT_MERGE search; when it is hit, the flag `PATTERN_SEARCH_TRUNCATED` names the start account.
- **RAPID_PASS_THROUGH** uses only SOURCE/TRACED edges, as all patterns do (D24).
- **Order** of the pattern list: FAN_OUT, FAN_IN, CYCLE, SPLIT_MERGE, RAPID_PASS_THROUGH, then by first transfer (deterministic JSON, NFR4).
- **Sensitivity** response: `{proportional, fifo, suspected_first, ranges}` (02 §4). An account that a method does not reach holds 0 under that method. Ties within the conservation tolerance list every method.
- **NetworkX** `MultiDiGraph` (key = tx_id, D29) holds the traced edges; the searches are short explicit depth-first loops, so a student can explain them line by line.
- **`summary.runtime_ms`** now covers the whole trace including pattern detection.
- **Performance check:** 198 real traces (66 sources × 3 methods) take at most 120 ms each including patterns. A synthetic dense graph of 300 accounts and 3,000 edges takes 4.8 s and gives about 62,000 SPLIT_MERGE leads; real traces are far sparser.

## D41 Analytics API details (M4) — DECIDED (7 Dec 2026)
- **App factory** (`create_app`, run with `uvicorn --factory`, bound to 127.0.0.1:8001): tests pass their own key and database, e.g. an in-memory benchmark case, so most API tests need no `make data`.
- **Internal key:** a FastAPI dependency on every route, compared with `hmac.compare_digest` (constant time). The service refuses to start if `ANALYTICS_INTERNAL_KEY` is missing, a placeholder such as `change-me`, or shorter than 16 characters. No `/docs`, `/redoc` or `/openapi.json` pages are served; the contract is the committed `docs/openapi-analytics.json`.
- **Errors** use the backend's shape `{timestamp, status, error, message, path}` (02 §5), so Spring Boot can pass them on. Self-transfer sources raise their own exception (`SelfTransferSource`, 422) instead of a plain `ValueError`, so an internal validation bug can never be reported as a user error.
- **Bounds** (02 §7, D31) on `/trace` and `/trace/sensitivity`; unknown fields are rejected (422), and `/trace/sensitivity` rejects a `method`.
- **DuckDB:** one read-only connection (4 GB cap); each request gets its own cursor, because one connection must not be used by two threads at once.
- **Label safety:** the lookup queries list their columns explicitly and never select `is_laundering` or read the attempt tables. The leak test checks every key of every response (benchmark and real laundering transactions, errors included) and every schema in the OpenAPI components.
- **Transaction search:** `bank` and `account` match either side of a transfer; given together they must match the same side. Results are sorted by `(ts, tx_id)`, with `limit` 1–200 (default 50) and `offset`.
- **Account summary:** counts and USD totals from the non-self edge tables; self-transfers are counted separately.
- **Latency** (`make latency`, `results/m4_trace_latency.json`): 100 fixed sources (50 simulated victim payments, 50 random transactions), default parameters, in-process through the FastAPI app. On the MacBook Air M4 (16 GB): p50 7.8 ms, p95 28.4 ms, max 39.9 ms (NFR1 target p95 ≤ 5 s); sensitivity p95 61.9 ms. Most traces are small (median 2 accounts, max 12 in this sample); the largest trace seen so far (38 accounts, 130 edges) takes about 160 ms. E5 (M10) repeats this on an 8 GB teammate laptop.

## D42 Risk model details (M5) — DECIDED (8 Dec 2026)
- **Only non-self transactions** are trained on, scored and used as feature history (user decision). A self-transfer has no score; the API shows `NOT_SCORED_SELF_TRANSFER` / "not scored: self-transfer". Tracing ignores self-transfers anyway (R7).
- **Features** are one DuckDB query (`risk/features.py`): each account's stream of in/out payments, window frames `RANGE … AND 1 PRECEDING` on `ts_min` (strictly earlier minutes, D30). `minutes_since_sender_last_inflow`, `amount_vs_sender_mean` (< 3 earlier payments) and `sender_passthrough_ratio_24h` (no inflow in 24 h) are null when undefined; XGBoost handles nulls, logistic regression uses median imputation plus a "was missing" flag and a log scale for heavy-tailed counts. `sender_account_age_min` is 0 for a sender's first transaction. Build about 10 s, peak process memory about 3.7 GB (DuckDB capped at 3 GB).
- **Models:** XGBoost grid `max_depth` {4, 6, 8} × `learning_rate` {0.05, 0.1} × `min_child_weight` {1, 10}, up to 2,000 trees, early stopping after 50 rounds on validation PR-AUC, `scale_pos_weight` = negatives/positives, seed 2026, 4 threads; the best candidate is chosen by validation PR-AUC. Variant B is deployed. The saved model keeps **only the trees up to the best iteration**: the first run saved all trees, and SHAP additivity failed by about 1.2 in log-odds (the margin used 89 trees, SHAP and the score used 39); fixed before anything was committed.
- **Rule baseline** gives 0/1 scores; top-k ties are broken by tx_id.
- **Leakage guard:** `make train` stops before storing anything if any model's test PR-AUC is above 0.9. Not triggered: the highest is 0.366.
- **Results** (`results/risk_metrics.json`, `results/risk_metrics.md`):

| Model (test 9–10 Sep) | PR-AUC | ROC-AUC | Precision top 1% | Recall top 1% | Precision@100 day 9 / 10 |
|---|---|---|---|---|---|
| Rule baseline (new payee AND amount > 3x mean) | 0.008 | 0.555 | 0.050 | 0.441 | 0.35 / 0.35 |
| Logistic regression (B features) | 0.018 | 0.937 | 0.019 | 0.170 | 0.04 / 0.01 |
| XGBoost A (with payment format) | 0.366 | 0.975 | 0.076 | 0.676 | 0.87 / 0.81 |
| XGBoost B (no payment format, DEPLOYED) | 0.346 | 0.956 | 0.074 | 0.653 | 0.86 / 0.77 |

  The A–B gap is small (PR-AUC 0.366 vs 0.346): without the payment format, the other features recover most of the signal. Logistic regression ranks well overall (ROC-AUC 0.937) but poorly at the top (PR-AUC 0.018). The rule flags a small set with recall 0.44.
- **TC6:** 1708 of 52,082 ordinary large or new-payee payments from established senders are in the top 1% (3.3%): pass.
- **Global SHAP** (variant B, 20,000 random test transactions): is_new_payee is by far the strongest feature, then log_amount_usd. No plot yet: matplotlib is not a project dependency; E4 (M10) decides how to draw it.
- **Score periods** shown with every explanation: 1–6 Sep TRAINING_PERIOD (seen in training), 7–8 VALIDATION_PERIOD, 9–10 TEST_PERIOD, 11–18 OUTSIDE_VALIDATED_PERIOD.
- **Reasons** cite only the scored transaction's own tx_id.
- **Training time** on the MacBook Air M4: features 10.3 s, XGBoost A grid 178.2 s, B grid 234.9 s, logistic regression 3.7 s, scoring 1.2 s; total 432.4 s. Training is deterministic: two runs gave identical metrics.
- **Model file** in `data/models/` (git-ignored, recreated by `make train`); `model_version` = `risk-B-` + the first 12 hex digits of the file's SHA-256. `make train` writes to DuckDB, so the analytics API must be stopped while it runs.

## D43 sender_account_age_min kept; B2 not deployed — DECIDED (8 Dec 2026)
`sender_account_age_min` measures the time since the sender's first transaction **in the dataset** (which starts on 1 Sep 2022), not the account's real age, and produced confusing reasons ("first seen 7.5 days earlier"). User rule: retrain variant B without it ("B2"); deploy B2 if its test PR-AUC is within 0.03 of B's, otherwise keep B and reword the reason.
Result (test 9–10 Sep, same grid and split): B PR-AUC 0.346, ROC-AUC 0.956, recall top 1% 0.653, precision@100 0.86/0.77; B2 PR-AUC 0.133, ROC-AUC 0.964, recall top 1% 0.526, precision@100 0.42/0.51. The PR-AUC gap is 0.213 (> 0.03), so **B stays deployed** (`risk-B-11c2b2d73046`, unchanged: training is deterministic).
The reason now reads "The sender's first transaction in this dataset was X earlier" (X in minutes, hours or days), or "This is the sender's first transaction in this dataset."
For E4: much of B's ranking power comes from "how long since the account first appeared in the data". Like the ACH share (D14), this is probably an artefact of how the simulator creates laundering accounts, not something a real bank would see the same way; E4 must say so. `make train` now trains B2 as a comparison model and keeps its results in `results/risk_metrics.*`. matplotlib 3.11.2 was added to the analytics dependencies for the M10 charts.

## D44 Backend details (M6) — DECIDED (8 Dec 2026)
- **MySQL on port 3307.** This Mac already runs another MySQL (9.7, Oracle installer, `/usr/local/mysql`) on 3306, so the Homebrew `mysql@8.4` uses port 3307 and its own socket (`/opt/homebrew/etc/my.cnf`; README). `MYSQL_URL`/`MYSQL_TEST_URL` in `.env` carry the port. `make db-setup` (`scripts/setup_mysql.sh`) creates `fraudtrace`, `fraudtrace_test` and the app user; the password goes to mysql on stdin, never on a command line.
- **Backend tests use a real MySQL test database** (`fraudtrace_test`, Flyway clean + migrate when a test context starts, refused unless the database name ends in `_test`), not Testcontainers (needs Docker) or H2 (not real MySQL). Allowed by 06 §1.3. Test secrets are fixed test-only values in `application-test.yml`.
- **Schema:** MySQL ignores inline `REFERENCES` on a column, so V1 writes every foreign key as a `FOREIGN KEY` constraint.
- **Append-only** notes, decisions, trace runs and audit rows: no update/delete endpoint and `@Immutable` entities. MySQL triggers were tried but need SUPER while binary logging is on; we do not weaken the server for this.
- **Audit actions added** to the list in 02 §3: `CASE_UPDATE` (PATCH case), `TRACE_SENSITIVITY` (one row for a 3-method run), `USER_UPDATE`, `USER_ENABLE`. One request = one action = one row (TC17). Failed analytics calls are audited with `success = false`.
- **TC17 until M8:** "open → trace → note → report" is tested as "open → trace → note → decision" (4 rows); M8 adds `REPORT_GENERATE` to the same test.
- **Security details:** the role and the active flag are read from MySQL on every request, so a disabled user is locked out at once; an admin cannot disable or demote themselves; login answers one message for every failure and compares against a dummy hash for unknown users (no username probing by timing); login ignores any Bearer header (a stale token in the browser must not block login).
- **Analytics client:** HTTP/1.1 only. The JDK HTTP client otherwise attempts an `h2c` upgrade and uvicorn then loses the request body; found by the real-service smoke test (WireMock accepts both). Every response is checked against 02 §6 and also refused if it contains any ground-truth-looking field (`*laundering*`, `*attempt*`, `*typology*`). Requests send only the parameters the user set; the engine fills its defaults and the resolved values are stored.
- **Seed cases** are created through an ADMIN-only endpoint `POST /api/admin/seed-cases` (the "seed endpoint" of 03 §7) that takes only `{sourceTxId, complaintSummary}` and reuses the normal case creation (validation, risk score, audit `CASE_CREATE`). Existing simulated cases are skipped, so `make seed` can be re-run.
- `PATCH /cases/{id}`: a missing field is unchanged, `"assignedTo": null` unassigns; unknown fields are rejected (and request JSON with unknown fields is rejected everywhere).

## D45 Seed case selection (M6) — DECIDED (8 Dec 2026)
- 30 positives, quota per typology: FAN-OUT 5, SCATTER-GATHER 5, GATHER-SCATTER 4, STACK 4, CYCLE 4, FAN-IN 3, BIPARTITE 3, RANDOM 2 (03 §7's preferred typologies first; every typology present). Within a typology, rule order `inflow_ge_first` → `inflow_largest` → `fallback_start`, seeded random order within a rule (seed 2026). Result: all 30 are `inflow_ge_first`.
- 10 negative controls: non-self, `is_laundering = 0`, neither account appears in any attempt, USD amount within ±20% and time within ±24 h of a positive (round robin over shuffled positives).
- All 40 get the same neutral complaint sentence and are shuffled before creation, so case numbers reveal nothing. Answer key (kind, attempt, typology, D38 rule, entry account) only in `results/seed_answer_key.json`.

## D46 Simulated victims are ordinary accounts — DECIDED (8 Dec 2026), closes O-E, amends D38
Found in M6 (O-E): the D38 "victim" was often an account of another attempt (14 of 30 seed positives, 86 of 282 inflow-based victim payments), because the IBM mule accounts pay each other. Money sent back to such a "victim" ended the trace at hop 1 as `EXIT_RETURNED_TO_VICTIM` (D20). User decision: the look-back keeps only payments that are **not laundering-labelled** and whose **sender belongs to no attempt** (sends or receives no attempt transaction). The same 3-step order applies to those candidates; with none, `fallback_start`. Used for the seed cases and for E2/E3.
New counts on HI-Small:

| Typology | inflow_ge_first | inflow_largest | fallback_start | total |
|---|---|---|---|---|
| BIPARTITE | 22 | 13 | 14 | 49 |
| CYCLE | 19 | 12 | 23 | 54 |
| FAN-IN | 11 | 19 | 10 | 40 |
| FAN-OUT | 12 | 25 | 11 | 48 |
| GATHER-SCATTER | 7 | 29 | 15 | 51 |
| RANDOM | 14 | 19 | 8 | 41 |
| SCATTER-GATHER | 12 | 17 | 15 | 44 |
| STACK | 16 | 17 | 10 | 43 |
| All | 113 | 151 | 106 | 370 |

Seed (re-made; the 30 positives are still all `inflow_ge_first`): positives whose hop-1 account sends money back to the victim, at default parameters: 12/30 before → **0/30** now; 2/30 traces still stay at one account (the receiver keeps the money in the window). The FAN-OUT effect numbers in D38 were measured under the old rule; E2 re-measures under this one.

## D47 Frontend details (M7) — DECIDED (8 Dec 2026)
- **Graph:** cytoscape-dagre, left to right by hop. Node size ~ √(held attributed USD); edge width ~ √(attributed USD); edge colour = risk band of the transaction (display bands low < 0.3, medium 0.3–0.7, high > 0.7, grey = no score); exits are dashed and aggregated per (account, exit type) into one marker; money returned to the victim is a dashed violet edge back to the victim node. Above 300 nodes the 150 accounts with the most attributed money stay visible and the rest are grouped under their nearest visible ancestor ("+N smaller branches", click to expand); the grouped edges keep the money totals. The legend is always shown. Values in `frontend/src/config.ts`.
- **Selected item** loads the original record through `GET /api/transactions/{id}` (both currencies, format) and shows observed = attributed + unattributed + unresolved as a stacked bar.
- **Risk:** loaded per run (`POST /api/traces/{id}/risk`); used only for colours and the Risk tab. With no model or no score the UI says NOT AVAILABLE, never 0.
- **Queue date filter not built:** `GET /api/cases` (02 §5, M6) has no date parameter; the queue sorts by date instead. Add it with the backend if the examiners ask.
- **Message tab deferred** to M11 (O1 is optional); the evidence checklist already shows "Victim-supplied message: NOT AVAILABLE".
- **Generate report** button is shown but disabled until M8; the Reports page (S5) is a placeholder.
- **Playwright smoke test** written now (the user asked for it in M7; 07_ROADMAP lists it under M9). It runs against the real stack and writes one note and one decision to the first case in the queue each run (notes are append-only); `make seed` on a fresh database gives clean demo data.
- **Wording guard:** a Vitest test scans every UI source file for guilt words and label field names.
- The JWT is kept in `sessionStorage` (cleared when the tab closes); a 401 sends the user back to the login page.

## D47a Case workspace fixes after review (8 Dec 2026)
- Parallel transfers between the same two accounts are one graph edge, labelled "12 transfers · 3.1k" (count · attributed total); width = total, colour = highest risk band among them. Clicking it lists the transfers in Selected item, in time order. A single transfer keeps the id `tx:<id>` so the timeline and Risk tab can select one transfer of a merged edge.
- "Where the money is now" box above the graph: reported amount, accounts still holding attributed funds (largest first, with hop), then exits and returned-to-victim when non-zero.
- The decision form's "Based on trace run" follows the run on screen until the user picks another one (it used to keep the run from when the page opened).
- Header: "Risk score 0.08" or "Risk score NOT AVAILABLE"; reported amount in its own currency plus USD ("30,684.40 EUR (≈ 35,955.47 USD)"), taken from the transaction record.
- Trace runs list shows the latest 5 (plus the run on screen) with "Show all".
- The graph fits itself after every layout and whenever its box changes size; it is as tall as the window allows (min 460 px).

## D48 Report PDF details (M8) — DECIDED (8 Dec 2026)
- **Two hashes.** A file cannot contain its own SHA-256, so: the **report SHA-256** (of the PDF bytes) is stored in `reports.sha256`, shown in the Reports list, written to the `REPORT_GENERATE` audit row, sent as `X-Report-SHA256`, and **re-checked on every download** (a changed file → 409). The PDF header instead prints the **trace result SHA-256** (of the stored `result_json`), which ties the report to the exact evidence, and says where the report hash is kept.
- **Reviewed** = the case had at least one decision when the report was generated. Otherwise a NOT REVIEWED banner on page 1 and in every page footer.
- **Message evidence** is always NOT AVAILABLE for now (O1 not built); the checker version says "not used".
- **Sensitivity section** appears when the case has runs of all three methods with exactly the same parameters as the chosen run (latest of each); otherwise a sentence says how to add one.
- **Diagram:** drawn with OpenPDF vector commands (no image library): one column per hop, the 30 largest accounts (at most 10 per hop), circle area ~ held, line width ~ attributed. All accounts and transfers are still in the tables. Exits are not drawn.
- **Analytics down:** the report is still made from the stored trace; the original currency record and the risk scores say NOT AVAILABLE with the reason.
- **Storage:** `data/reports/` (git-ignored; `fraudtrace.reports.dir`, env `REPORTS_DIR`); `file_path` holds the file name only. A refused or failed generation writes one `REPORT_GENERATE` row with `success = false` and leaves no file.
- **Lists:** `GET /api/cases/{id}/reports` (case workspace) and `GET /api/reports` (S5, newest first) were added to 02 §5. Downloads are not audited (only generation is, as 02 §3 lists).
- Built-in Helvetica only (Windows-1252): other symbols are written out ("−" → "-", "≈" → "approx.") or shown as "?".
- A4 landscape so the transaction table (10 columns) stays readable. Measured: 112 ms for the largest seed trace (45 accounts, 272 transfers incl. exits); 492 ms for a synthetic 1000-account / 5000-transfer trace (NFR3 ≤ 5 s; `ReportPdfTest`).

## D49 Demo and end-to-end isolation (M9) — DECIDED (9 Dec 2026)
- **The e2e test never touches the demo database.** Playwright starts its own backend with the Spring profile `e2e` (`make run-backend-e2e`: port 8081, database `fraudtrace_test`, reports in `backend/target/e2e-reports`). `E2eDatabaseConfig` (only in that profile) runs Flyway clean + migrate at start and refuses any database whose name does not end in `_test`. A second Vite on 5174 forwards `/api` to 8081 (`FRAUDTRACE_BACKEND_URL`). Only the read-only analytics service is shared. Checked: demo row counts were identical before and after a run.
- **`make demo-reset`** asks the user to type `RESET`, then deletes every row from decisions, notes, message_evidence, reports, trace_runs, cases and audit_log (users are kept), resets their AUTO_INCREMENT, deletes the report PDFs and re-runs `make seed`. The seed is deterministic, so the same case numbers (FT-2026-0001…0040) and ids come back. Clearing the audit log is acceptable here because this is demo data; the app itself still never deletes audit rows.
- **`make start` / `make stop`**: start MySQL (Homebrew service), analytics, backend and frontend in that order, waiting for each health check; logs in `logs/` (git-ignored). Stop ends whatever listens on 5173/8080/8001 and leaves MySQL running.
- **Queue date filter** (05_UI S2, missing since M7): `GET /api/cases?from=&to=` on the day the case was opened (UTC, both ends inclusive).
- **Demo cases** (docs/DEMO_SCRIPT.md): FT-2026-0037 (fan-out + rapid pass-through, main), FT-2026-0015 (split-merge), FT-2026-0007 (negative control).

## D50 Evaluation details (M10) — DECIDED (9 Dec 2026)
- **Code:** `analytics/fraudtrace/eval/` (E1–E5, `make eval`; `make reproduce` = data + train + eval). Evaluation code reads ground truth; nothing in it is imported by the engine or the API. Results: `results/`; narrative: `docs/RESULTS.md`.
- **E1** reuses the M2 gate's comparison code (`analytics/tests/test_benchmark.py`), so "exact match" means exactly what the gate tests.
- **E2 ground truth:** the attempt's own non-self transactions reachable from the entry account at the source position (the first transfer at or after it, later ones strictly after the sender received money), no window, hop limit or amounts. Self-transfers (11 attempt transactions) are left out: they move no money (R7). Accounts = the receivers reached plus the entry account; in `fallback_start` the entry account is the victim and is not counted (the engine never makes the victim a node, D20). Recall counts SOURCE and TRACED edges; laundering and attributed share use TRACED edges only (attributed share: this attempt's own transactions). Means are per attempt (macro); the pooled figure is also reported.
- **Naive BFS:** level-by-level earliest arrival (Bellman-Ford) in DuckDB over the window's `out_edges`; accounts at the hop limit do not forward, as in the engine. No amounts, threshold or cap.
- **Miss reasons** (new table, not in 06): after the window, exit by bucket, sender never reached, sent before the sender received victim money, or no victim money left under the method.
- **E3 ceiling** (new column): the detector on the source + the attempt's reachable transactions (minus money returned to the victim). Finding: FAN-IN, STACK and GATHER-SCATTER have a 0 % ceiling from one victim payment; HI-Small encodes STACK as disjoint parallel chains, so the 04 §3 mapping STACK → SPLIT_MERGE cannot be observed. The mapping is kept as specified; RESULTS reports this. E3's 10 negative controls come from the seed's own deterministic selection (`select_negatives`), so `make eval` does not need `make seed`.
- **E4** does no tuning: B is the saved model; A, B2 and logistic regression are re-fitted with the grid point `make train` chose on validation (risk_metrics.json), and `make eval` stops if any test PR-AUC differs from `make train`'s. SHAP for A uses XGBoost's `pred_contribs` (TreeSHAP).
- **E5** report time = a JUnit benchmark (`ReportTimingBenchmark`, skipped in `make test`) that renders the PDFs of the 100 real traces from inputs the Python side collected through the API; the DuckDB build is timed on a scratch copy under `data/eval/` and must give the same data version.
- **Defaults unchanged.** The sweep shows a small in-sample gain for 168 h (O-F).

## D51 Defaults kept after the E2 sweep — DECIDED (9 Dec 2026), closes O-F
Team decision: keep window 120 h and hop limit 6 (D8). The sweep (168 h: edge recall 0.575 vs 0.551) is reported in RESULTS.md as a **sensitivity check, not a tuning step**: choosing the best cell would fit the defaults to the same 370 attempts they are evaluated on. Likewise, rule changes suggested by E3 (STACK mapping, rapid pass-through noise) go to "future work" in RESULTS.md and are not applied to the code, because that would be tuning on evaluation data.

## D52 Scam-message checker (optional O1) — DECIDED (9 Dec 2026)
- **Finding before building the UI:** the 04 §5 model (TF-IDF 1–2 grams + logistic regression on the UCI SMS Spam Collection) does well on its own test split (PR-AUC 0.973) but does not separate Indian bank messages: a KYC-threat scam with a link scored 0.63, a genuine HDFC OTP alert 0.66 and an SBI credit alert 0.68. The regex cues did separate them. Tuning the model on those messages would be tuning on the check set, so it was not done.
- **Team decision:**
  - TC2/TC3 are amended (06 §1.2): TC2 = the scam raises its cues (and its band is not LIKELY_GENUINE); TC3 = genuine alerts raise no cue. The score is not required to separate them; E6 reports this with numbers as a known limitation.
  - Display order in the UI Message tab and report section 9: (1) scam cues, (2) identifiers, (3) the score last, titled "Spam-likelihood (model trained on UCI SMS spam data; not calibrated for Indian bank messages)". Score and cues stay separate, as designed.
  - **Identifier extraction** (new): URLs, phone numbers, UPI IDs and account-number-like strings, listed as "Identifiers mentioned in the message" in the API, UI and report. They are never matched against traces automatically; that is a human step (TC15).
  - An Indian scam-SMS dataset goes under future work.
- **Implementation choices:**
  - Exact duplicate texts (403) are removed before the stratified 80/20 split (seed 2026), so the same SMS is never in both training and test.
  - Fixed settings, chosen before any result: min_df 2, balanced class weights.
  - Bands: LIKELY_SCAM ≥ 0.7, LIKELY_GENUINE ≤ 0.3, otherwise UNCLEAR.
  - Field names: the band is `score_band` (04 §5 said `label`), the cue text is `description` and the caption is `score_title`, because "label" means ground truth here and the leak tests (rule 5) forbid it in any response, class or column.
  - `make train-message` downloads the zip from the UCI archive (SHA-256 checked) into `data/raw/sms/` and writes `data/models/message_checker.joblib`. The checker version is a hash of that file.
  - `/message/analyze` returns 503 if the model is missing. It takes only `text` (unknown fields → 422) and uses no database.
- **Backend:**
  - Flyway V2 adds `score_band` and `analysis_json` to `message_evidence`; there is no transaction column.
  - The message is stored even when the checker is unavailable (its analysis is then NOT AVAILABLE), because it is the victim's evidence, not the checker's. The response validator refuses an analysis that mentions a transaction.
  - MESSAGE_ADD is audited without the message text.
- **Evidence completeness:** the engine never sees messages, so its "Victim-supplied message" check stays NOT_AVAILABLE in the stored trace result; the UI and report fill that one row from the case when a message is attached.


## D53 Report material and teammate setup (M12) — DECIDED (9 Dec 2026), closes O-B
- **O-B closed:** every change from the Stage I report, with its reason, is in `docs/CHANGES_FROM_STAGE1.md` (written to share with the guide). Viva preparation: `docs/VIVA_NOTES.md`; chapter mapping: `docs/REPORT_GUIDE.md`.
- **Screenshots:** `make screenshots` (Playwright, 1440×900) drives the demo stack through the demo cases of DEMO_SCRIPT.md and writes `results/screenshots/*.png` + `sample_report.pdf`. These are committed: they are small (about 3 MB) generated report figures with no ground-truth labels, unlike `data/`. It changes the demo database, so `make demo-reset` follows it.
- **UI tweak for the screenshots:** the evidence column is 420 px (was 380 px) with tighter tab padding, so all six tabs fit at 1440 px. Layout only.
- **Fresh-clone check** (clone + README from scratch, only the 3 Kaggle files copied) found and fixed:
  - The README ran `make test` right after `make setup`, before `.env` and MySQL existed, so the backend tests failed. README now has one numbered "From scratch to a running demo" sequence.
  - Creating `.env` by hand was easy to get wrong: new `make env` copies `.env.example` and replaces every `change-me` value with `openssl rand -hex 32`, never prints a secret, refuses to overwrite an existing `.env` and checks it is git-ignored.
  - `make db-setup` always created `fraudtrace`/`fraudtrace_test` whatever `.env` said; it now reads the database names from `MYSQL_URL`/`MYSQL_TEST_URL`, like the backend (the test database must end in `_test`).
  - `test_api` expected `/message/analyze` to answer 200 because this laptop had a trained checker; on a fresh clone it is 503. The test now uses an empty models folder, so it is the same everywhere.
  - After the fixes the clone passed: setup, env, db-setup, data (12/12 facts, 14/14 checks), train, train-message, `make test` (277 + 52 + 70, one live-service test skipped), start, seed (40 cases), login and the full screenshot flow.

## OPEN
- ~~O-B~~ closed by D53 (`docs/CHANGES_FROM_STAGE1.md`).
