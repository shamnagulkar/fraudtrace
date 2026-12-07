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

## OPEN
- **O-B** Tell the guide/examiners about the changes from Stage I: AMLSim → AMLworld (D6), poison → suspected-first (D9), DistilBERT → baseline first (D15), message module optional (D3), DuckDB added (D7). Suggested framing: "design refinements after data validation, documented in a decision log".
