# FraudTrace: viva notes

How to use this file: read a module's "plain words" paragraph aloud until you can say it without notes; the answers to the examiner questions are deliberately short and honest. Numbers come from `docs/RESULTS.md` (data version `fa774011aab4…`); decision IDs (D…) point to `docs/DECISION_LOG.md`; changes from Stage I are in `docs/CHANGES_FROM_STAGE1.md`.

**The 30-second pitch.** A victim reports an APP-fraud payment to their bank. FraudTrace starts from that payment and follows the money forward in time through the accounts it reached, using an explicit accounting assumption for accounts that already held other money. It shows how much of the victim's money is now where (held, exited, returned, or unresolved), which mule-like patterns appear, a risk score with reasons for each transfer, and any message the victim received; then it writes an evidence-linked PDF report. It never decides anything: a named investigator records the decision.

**Key numbers to remember**

| | |
|---|---|
| Data | IBM AMLworld HI-Small: 5,078,345 transactions, 515,088 accounts, 18 days, 370 laundering attempts, synthetic |
| E1 correctness | 48/48 benchmark traces exact (16 case files × 3 methods), conservation 100 % |
| E2 chain recovery | Proportional edge recall 0.551, account recall 0.690, median trace 3 accounts; naive BFS 0.825 with median 6 and up to 687 accounts |
| E3 patterns | 68 % of laundering traces vs 22 % of normal traces show a pattern; typology-specific detection 8.9 % |
| E4 risk model | deployed B: PR-AUC 0.346 (base rate 0.11 %), 77–86 of the top 100 per day are laundering |
| E5 speed | trace p95 30 ms, PDF p95 5 ms, DuckDB build 7.4 s, 548 MB (MacBook Air M4, 16 GB) |
| E6 messages | UCI test F1 0.935, PR-AUC 0.973; on Indian messages the score fails, the cues work (5/5 scams, 0/5 genuine) |
| Tests | analytics 277, backend 52, frontend 70, 1 end-to-end browser test |

---

## 1. Data pipeline

**What it does.** Turns the three raw IBM files into one DuckDB database (`data/processed/fraudtrace.duckdb`) that the rest of the system reads, and proves on every build that the data is what we think it is.

**Key files.** `analytics/fraudtrace/data/ingest.py` (load, keys, USD amounts, sorted edge tables), `fx.py` (exchange rates from the data), `patterns.py` (attempts file → attempt membership), `verify.py` (`make verify-data`: 12 published facts and rules R1–R9), `victim_payment.py` (simulated victim payments, evaluation/seed only); `docs/03_DATA.md`.

**How it works.** DuckDB reads the 5 M-row CSV directly. Each transaction gets an ID (its row number, R2), account keys `bank-account` (account numbers are unique only within a bank, R1), a minute timestamp and one USD amount (R6). Two copies of the transfers are stored sorted by sender and by receiver (`out_edges`, `in_edges`), so "all transfers of account X after time t" is a fast range lookup. The attempts file is matched to transactions on 10 columns, and every one of its 3,209 rows must match exactly one transaction (R3). A `data_version` hash of the inputs and row counts (not the build time) identifies the data on every laptop (D23).

**Decisions.** D6 (dataset), D7/D19 (DuckDB, memory caps 3 GB build / 4 GB API), D11 (one USD amount per transaction), D22 (the label column never leaves the analytics side), D23 (data version), D36 (details found on the real files), D38/D46 (simulated victim payments).

**Limitations.** Synthetic data; no account balances (R8); no victims (simulated, D38/D46); about 38 % of laundering rows belong to no named attempt, so the chain ground truth is partial (R4); minute resolution, so same-minute order is a tie-break by ID.

**Likely questions**
1. *Why not keep the transactions in MySQL?* 5 M rows through JPA would be slow and memory-hungry on 8 GB laptops; DuckDB is built for analytical lookups, needs no server and can be memory-capped. MySQL keeps only what users create.
2. *How do you know the data loaded correctly?* `make verify-data` re-checks 12 published facts (row counts, attempts, typologies, date range…) and the rules R1–R9, and fails the build if one is off; all 12 were confirmed (D36).
3. *How do you handle currencies?* USD rates are derived from the data itself (transactions with both currencies), and every transaction gets one USD amount used for both sending and receiving, so money is conserved exactly along a chain.
4. *What is the data version for?* It is a hash of the raw files and counts. Every trace run and report stores it, so we can prove which data a result came from, and two laptops with the same files get the same version.
5. *Is the ground truth visible anywhere to the investigator?* No. `is_laundering` and attempt membership are never selected by the API's queries, and leak tests check every response key in Python, Java and the UI (rule 5, D22).

## 2. Tracing engine

**What it does.** From one reported payment, follows the victim's money forward in time across accounts, and says for every transfer how much is the victim's money under a chosen assumption, while guaranteeing that no money is created or lost.

**Key files.** `analytics/fraudtrace/tracing/engine.py` (rules), `allocation.py` (the three methods), `events.py` (event heap), `store.py` (all DuckDB access), `sensitivity.py` (three methods side by side), `models.py`; the oracle `benchmark/reference/ref_tracer.py` and `benchmark/cases/B01–B15`; `docs/04_ALGORITHMS.md` §2.

**How it works.** Every account the victim's money reaches gets a *ledger* of piles ("lots") of money, each marked victim or not. The receiving account starts with an estimated opening balance (what it had received minus sent in the data so far) plus the victim's payment. We then process that account's later transfers in time order. When it sends money, the allocation method decides which piles the payment came from: **Proportional** (in the same mix as the balance), **FIFO** (oldest money first) or **Suspected-first** (victim money first, an upper bound). The victim part is the *attributed* amount; if the account sends more than it is known to hold, the excess is *unresolved*. If a transfer carries victim money, its receiver becomes active and its own transfers are loaded (the *event heap*: we never scan all 5 M rows). We stop following at the time window (120 h), the hop limit (6), a minimum amount (max(1 USD, 0.1 % of the report)) or 300 accounts, and the money stopped there is reported, so at the end: reported amount = held + returned to victim + left at hop limit + below threshold + left at size cap. That is the conservation check, and it must pass on every trace.

**Decisions.** D8 (defaults), D9 (Suspected-first replaces poison), D10 (opening balance), D12 (event heap = full scan, tested), D20 (money returned to victim), D21 (hop numbers), D27 (tolerances), D28 (unresolved money credited to receiver), D31 (parameter bounds), D37 (flags), D51 (defaults kept after the sweep).

**Limitations.** The allocation method is an assumption nobody can verify (hence sensitivity); opening balances are a lower bound because data before 1 Sep is missing (shortfall flags are common early in the month); minute resolution; one source at a time (fan-in across several victims is invisible); it follows money only forward.

**Likely questions**
1. *Why three methods and which is right?* None is provably right: the bank records cannot say which rupees left. Proportional is the neutral default, FIFO and Suspected-first bracket it, and the sensitivity view shows the range (benchmark B02: 5,000 / 10,000 / 15,000 for the same transactions).
2. *How do you know the engine is correct?* An independent, deliberately simple reference tracer produced answer keys for 15 hand-built cases covering mixing, cycles, thresholds, limits and returns; the engine matches all of them exactly for all 3 methods (48/48), and conservation plus per-account invariants are tested on every trace.
3. *What happens with a cycle A→B→C→A?* Each pile of money can be spent only once, so the cycle ends naturally when the victim money is used up; nothing is counted twice (case B05, Stage I TC12).
4. *Why not trace the whole graph with BFS?* A naive BFS (E2) finds more chain transfers (82.5 % vs 55.1 %) but shows twice as many accounts at the median and up to 687, and it cannot say how much money went where. Our trace is amount-aware and readable.
5. *What is "unresolved"?* Money an account sent beyond what we know it held. It is not attributed to the victim and is flagged UNEXPLAINED_SHORTFALL with the reason (data before 1 Sep is missing). It is credited to the receiver as non-victim money (D28) so the same gap is not counted twice.

## 3. Pattern detection

**What it does.** Looks at the small traced subgraph and points out mule-network shapes as *leads*.

**Key files.** `analytics/fraudtrace/patterns/detect.py`; config values in `config.py`; `docs/04_ALGORITHMS.md` §3.

**How it works.** The traced transfers go into a NetworkX `MultiDiGraph` (one edge per transaction, so parallel transfers keep their IDs). FAN_OUT / FAN_IN: an account pays / is paid by ≥ 3 different accounts within 24 h. CYCLE: money returns to an account through ≤ 6 transfers, each later than the previous. SPLIT_MERGE (Stage I Alg. 9.2): from one account, ≥ 2 time-ordered routes with no shared middle accounts re-join at one account. RAPID_PASS_THROUGH: an account sends on ≥ 80 % of the victim money it received within 24 h. Each pattern lists its accounts and transaction IDs and a one-sentence explanation; the UI highlights it on the graph.

**Decisions.** D13 (patterns, RAPID_PASS_THROUGH added), D24 (traced edges only), D25 (time order), D26 (pass-through definition), D29 (MultiDiGraph), D40 (details, search cap 10,000 paths), D51 (no tuning on evaluation data).

**Limitations.** Thresholds are standard values, not tuned; RAPID_PASS_THROUGH fires on 21 % of normal traces; from one victim payment, fan-in, stack and gather-scatter cannot be seen at all (E3 ceiling 0 %); patterns only ever see the traced part of the network.

**Likely questions**
1. *Your detection rate is 8.9 %: isn't that bad?* It is low, and we report why. For 3 of 6 typologies the pattern is structurally invisible from one victim payment (a fan-in collects from many sources, only one carries this victim's money). Where the pattern is reachable we find it 30 % of the time, because a pattern needs several transfers that each carry victim money.
2. *Then are patterns useful at all?* Yes as leads: 68 % of laundering traces show a pattern on an attempt account vs 22 % of normal traces, and structural patterns (fan-out, cycle, split-merge) appear on at most 1.9 % of normal traces.
3. *Why not tune the thresholds?* The only labelled data is the evaluation set; tuning on it would make the reported numbers dishonest (D51). Suggested changes are listed as future work.
4. *Why only traced edges?* So that a pattern is always about the victim's money; an exit edge carrying nothing of it should not create a "fan-out" (benchmark B13, D24).
5. *Can legitimate activity look like these patterns?* Yes (payroll, merchants, family transfers), which is why every pattern is called a lead, not proof, in the UI and the report.

## 4. Transaction risk model

**What it does.** Gives every transaction a 0–1 laundering-likeness score and its top 3 reasons in plain words, shown beside the traced transfers as supporting evidence.

**Key files.** `analytics/fraudtrace/risk/features.py` (one SQL query), `train.py` (`make train`), `explain.py` (SHAP), `reasons.py` (templates); `results/risk_metrics.*`, `results/e4_*`.

**How it works.** For each transaction, DuckDB window functions compute 13 features from **strictly earlier** minutes only: amount and amount vs the sender's average, new payee, sender activity and counterparties in the last 24 h, pass-through ratio, minutes since the sender last received money, time since the sender first appeared, hour, cross-bank and cross-currency. XGBoost is trained on 1–6 Sep, early-stopped and chosen on 7–8 Sep and tested once on 9–10 Sep. SHAP splits each score into feature contributions that add up exactly to the model output (TC14); the three largest positive ones become sentences like "First ever payment from this account to this payee."

**Decisions.** D2 (never changes tracing), D14 (time split, variants, baselines), D30 (strictly earlier minutes), D42 (details, leakage guard), D43 (B2 comparison, B kept).

**Limitations.** Two simulator artefacts carry much of the signal: payment format (ACH = 83 % of laundering; excluded from the deployed model) and "time since first seen in the data" (without it PR-AUC drops 0.346 → 0.133); scores for 1–6 Sep were seen in training; 11–18 Sep is outside the validated period; synthetic data, so absolute numbers are optimistic.

**Likely questions**
1. *Why PR-AUC and not accuracy?* Only 0.11 % of test transactions are laundering; predicting "normal" always gives 99.9 % accuracy. PR-AUC measures the top of the ranking, which is what a review queue uses. Logistic regression shows the trap: ROC-AUC 0.94 but PR-AUC 0.018.
2. *How do you prevent leakage?* Time-based split, features from strictly earlier minutes only (TC5 recomputes features on truncated data and gets the same values), the test days used once, and a guard that stops training if test PR-AUC exceeds 0.9.
3. *Why is the payment format excluded?* In this simulator ACH is 30–40× more likely to be laundering than other formats: a generator shortcut, not a real-world signal. Model A shows it is the top feature; model B without it loses only 0.02 PR-AUC.
4. *Why doesn't the score affect the trace?* An amount trace must be a fact-plus-assumption calculation that an investigator can check; mixing a model's opinion into amounts would make them unexplainable (rule 7, D2).
5. *What does a score of 0.9 mean?* The model ranks it like the laundering transactions it was trained on, given synthetic data. It is a ranking signal with reasons, labelled "supporting evidence only", not a probability of guilt.

## 5. Scam-message checker (optional O1)

**What it does.** When a victim forwards the scam SMS, the investigator pastes it into the case; the checker lists scam cues, the identifiers it mentions, and a spam-likelihood score.

**Key files.** `analytics/fraudtrace/message/cues.py`, `identifiers.py`, `checker.py`, `data.py`, `train.py` (`make train-message`); backend `message/`; frontend `components/workspace/MessagePanel.tsx`; `results/e6_*`.

**How it works.** Six regular-expression cues (link, urgency, account-blocked/KYC threat, OTP/PIN request, prize/refund, payment/UPI request) each quote the words that triggered them; "do not share your OTP" is recognised as a warning, not a request. Identifiers: URLs, phone numbers, UPI IDs (`name@handle`) and account-like numbers. The score is TF-IDF of words and word pairs plus logistic regression trained on the UCI SMS Spam Collection; its top 5 contributing words are shown. The message is stored on the **case** as VICTIM_SUPPLIED evidence; nothing links it to a transaction.

**Decisions.** D3 (optional, separate evidence), D15 (baseline first), D52 (cues before score, identifiers, TC2/TC3 amended, field names).

**Limitations.** Trained on UK spam vs personal chat, not on scams; the score does not separate Indian scams from genuine bank alerts (scams 0.68, genuine 0.62 on our 10 messages); cues were checked on only 10 hand-written messages; English only.

**Likely questions**
1. *Why is the score shown last?* E6 showed the cues separate Indian scams from genuine alerts (5/5 vs 0/5) and the score does not; the order and the score's title make that visible.
2. *Why not DistilBERT as in Stage I?* A transformer trained on the same UK spam would have the same problem: the data, not the model, is the limit. The baseline is free, instant and explainable; DistilBERT stays a stretch goal for when an Indian scam dataset exists.
3. *Why doesn't the system match the UPI ID in the message to the trace?* Matching is a judgement (is "XX4321" this account?). The data has no messages, so any automatic link would be invented; the investigator compares them (TC15).
4. *What if the checker is down?* The message is still saved (it is the victim's evidence) and its analysis shows NOT AVAILABLE, never a 0 score.
5. *How did you avoid tuning on your Indian examples?* The model settings were fixed before E6, the 10 messages were written before it was run, and they are reported as a qualitative check only.

## 6. Backend (Spring Boot)

**What it does.** The only service the browser talks to: login, roles, cases, trace runs, notes, decisions, messages, reports and the audit log; it calls the analytics service and validates every answer.

**Key files.** `backend/src/main/java/edu/vpkbiet/fraudtrace/`: `auth/` and `config/` (JWT, BCrypt), `casefile/`, `trace/`, `note/`, `decision/`, `message/`, `report/`, `audit/`, `user/`, `analytics/AnalyticsClient.java` + `ResponseValidator.java`; Flyway `resources/db/migration/V1__init.sql`, `V2__message_analysis.sql`.

**How it works.** A user logs in and gets a JWT; every request is checked for role and active status read fresh from MySQL. Running a trace sends only the parameters the user set to FastAPI (with a shared internal key), validates the result against the contract (including conservation and "no ground-truth fields"), and stores the full result JSON with its parameters and data/engine/model versions. Notes, decisions, trace runs and audit rows are append-only. Every action writes exactly one audit row with user and time.

**Decisions.** D7 (stack), D34/D35 (versions), D41 (internal key), D44 (MySQL on 3307, real test database, append-only, audit actions, security details), D48 (report storage), D49 (e2e isolation), D52 (messages).

**Limitations.** Local demo only: HTTP, not HTTPS; Spring Boot 3.5 is past free security support; no password reset or token revocation; one analytics instance.

**Likely questions**
1. *How is role-based access enforced?* In the backend (Spring Security), never only in the UI; an investigator calling an admin endpoint gets 403 and an ACCESS_DENIED audit row (TC1).
2. *Can someone change history?* No update or delete endpoints exist for notes, decisions, trace runs or audit rows, the entities are immutable, and reports are hash-checked on every download (409 if the file changed).
3. *Why validate the analytics responses?* Stage I §5.5 required it: a bug in Python must not reach the investigator. The backend also refuses any response containing a ground-truth-looking field.
4. *How are passwords stored?* BCrypt hashes (cost 10); secrets come from `.env`, which is never committed.
5. *How do you test it?* 52 JUnit tests against a real MySQL test database (Flyway clean + migrate), WireMock for the analytics service, and one smoke test against the real service.

## 7. Frontend (React)

**What it does.** The investigator's screens: login, case queue, new case, case workspace (parameters, fund-flow graph, timeline, evidence panel with Summary / Selected item / Patterns / Risk / Message / Assumptions tabs, notes, decision, reports), reports list, admin users and audit log.

**Key files.** `frontend/src/pages/` (one file per screen), `components/graph/` (Cytoscape graph, `graphModel.ts`), `components/evidence/EvidencePanel.tsx`, `components/workspace/` (parameters, sensitivity, timeline, notes, decision, message), `api/`, `config.ts`; `docs/05_UI.md`.

**How it works.** TanStack Query fetches from the backend; the graph lays accounts out left to right by hop (dagre), node size ~ money held, edge width ~ money attributed, edge colour = risk band, dashed = money that left the trace. Clicking anything opens its original record. Large traces are grouped so the graph stays readable. Missing evidence is shown as a grey NOT AVAILABLE box, never as 0.

**Decisions.** D47/D47a (graph, grouping, evidence panel), D49 (date filter, demo), D52 (Message tab order).

**Limitations.** No usability study was run (E7); desktop layout only; English only.

**Likely questions**
1. *How do you keep a 300-account trace readable?* Above 300 nodes the 150 accounts holding the most money stay visible and the rest are grouped under their nearest visible account ("+N smaller branches", click to expand); grouped edges keep the money totals.
2. *How does the UI avoid implying guilt?* A test scans every UI source file for guilt words and label field names; patterns say "lead, not proof"; risk is "supporting evidence only".
3. *Where is business logic?* In the backend and analytics; the UI only displays and sends requests.
4. *How is it tested?* 70 Vitest component tests plus a Playwright end-to-end run (login → case → trace → sensitivity → pattern → note → decision → report → audit log) against its own test database.
5. *Why Cytoscape.js?* Stage I chose it: a free, mature graph library with layout plug-ins (dagre) and event handling for click-to-inspect.

## 8. Evidence-linked report (PDF)

**What it does.** Generates a PDF for a chosen trace run that an investigator can file or hand over.

**Key files.** `backend/.../report/ReportService.java` (collects evidence), `ReportPdf.java` (OpenPDF layout), `ReportController.java`; sample: `results/screenshots/sample_report.pdf`.

**How it works.** Twelve sections in a fixed order: header (case, time, user, NOT REVIEWED banner if no decision), reported transaction, parameters and assumptions, summary amounts with the conservation check and a fund-flow diagram, sensitivity across methods, accounts, traced transactions with risk reasons, patterns, victim-supplied message (or NOT AVAILABLE), notes and decision, limitations, versions. The PDF's SHA-256 is stored and re-checked on download; the header prints the SHA-256 of the exact trace result it describes.

**Decisions.** D48 (two hashes, reviewed rule, diagram, storage), D52 (message section order), D16 (no combined score).

**Limitations.** Built-in PDF font only (₹ is written "Rs"); no digital signature; English only.

**Likely questions**
1. *How do you prove a report was not altered?* Its SHA-256 is stored in MySQL and in the audit log and checked on every download; the PDF itself cites the hash of the trace result it was built from.
2. *What if there is no decision yet?* A NOT REVIEWED banner on page 1 and in every footer (TC16).
3. *Does the report say someone is guilty?* No; a test scans generated reports for guilt words and label names (TC16).
4. *What if the analytics service is down?* The report is still built from the stored trace; parts that need the service (original record, risk reasons) say NOT AVAILABLE with the reason.
5. *How long does it take?* p95 5 ms to render on the M4 (about 0.5 s for a synthetic 1,000-account trace); the NFR target is 5 s.

---

## General questions (cross-cutting)

1. **Why this dataset?** It is the only free dataset we found with minute timestamps, millions of realistic transactions and a hop-by-hop list of laundering attempts to check chain recovery against; it comes from IBM's AML research line cited in Stage I. Its weakness is that it is synthetic and has no victims or balances; we state that everywhere (D6).
2. **Why not a GNN?** Our task is not "classify accounts" but "follow this victim's money and show amounts with stated assumptions" so an investigator can act on it. A GNN outputs a label, not a path with attributable amounts, needs a GPU and is hard to explain in a report. GNNs are the state of the art for *detection* on this dataset (IBM's Multi-GNN); a GNN risk score could replace our XGBoost score as future work, but it would still be supporting evidence beside the trace.
3. **How is it evaluated?** Six experiments (RESULTS.md): E1 correctness vs answer keys, E2 chain recovery on 370 attempts with a naive-BFS baseline, E3 patterns with false leads, E4 risk models vs baselines on unseen days, E5 performance, E6 message checker. All reproducible with `make eval`; no tuning on test data.
4. **What if an account's balance is unknown?** It always is: the data has no balances. We estimate a lower bound from the account's activity since 1 Sep and say so. If an account sends more than we know it held, the excess is "unresolved", not attributed to the victim, and flagged with the reason.
5. **What does 55 % recall mean?** On average, the trace shows 55 % of the laundering transfers that any forward tracer could possibly reach from the simulated victim payment (69 % of the accounts). The misses are mainly transfers after the 5-day window and transfers that, under amount-based allocation, carry none of this victim's money. It is an upper-bound comparison, so 100 % is not achievable by design.
6. **Is it usable in a real bank?** Not as is. It is a working prototype on synthetic data. A bank would need real balances, data-protection controls, HTTPS and hardening, integration with core banking, an updated Spring Boot, and a study with real investigators. The design (traced amounts with stated assumptions, separate evidence, audit, human decision) is what we argue transfers.
7. **How do you make sure there is no data leakage?** Time-based splits, features from strictly earlier minutes (TC5), test days used once, a leakage guard, and ground-truth labels never reaching the API, UI or report (leak tests in three languages).
8. **Why is the default method Proportional?** It is the neutral middle estimate; FIFO and Suspected-first give the low and high bounds, shown in the sensitivity view. In E2 FIFO recovered the least (0.32) because mule accounts often hold older money.
9. **Why 120 hours and 6 hops?** Fixed before evaluation from the data (90 % of attempts finish within about 4.6 days; layering depth). The E2 sweep showed results are not very sensitive (168 h gives 0.575 vs 0.551); we kept the defaults to avoid tuning on the evaluation data (D51).
10. **What is the money conservation check?** The reported amount must equal what is still held in traced accounts plus what was returned to the victim plus what left the trace at each limit. It is checked on every trace (tolerance 1e-6 relative) and has never failed.
11. **How fast is it?** On a MacBook Air M4: trace p95 30 ms, sensitivity p95 65 ms, report under 25 ms of work, database build 7.4 s at 2.4 GB peak, so it also runs on 8 GB laptops.
12. **How is the AI explained?** Risk scores with SHAP contributions that add up exactly to the model output, turned into plain sentences; message cues quote their triggering words; patterns list their transactions; the trace states its method and assumptions.
13. **What did you change from Stage I and why?** See `CHANGES_FROM_STAGE1.md`: dataset, Suspected-first instead of poison, a simpler optional message module, DuckDB, a case queue, no fusion score, and two algorithm fixes (D28, D30), each with a recorded reason.
14. **What are the main limitations?** Synthetic data; simulated victims; no balances before 1 Sep; patterns limited to what one victim's money reaches; two artefacts in the risk model; a message model not trained on scams; no user study.
15. **How did you divide and verify the work?** By layer, as in Stage I's team structure, with a decision log for every choice; correctness rests on automated tests (about 400: 277 analytics, 52 backend, 70 frontend, plus the end-to-end test) and the benchmark answer keys produced by an independent reference tracer, so no single person's code is trusted without a check.
