# FraudTrace: changes from the Stage I report

**For:** the project guide and examiners. **Covers:** every way the built system (Stage II) differs from the Stage I report (`docs/reference/stage1_report.pdf`, Dec 2026). Each change has a reason and the decision-log entry where it was decided (`docs/DECISION_LOG.md`, "D" numbers).

**In one sentence:** the goal, the architecture and the stack are those of Stage I. The changes are refinements made after we checked the data and built the tracing engine against hand-made answer keys. Each one was written down when it was made, with its reason.

What did **not** change: the problem statement and the investigator workflow; human-in-the-loop decisions; the three-layer architecture (React + TypeScript + Vite + Tailwind + Cytoscape.js / Spring Boot 3 + Spring Security JWT + Flyway + MySQL 8 / Python FastAPI + NetworkX + XGBoost + SHAP); observed / attributed / unattributed / unresolved amounts per transfer (Stage I §9.5.2); the conservation invariants; Proportional and FIFO allocation; the four Stage I patterns and split-and-merge Algorithm 9.2; evidence kept separate with missing evidence shown as "not available", never zero; the audit trail; and the Stage I test cases TC1–TC17 (three of them amended, see §12).

## Summary table

| # | Area | Stage I report | Built system | Decision |
|---|---|---|---|---|
| 1 | Dataset | IBM AMLSim (1,000-account sample explored) | IBM AMLworld *HI-Small* (5.08 M transactions, 370 labelled laundering attempts) + 15 hand-built benchmark cases | D6 |
| 2 | Allocation method | Proportional, FIFO, **poison-type** | Proportional, FIFO, **Suspected-first** | D9 |
| 3 | Message module | DistilBERT classifier, part of the core | Optional module: TF-IDF + logistic regression on UCI SMS spam, rule cues and identifier extraction; DistilBERT is a stretch goal | D3, D15, D52 |
| 4 | Message–transaction link | Allowed "if a genuine link exists" or in a labelled synthetic case | Never: a message is attached to a case only | D3, D52 |
| 5 | Transaction storage | MySQL `transactions` table; graph built per case | DuckDB file (read-only, analytics side); MySQL keeps only cases and evidence | D7, D19 |
| 6 | Investigator entry point | Alert queue (`alerts` table) | Case queue ordered by the reported transaction's risk score | D16, O-B |
| 7 | REST endpoints | Stage I Table 9.3 | Renamed and extended (table in §7) | O-B |
| 8 | Database tables | 10 planned tables incl. `transactions`, `alerts`, `trace_paths`, `evidence`, `model_versions` | 8 tables: `users`, `cases`, `trace_runs`, `notes`, `decisions`, `message_evidence`, `reports`, `audit_log` | D7, D44 |
| 9 | Risk fusion | Rule-based ranking, possibly a learned fusion model | No combined score; evidence stays separate | D16 |
| 10 | Tracing algorithm | Alg. 9.3 | Same idea with 9 refinements (§10), incl. **D28** (unresolved money) and **D30** (strictly earlier features) | D8, D10–D12, D20, D21, D28, D30 |
| 11 | Patterns | 4 patterns, thresholds "tuned on validation data" | 4 + RAPID_PASS_THROUGH, fixed thresholds, traced edges only | D13, D24, D26, D51 |
| 12 | Test cases | TC1–TC17 | Same IDs; TC2/TC3, TC11 and TC15 amended; 15 benchmark cases added | D9, D32, D52 |
| 13 | Risk model | XGBoost or LightGBM | XGBoost; deployed variant without payment format; two comparison variants | D14, D42, D43 |
| 14 | Evaluation | Table 10.3 | All rows done except the usability study; chain recovery against 370 attempts, a naive-BFS baseline and performance added | D50 |
| 15 | Victim of a case | A reported transaction | A *simulated* victim payment (the data has no victims) | D38, D46 |
| 16 | Versions and platform | Java 17+, "Spring Boot 3", Python 3.10+, Windows/Ubuntu, Docker optional | Java 21, Spring Boot 3.5.16, Python 3.11, macOS (Apple Silicon) + Windows via WSL2, no Docker | D18, D33–D35 |

---

## 1. Dataset: AMLSim → IBM AMLworld HI-Small (D6)

**Stage I:** IBM AMLSim synthetic data; a 1,000-account sample (`1Kvertices-100Kedges`) was explored in §10.3. **Now:** IBM *Transactions for Anti-Money Laundering* (AMLworld, Altman et al. 2023, cited in Stage I as [7]), variant HI-Small: 5,078,345 transactions over 18 days, 515,088 accounts, 370 named laundering attempts in 8 typologies, plus our own 15 hand-built benchmark cases with answer keys (`benchmark/cases/`).
**Why.** Stage I itself said AMLSim's labels and alerts had to be understood before any metric could be reported (§3.4, §10.3), and that the 175 alerts all labelled fraudulent could not be read as 100 % precision. AMLworld comes from the same IBM research line but fits fund tracing much better. It has minute-level timestamps, which tracing needs because money can only move forward in time. It has a separate file that lists every laundering attempt hop by hop, which gives a ground truth for chain recovery. Its 8 typologies include split-and-merge ("scatter-gather"), the structure Stage I put at the centre. It is ready to download (Kaggle, CDLA-Sharing licence), so no simulator has to be configured and run. Its facts were checked on load (`make verify-data`). The hand-built benchmark cases fulfil Stage I objective 1 ("build test cases with answer keys").

## 2. Allocation method: poison-type → Suspected-first (D9)

**Stage I (Table 9.2, TC11):** Proportional, FIFO and *poison-type taint* (any transfer from an account holding suspected funds is fully suspected). **Now:** Proportional (default), FIFO and *Suspected-first* (the victim's money leaves first, then the oldest money).
**Why.** Poison-type can attribute more money than the victim lost. An account that received ₹20,000 from the victim and then made four payments of ₹15,000 would have ₹60,000 "suspected" leaving it. That breaks the Stage I report's own invariant (§9.5.2: "the total attributed amount leaving an account never exceeds the suspected amount it has received"), and the conservation check would then fail. Suspected-first is the largest attribution that still conserves money, so it keeps poison-type's role as the upper bound. On Stage I's own example (TC11) it gives the same answer, ₹15,000, so Table 9.2 is unchanged in that column. The "account touched by suspected money" idea behind poison-type is still visible as a flag on the account.

## 3. Message module: DistilBERT → a simple baseline, optional (D3, D15, D52)

**Stage I (§2.1, §9.2, Alg. 9.1):** a fine-tuned DistilBERT scam-message classifier, a core module, with phrase-deletion explanations. **Now:** an optional module (O1). It is TF-IDF of words and word pairs plus logistic regression, trained on the UCI SMS Spam Collection. Its explanation is the top 5 contributing words. Next to the score, it shows six regex **scam cues** (link, urgency, KYC/account-blocked threat, OTP/PIN request, prize/refund, payment/UPI request) and a list of **identifiers mentioned in the message** (links, phone numbers, UPI IDs, account-like numbers). The UI and report show cues first, identifiers second and the score last, titled "Spam-likelihood (model trained on UCI SMS spam data; not calibrated for Indian bank messages)". DistilBERT is kept as stretch goal O2.
**Why.** The build order put tracing first (D4), and the message module is the least connected to the core: tracing works without it. A TF-IDF baseline trains in seconds on a CPU, costs nothing, and can be explained line by line in a viva. Stage I asked for "a scam-SMS dataset, preferably with Indian-context examples", but we found no free labelled Indian scam-SMS dataset. The UCI set is spam vs ham (UK marketing texts vs personal chat), not scam vs genuine bank message, and we say so everywhere. Our evaluation (E6) showed the consequence honestly. The model is very good on its own test split (F1 0.935, PR-AUC 0.973), but its score does not separate Indian scams from genuine bank alerts. The regex cues did separate them: all 5 hand-written scams raised a cue, and none of the 5 genuine alerts did. So the team decided to show cues and identifiers before the score (D52). Stage I's URL/phone placeholders were replaced by identifier extraction, because an investigator wants to *see* the UPI ID or phone number, not hide it.

## 4. No link between a message and a transaction (D3, D52; TC15)

**Stage I (Table 8.1, §9.1, TC15):** the `messages` table had a nullable `linked txn id` with a `link basis`. A link was allowed "if a genuine link exists" or inside an explicitly labelled synthetic case. **Now:** a message is stored only as VICTIM_SUPPLIED evidence on a **case**, pasted by an investigator. The table has no transaction column, the API rejects a transaction field, and the system never matches identifiers in a message against traced accounts. That comparison is left to the investigator.
**Why.** The data has no messages at all, so any link would be invented, which Stage I already forbade. Removing the column altogether makes the rule impossible to break by accident, and a test proves it (TC15). The case is the natural owner: the victim's complaint and the victim's messages belong together.

## 5. DuckDB for the 5 million transactions (D7, D19)

**Stage I (§4.2, §5.6, Table 8.1):** MySQL holds a `transactions` table as "the single source of truth"; the graph service "builds the time-aware graph around the selected transaction". **Now:** the transactions live in a DuckDB file (`data/processed/fraudtrace.duckdb`, 548 MB) built by `make data`, opened read-only by the Python analytics service. MySQL holds only what investigators create: users, cases, trace runs, notes, decisions, messages, reports and the audit log. The transaction data remain the single source of truth; they are just stored in a different engine.
**Why.** HI-Small has 5 million rows, not 1,000 accounts. Loading it into MySQL through Spring Boot, or into one NetworkX graph in memory, would not fit an 8 GB laptop. A NetworkX graph of 5 M edges needs several GB, and the team's rule is that every laptop must run the project. DuckDB is a free, file-based analytical database (no server) with fast sorted lookups, and its memory can be capped (3 GB for the build, 4 GB for the API). The tracer asks DuckDB only for the transactions of accounts it actually reaches. NetworkX is still used, as Stage I planned, but only on the small traced subgraph for pattern detection. Every trace result is stored in MySQL with the data version, so a past trace can always be shown again exactly.

## 6. Alert queue → case queue (D16; O-B)

**Stage I (§4.1, §10.1, Table 8.1):** the investigator starts from a risk-ranked **alert queue** (`alerts` table), selects an alert, and a case is built around it. **Now:** the investigator starts from a **case queue**. A case is opened from a reported (APP fraud) transaction, either by an investigator or by the demo seed, and the queue can be sorted by the reported transaction's risk score, by date, status or origin.
**Why.** APP fraud reaches a bank as a *complaint* from a victim ("I paid this account and it was a scam"), not as an automated alert. The project's core (D1) is tracing from a reported transaction, so a case built around that report is the true starting point. An alert queue would also need the combined ranking that we decided not to build (§9). Every transaction still has a risk score, and the queue can be ordered by it, so ranking is kept without inventing an "alert" object.

## 7. REST endpoints renamed and extended (O-B)

Stage I Table 9.3 was marked "planned". The built endpoints follow from the case-centred workflow (§6) and from the split into separate notes and decisions. The full contract is in `docs/02_ARCHITECTURE.md` §4–5 and `docs/openapi-analytics.json`.

| Stage I (Table 9.3) | Built system | Why |
|---|---|---|
| `POST /api/auth/login` | same, plus `GET /api/auth/me` | the UI needs the current user's role |
| `GET /api/alerts` | `GET /api/cases` (filters, sort by risk or date), `POST /api/cases`, `PATCH /api/cases/{id}` | case queue (§6) |
| `GET /api/cases/{id}` | same | – |
| `POST /api/cases/{id}/trace` | `POST /api/cases/{id}/traces` (one stored run), `POST /api/cases/{id}/traces/sensitivity` (3 runs), `GET /api/traces/{id}`, `POST /api/traces/{id}/risk` | plural resource names; sensitivity as its own action; a stored run can be re-opened |
| `POST /api/cases/{id}/notes` (notes **and** decision) | `POST /api/cases/{id}/notes` and `POST /api/cases/{id}/decision` | a decision has an outcome, a rationale and a trace run, and its history is kept separately |
| `POST /api/cases/{id}/report` | `POST /api/cases/{id}/reports`, `GET /api/cases/{id}/reports`, `GET /api/reports`, `GET /api/reports/{id}/download` | reports are stored, listed and hash-checked on download |
| – | `POST /api/cases/{id}/messages`, `GET /api/transactions/search`, `GET /api/accounts/{key}/summary`, `/api/admin/users`, `/api/admin/audit` | message evidence (O1), transaction search (Stage I usability requirement), admin screens |
| FastAPI `POST /predict/message` | `POST /message/analyze` | it returns cues, identifiers and a score, not just a prediction |
| FastAPI `POST /predict/transaction` | `POST /risk/explain` | scores are computed once for all transactions by `make train`; the endpoint returns SHAP reasons for the requested ones |
| FastAPI `POST /graph/build` | removed | the trace builds its own small subgraph; no separate graph step exists |
| FastAPI `POST /trace` | same, plus `POST /trace/sensitivity`, `GET /transactions/{id}`, `GET /transactions/search`, `GET /accounts/{key}/summary`, `GET /health` | lookups and the data version needed by the backend |

The FastAPI service listens only on 127.0.0.1 and requires a shared internal key, so only the Spring Boot backend can call it (D41).

## 8. Database tables (D7, D44, D48)

**Stage I Table 8.1:** users, cases, transactions, messages, alerts, trace runs, trace paths, evidence, investigator notes, model versions, audit logs. **Now** (Flyway `V1__init.sql`, `V2__message_analysis.sql`): `users`, `cases`, `trace_runs`, `notes`, `decisions`, `message_evidence`, `reports`, `audit_log`.
**Why.** `transactions` moved to DuckDB (§5). `alerts` is not needed with a case queue (§6). `trace_paths` and `evidence` are replaced by storing each trace's complete result as JSON in `trace_runs`, together with its parameters, method and data/engine/model versions. That keeps every path, amount, pattern and assumption exactly as computed, which is simpler and more faithful than splitting it into rows. `model_versions` became version fields on every trace run and report, which is what auditability actually needs. `decisions` was split from notes, so that a decision has its own outcome, rationale and history. `reports` stores every generated PDF with its SHA-256 hash, checked again on every download. Notes, decisions, trace runs and audit rows are append-only: there is no edit or delete endpoint.

## 9. No combined "fusion" score (D16)

**Stage I (§9.6):** a fusion layer keeps the evidence separate, ranks alerts with a rule-based ordering, and *may* add a learned fusion model if it can be validated. **Now:** no combined score. The trace amounts, the patterns, the per-transaction risk score with its reasons, and the message evidence are shown side by side. The evidence-completeness checklist (Stage I §9.6) is built. The queue is ordered by the reported transaction's risk score.
**Why.** Stage I set the condition itself: a combined number "only after the method has been defined and validated". There is no ground truth for a combined case-level score: the data has no victims or messages, so it cannot be trained or tested. A weighted sum with hand-picked weights would look like a validated score without being one. Keeping the sources separate is exactly Stage I's first principle.

## 10. Tracing algorithm refinements (Stage I Alg. 9.3)

The engine implements Alg. 9.3's ledger-of-lots idea and its invariants. It matches an independent reference tracer on every benchmark case for all three methods (E1: 48/48 exact). The refinements:

- **D28: unresolved money is credited to the receiver.** Alg. 9.3 line 11 credited the receiver with `a* + (a − a* − u)`, leaving out the unresolved part `u`. We credit `a − a*`, which includes `u`, as non-victim money. Why: the receiver really received the whole amount `a`. If `u` is left out, its ledger is too small, and when it passes the money on, the same missing money is flagged as a shortfall a second time. The shortfall would be counted twice along a chain.
- **D30: risk features use strictly earlier minutes.** Stage I §9.3 allowed transactions with timestamp `≤ t`. We use only `< t`. Why: timestamps have minute resolution, so the order of two transactions in the same minute is unknown. Using same-minute transactions could leak information from a transaction that actually happened later. TC5 tests this.
- **D12: event heap instead of a full chronological scan.** The engine loads an account's transactions only when the account receives victim money. Why: scanning 5 M transactions per trace is too slow. The result is the same as Alg. 9.3's scan, and a test checks that equivalence.
- **D8: follow threshold and size cap.** Transfers carrying less than max(1 USD, 0.1 % of the reported amount) of victim money are not followed, and a trace stops growing at 300 accounts (marked "truncated"). Why: busy accounts would otherwise spread tiny "dust" amounts to hundreds of accounts and make the trace unreadable. The money left at these limits is reported, so conservation still holds.
- **D10: opening balance estimated.** Alg. 9.3 used an opening balance "if known". The data has no balances, so we estimate a lower bound from the account's earlier activity in the dataset (a "zero" option exists for comparison), shown as an assumption and a flag. Why: an account almost always held some money before the victim's payment arrived, and ignoring it would over-attribute.
- **D11: one USD amount per transaction.** Chains cross currencies, so every transaction gets one USD amount (rates derived from the data), used for both sending and receiving. Why: money is then conserved exactly along a chain.
- **D20: money sent back to the victim.** The victim's account is never traced into; money returned to it is reported as "returned to victim". Why: returned money is recovered, not laundered, and tracing the victim's own account would pull in unrelated activity.
- **D21: hop numbers** follow the reference tracer (set on first arrival, lowered if a shorter path appears later). Why: precise, testable semantics; Stage I's line 9 left this open.
- **D37/D39: flags and completeness.** Shortfalls, hop-limit, size-cap, estimated-balance and busy-account flags, with messages that say why (e.g. "Its balance before 1 Sep 2022 is not in the dataset"). Why: Stage I TC13 requires missing history to lower evidence completeness and be shown, not hidden.

## 11. Pattern detection (D13, D24, D26, D40, D51)

**Stage I (§9.4):** fan-out, fan-in, cycle, split-and-merge (Alg. 9.2), thresholds "tuned on validation data". **Now:** the same four (Alg. 9.2 as written), plus **RAPID_PASS_THROUGH**: an account passes on at least 80 % of the victim money it received within 24 hours. Fixed thresholds: ≥ 3 counterparties in 24 h, cycles up to 6 transfers, ≥ 2 split-merge branches. Patterns are found on the traced edges only.
**Why.** "Money in, money out fast" is the defining behaviour of a mule account, and it is easy to explain. Tuning thresholds needs labelled patterns that a single victim payment can reach. Our evaluation (E3) showed that some IBM typologies (fan-in, stack, gather-scatter) cannot be seen at all from one victim payment. Tuning on the evaluation attempts would have made the numbers dishonest (D51), so the thresholds are standard, documented values. Patterns on traced edges only means a pattern is always about the victim's money. All patterns are labelled *leads, not proof*, as Stage I asked.

## 12. Test cases (D9, D32, D52)

TC1–TC17 keep their Stage I IDs and are automated (pytest, JUnit, Vitest, Playwright). Changes:
- **TC11:** "poison taint 15,000" becomes "Suspected-first 15,000" (§2); Proportional 10,000 and FIFO 5,000 are unchanged (benchmark case B02).
- **TC2/TC3:** Stage I expected a high score for a KYC-threat SMS and a low score for a genuine bank alert. With the UCI-trained baseline, the *score* does not separate them, but the *cues* do. The tests now check the cues, and E6 reports the score's failure as a known limitation (D52).
- **TC15:** tightened. Stage I allowed a message–transaction link in a labelled synthetic case. Now no link of any kind exists (§4).
- **Added:** 15 hand-built tracing cases B01–B15 with answer keys from an independent reference tracer (incl. Stage I's TC7 fan-in as B15), a per-account check "attributed sent ≤ attributed received" (Stage I §9.5.2), backend validation of every analytics response (Stage I §5.5), label-leak tests, and an end-to-end browser test (D32).

## 13. Risk model (D14, D42, D43)

**Stage I (§9.3):** XGBoost or LightGBM with the features of Table 9.1, compared with a rule and logistic regression. **Now:** XGBoost only. The Table 9.1 features are all there (amount deviation, new payee, velocity, pass-through, prior activity, counterparty counts) plus hour of day and cross-bank/cross-currency flags. Trained on 1–6 Sep, validated on 7–8 Sep and tested once on 9–10 Sep. Two comparison models: *A* adds the payment format, and *B2* drops "time since first seen". The deployed model *B* has no payment format.
**Why.** One boosting library is enough and is easier to explain; LightGBM would add nothing the comparison needs. In this simulator, 83 % of laundering uses one payment format (ACH), a simulator artefact that a model would learn as a shortcut. So the deployed model excludes it, and model A shows how much that shortcut is worth. B2 shows that "time since the account first appeared in the data" is a second artefact, because the dataset starts on 1 Sep. Both are reported honestly in E4. Only the first 10 days are used because normal traffic in the file stops after about 10 Sep.

## 14. Evaluation (D50; Stage I Table 10.3)

| Stage I planned | Done as |
|---|---|
| SMS classifier: precision, recall, F1, PR-AUC, false positives on genuine bank messages | E6: all metrics on the UCI test split, plus 10 hand-written Indian messages (qualitative) |
| Transaction model vs rule and logistic regression | E4: PR-AUC, ROC-AUC, precision/recall at top 0.5 % and 1 %, precision@100 per day; SHAP charts; two artefacts explained |
| Graph detection vs labelled scenarios | Benchmark tests (TC7, TC8) and E3: detection per typology on the 370 attempts, a "ceiling" of what is reachable, false leads on 210 normal transactions |
| Fund tracing: path correctness and amount reconciliation per method | E1: 48/48 exact against answer keys, conservation 100 %; **new:** E2 chain recovery on 370 attempts with a naive-BFS baseline and a window/hop sensitivity check |
| Explainability: SHAP additivity, cited IDs exist, deletion tests for text | SHAP additivity and cited-ID tests (TC14); the text deletion test was not needed (the baseline's explanation is its own coefficients) |
| End-to-end: response time, evidence completeness, task success | E5: latency and report time on the dev laptop; evidence completeness in every trace; **task-success study (E7) not run** (optional O3) |

## 15. Simulated victim payments (D38, D46)

**Stage I:** a case starts from a reported transaction. **Now:** the same, but the dataset has no victims: laundering in AMLworld starts with money already inside the mule network. For demo cases and evaluation, each attempt gets a *simulated victim payment*: an ordinary payment, from an account in no attempt, into the attempt's first account in the 5 days before it starts. If none exists, the attempt's first transfer is used. This is clearly stated as a **simulation assumption** in the UI, the results and the report. The engine does not use it, and the ground truth stays hidden from investigators.
**Why.** Without a victim there is nothing to "report", and the investigator workflow could not be demonstrated or evaluated. The rule picks a payment that could plausibly have funded the attempt. A first version picked other mule accounts as "victims", which was found and corrected (D46).

## 16. Versions, platform and hardware (D18, D33, D34, D35)

**Stage I (Tables 5.1, 5.2):** Java 17+, Spring Boot 3, Python 3.10+, Windows 10/11 or Ubuntu 22.04, Docker optional, Intel/AMD with an optional NVIDIA GPU. **Now:** Java 21 LTS, **Spring Boot 3.5.16**, Python 3.11, Node 26 LTS, MySQL 8.4 LTS. Development is on a MacBook Air M4 (16 GB). Teammates on Windows use WSL2 with Ubuntu 24.04, and DuckDB memory caps keep it working on 8 GB laptops. No Docker, no GPU; PyTorch and Hugging Face are not needed (§3).
**Why.** Spring Boot 3.5.16 is the last 3.x line, which keeps the "Spring Boot 3" of Stage I. The newer Spring Boot 4 would have changed many tutorials and libraries the team relies on. The 3.x line is past free open-source security support, which is acceptable for a local academic demo that is never deployed publicly (stated in the README). Java 21 is the current long-term-support version and meets "17+". Docker was dropped to save memory and disk on 8 GB laptops; MySQL is installed with Homebrew or apt instead. All versions are pinned and listed in the README, so every laptop gets the same build.

---
*Source of truth for every entry: `docs/DECISION_LOG.md`. The specification documents in `docs/` (01–07) describe the system as built.*
