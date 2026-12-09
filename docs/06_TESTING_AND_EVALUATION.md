# 06 — Testing and Evaluation

Two different things:
- **Tests** prove that the code does what the spec says (pass/fail, in CI or `make test`).
- **Evaluation** measures how well the approach works on data (numbers for the final report). Report every number honestly, including weak ones.

## 1. Tests

### 1.1 Tracing benchmark (pytest, `analytics/tests/test_benchmark.py`) — gate for milestone M2
For every `benchmark/cases/*.json` and each method (proportional, fifo, suspected_first):
- `held_at_window_end`, `exits`, `truncated`, and every trace edge's `attributed / unattributed / unresolved / hop` equal the answer key (abs tol 1e-6).
- Conservation PASS. Invariants `0 ≤ a* ≤ observed` and `a* + unattributed + u = observed` hold on every edge. Per account, attributed sent ≤ attributed received (D32).
- `expected_patterns` (types FAN_OUT, FAN_IN, CYCLE, SPLIT_MERGE) match exactly. `expected_flags` are present.
- The cases use string IDs and minute timestamps. Write a small adapter that loads a case into an in-memory DuckDB with the same schema as production, so that **the production engine code is the code under test**. The adapter (D27):
  - maps the string IDs to integer `tx_id`s in `(ts, id)` order, and `min_amount` → `min_follow_usd`, the window in minutes → `window_hours`;
  - converts the key's pattern shape (`account` → `accounts`; `source`, `merge`, `branches` → `details`) before comparing; a CYCLE's accounts are compared as the rotation that starts at its earliest edge;
  - treats a missing `exits.returned_to_victim` as 0 (the key omits it when it is 0, so B01–B13 stayed byte-identical when the bucket was added).
The answer keys were produced by `benchmark/reference/ref_tracer.py`. If you believe an answer key is wrong, **stop and report it**: do not edit the key to make a test pass.

| Case | What it proves | Key expected values |
|---|---|---|
| B01 | basic chain | C holds 1000 (all methods) |
| B02 | report TC11, mixed balance | B receives 10,000 / 5,000 / 15,000 (Prop / FIFO / SF) |
| B03 | report TC8 split-merge | SPLIT_MERGE A→D, 2 branches; no FAN_OUT |
| B04 | report TC7 fan-out | FAN_OUT at A (5) |
| B05 | report TC12 cycle | terminates, CYCLE A-B-C, D holds 1000, no double count |
| B06 | report TC9 time order | earlier edge ignored; A 400, C 600 |
| B07a/b | report TC10 window / hop limit | C holds 1000 / EXIT_HOP_LIMIT 1000 |
| B08 | self-transfer ignored | B holds 1000 |
| B09 | report TC13 shortfall | edge observed 1500, attributed 1000, unresolved 500; flag |
| B10 | downstream mixing | Prop B 500 + C 500; FIFO C 1000; SF C 1000 |
| B11 | dust threshold | Prop: 0.5 EXIT_BELOW_THRESHOLD; SF: C 50 |
| B12 | fan-out + fan-in + 3-branch split-merge | D holds 3000 |
| B13 | size cap | EXIT_SIZE_CAP 200, truncated |
| B14 | money sent back to the victim (D20) | returned_to_victim 300, B holds 700 (all methods); V never activated |
| B15 | report TC7 fan-in 5→1 (D32) | FAN_IN at D (5 senders), no SPLIT_MERGE (branches share accounts), D holds 5000; t10 is traced at hop 7 > hop limit 6 because D is already active (the hop limit only stops new activations) |

### 1.2 Other analytics tests
- **Data** (`test_data.py`, on the real DuckDB): row counts; pattern join 3,209 matched exactly once; 15 currencies have FX rates; no NULL keys; `amount_usd > 0`; account keys contain the bank.
- **Heap vs brute-force equivalence**: 20 random real sources (window 24 h, all 3 methods) give identical results with the event-heap engine and a full-scan engine. Sources are drawn from three groups so that the traces actually spread (D37), plus 2 attempt starts with the default 120 h window.
- **Determinism** (NFR4): the same trace twice → byte-identical JSON (excluding runtime_ms).
- **No label leakage** (FR14): the JSON of every investigator endpoint contains no `is_laundering` / attempt fields (assert on keys). Implemented in `test_api.py` for every analytics endpoint (a test fails if a new endpoint is not covered), on benchmark data and on real transactions labelled laundering, including error responses, plus every schema in the OpenAPI contract.
- **Analytics API** (`test_api.py`, M4): wrong, short, missing or misnamed `X-Internal-Key` → 401 on every endpoint; the service refuses placeholder keys; `/trace` returns exactly the engine's result; parameter bounds and unknown fields → 422; unknown source → 404; self-transfer source → 422; search filters and paging; account summary matches the edge tables; `docs/openapi-analytics.json` is up to date.
- **Temporal leakage** (report TC5): for 200 random transactions, recompute features on a copy of the data with all later rows deleted → identical values.
- **TC6, no automatic high rank for ordinary large or new-payee payments** (M5; D32): on test days 9–10 Sep, take non-laundering transactions from established senders (≥ 20 earlier transactions) that are large (`amount_vs_sender_mean > 3`) or go to a new payee. Pass if fewer than half of them fall in the top 1% of scores. Their count and top-1% share are reported in the false-positive analysis (E4).
- **SHAP additivity** (TC14): |Σ shap + base − margin| < 1e-4; every tx_id cited in reasons exists. Implemented on 200 real transactions (50 laundering); the stored score must equal sigmoid(margin).
- **Risk feature semantics and rule 7** (`test_risk.py`): a synthetic case pins down each feature (same minute excluded, 24 h boundary, < 3 earlier payments → null mean, self-transfers excluded); adding risk scores changes nothing in any benchmark trace except the evidence checklist. TC5 runs on 3 cut-off minutes (2, 6, 9 Sep), 200 transactions in total; an injected future leak in the SQL was confirmed to make it fail.
- **RAPID_PASS_THROUGH**: in B01, A and B are flagged; an account holding funds > 24 h is not.
- **Patterns** (`test_patterns.py`): 24 h window boundary (inclusive), repeated payments count once, time-respecting cycles only, cycle length ≤ 6 and canonical rotation, SPLIT_MERGE needs disjoint middle accounts and routes of ≥ 2 transfers within the hop limit, the search cap raises `PATTERN_SEARCH_TRUNCATED`, patterns use traced edges only (all cases × 3 methods), deterministic order.
- **Sensitivity**: B02 account B 10,000 / 5,000 / 15,000 with min FIFO and max SF; B10 an account not reached by a method holds 0; B11 total held differs by method; the 3 runs differ only in method.
- **Simulated victim payment** (`test_victim_payment.py`, D38 + D46): one source and one rule per attempt; every inflow source is a non-laundering payment from an account in no attempt; the entry account is the sender of the earliest attempt transaction; `inflow_ge_first` is the latest large-enough look-back payment, `inflow_largest` only when none is large enough, `fallback_start` only when the 120 h look-back is empty.
- **Message** (O1, `test_message.py`; TC2/TC3 amended in D52): TC2 a KYC-threat SMS with a link → the LINK, URGENCY and ACCOUNT_THREAT cues, and (trained model) its band is not LIKELY_GENUINE; TC3 a genuine bank OTP/credit alert → no cue ("do not share your OTP" is a warning, not a request). The score is **not** required to separate them: the UCI-trained model does not (E6). Also: each cue, identifier extraction (URLs, phones, UPI IDs, account-like numbers; amounts, OTPs, dates and e-mail addresses are not identifiers), the endpoint contract and output order (cues, identifiers, score), 503 when untrained, and TC15 (the request takes only `text`; no route joins messages and transactions).

### 1.3 Backend tests (JUnit + Spring Boot Test + Testcontainers-MySQL or H2 in MySQL mode)
- TC1: an investigator token on an admin endpoint → 403 + ACCESS_DENIED audited; expired/tampered JWT → 401.
- TC4/TC16: report with no message → "NOT AVAILABLE"; report before a decision → "NOT REVIEWED"; no guilt wording.
- TC17: open case → run trace → add note → generate report ⇒ exactly 4 matching audit rows with user and time (the test then adds a decision: a 5th row, DECISION_SET).
- The analytics client is mocked with WireMock for unit tests. One end-to-end smoke test runs against the real service (skipped only when nothing listens on the analytics URL).
- Backend label-leak test: no ground-truth column in MySQL, no such field in any backend class, none in any response of a full investigator + admin session; the analytics client refuses responses that contain one.
- Tests use the MySQL database `fraudtrace_test` (D44).
- TC15: no API exists that links a message to a transaction. Message evidence is attached only to a case, with source = VICTIM_SUPPLIED (`MessageEvidenceTest`: a `txId` field is rejected with 400, the table has no transaction column, no update/delete, an analysis that mentions a transaction is refused, MESSAGE_ADD audited once without the text). A message whose analysis is missing is stored and shows NOT AVAILABLE (never a 0 score); report section 9 shows cues, identifiers, then the score.

### 1.4 Frontend
Component tests for the evidence panel and decision form (Vitest + Testing Library). One Playwright end-to-end test (M9, `make test-e2e`): login → new case → open it from the queue → run trace → sensitivity → open a pattern → note → decision → generate report → download the PDF → admin sees every step in the audit log. It runs on its own backend (profile `e2e`, port 8081, database `fraudtrace_test` wiped at start) and its own Vite (5174), so it never changes the demo database (D49).

## 2. Evaluation experiments (`make eval` → `results/`)
### E1 Attribution correctness (benchmark)
15 cases (B01–B15) × 3 methods: % exact matches (target 100%), and conservation PASS rate. Include a table of B02/B10/B11 showing how the methods differ: this explains *why* the sensitivity range matters.

### E2 Chain recovery on IBM laundering attempts
For each of the 370 named attempts: source = the simulated victim payment (03_DATA §7, D38 + D46; a **simulation assumption**, and every E2/E3 table caption and the report must say so). **Reachable ground truth** = the attempt's transactions reachable from the **entry account at the source time** by time-respecting paths using only the attempt's own edges (computed with a separate simple BFS): the first step is any attempt transaction sent by the entry account at or after the source position. Report the number of attempts **per rule (`inflow_ge_first`, `inflow_largest`, `fallback_start`) and per typology**, and the metrics per rule as well as overall (in a fallback the entry account is the victim, so the engine cannot follow its other branches).
Run the default trace (each method). Metrics per attempt, then aggregated **by typology**:
- **Edge recall** = reachable attempt transactions that appear as TRACED edges ÷ reachable attempt transactions.
- **Account recall** (the same, for accounts).
- **Trace size** (accounts, edges) — the investigator's workload.
- **Laundering share** = TRACED edges labelled laundering ÷ all TRACED edges. Interpret with care: legitimate edges can correctly carry diluted victim money.
- **Attributed share on attempt edges** = Σ attributed on attempt edges ÷ Σ attributed on all traced edges.
Also run a **sweep**: window {24, 72, 120, 168 h} × hop limit {3, 6, 10} for PROPORTIONAL → choose and justify the defaults with these numbers (update DECISION_LOG if the defaults change).
Baseline for comparison: "naive BFS" (follow every outgoing edge, time-respecting, same window and hops, no amounts) → shows how much smaller and more focused the amount-aware trace is.

### E3 Pattern detection
On the E2 traces: for typologies with an expected pattern (04_ALGORITHMS §3 mapping), detection rate = attempts where the expected pattern is found and involves ≥ 1 attempt account. Also list false leads: patterns found in the negative-control traces (from the 10 normal-transaction cases plus 200 random normal transactions).

### E4 Risk model
On test days 9–10 Sep: PR-AUC, ROC-AUC, recall and precision at the top 0.5% and 1% of scores, precision@100 per day. Compare the rule baseline vs LogReg vs XGBoost-B (no payment format) vs XGBoost-A (with). Report the A–B gap as evidence of the ACH artefact. Show global SHAP importance (bar plot) + 3 example explanations.

### E5 Performance
On the team laptop (state its RAM/CPU): trace latency p50/p95 over 100 sources with default parameters; sensitivity (3 methods) latency; `/risk/explain` for 100 edges; report generation time; DuckDB build time and file size.

### E6 Message checker (optional)
Precision, recall, F1, PR-AUC on the UCI test split (after removing exact duplicates), at 0.5 and at the LIKELY_SCAM band 0.7; the highest-scored genuine (ham) messages and lowest-scored spam, chosen by rank; how often each cue fires on spam and ham. Plus 10 hand-written Indian-context messages (5 scam: KYC, UPI collect, OTP, courier, lottery; 5 genuine bank alerts) as a **qualitative check only**, not counted in any metric. The data is spam vs ham, not scam-specific (D52).

### E7 Usability (optional O3)
5–8 classmates do 3 tasks (find where most funds ended; identify a split-merge; produce a report). Measure task success, time, and SUS score.

## 3. Results reporting rules
Every table states: dataset version, parameters, method, and number of items. No cherry-picking. Synthetic-data caveat in every caption.
