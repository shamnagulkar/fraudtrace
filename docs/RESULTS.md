# FraudTrace: evaluation results (M10)

This is the results chapter in readable form. Every number comes from `make eval`, which writes the full tables (CSV + markdown with captions) and charts to `results/`; the file names are given under each experiment. The definitions follow `docs/06_TESTING_AND_EVALUATION.md` §2; decisions made while evaluating are in D50 of the decision log.

## Setup

| | |
|---|---|
| Data | IBM Transactions for Anti-Money Laundering (AMLworld), **HI-Small**: 5,078,345 transactions, 1–18 Sep 2022, 370 named laundering attempts in 8 typologies. **Synthetic** data. |
| Data version | `fa774011aab4…` (SHA-256 of the build; the same after every rebuild, checked in E5) |
| Engine | tracing engine 1.0.0; risk model `risk-B-11c2b2d73046` |
| Default trace parameters | Proportional, window 120 h, hop limit 6, follow threshold max(1 USD, 0.1 % of the reported amount), at most 300 accounts, estimated opening balance |
| Hardware | MacBook Air, Apple M4 (10 cores), 16 GB RAM, macOS 15.6.1; Python 3.11.18, Java 21.0.13 |
| Reproduce | `make eval` (about 3 min; needs `make data`, `make train` and, for E6, `make train-message`), or from the raw CSVs `make reproduce`. Two runs of E1–E4 gave byte-identical tables; only the E5 timings vary. |

**The simulated victim (applies to E2 and E3).** The dataset has no victims: every attempt starts with money already inside the mule network. To evaluate a victim-side tracer, each attempt gets a *simulated victim payment*: an ordinary payment (not labelled, from an account in no attempt) into the attempt's first sender in the 120 h before the attempt starts. Rule `inflow_ge_first` takes the latest such payment at least as large as the first laundering transfer, `inflow_largest` the largest one otherwise, and `fallback_start` uses the attempt's own first transfer when there is none (03 §7, D38, D46). This is a **simulation assumption**: the results say how well FraudTrace follows money that enters an attempt this way, not how real victims' money moves.

| Typology | inflow_ge_first | inflow_largest | fallback_start | total |
|---|---|---|---|---|
| Bipartite | 22 | 13 | 14 | 49 |
| Cycle | 19 | 12 | 23 | 54 |
| Fan-in | 11 | 19 | 10 | 40 |
| Fan-out | 12 | 25 | 11 | 48 |
| Gather-scatter | 7 | 29 | 15 | 51 |
| Random | 14 | 19 | 8 | 41 |
| Scatter-gather | 12 | 17 | 15 | 44 |
| Stack | 16 | 17 | 10 | 43 |
| **All** | **113** | **151** | **106** | **370** |

(`results/e2_rule_counts.md`)

---

## E1 Attribution correctness on the benchmark

**Question.** Does the production engine compute exactly the amounts it should?

**Method.** 16 hand-built cases (B01–B15; B07 has two variants) × 3 allocation methods = 48 traces. Each is compared with an answer key produced by an independent, deliberately simple reference tracer (`benchmark/reference/ref_tracer.py`): held amount per account, every exit bucket, every traced and exit edge (observed / attributed / unattributed / unresolved amount and hop), the expected patterns and flags, with tolerance 1e-6. The answer keys were never edited.

**Result.** 48 / 48 exact matches (100 %). Money conservation PASS on 48 / 48 traces, and every per-edge invariant holds. (`results/e1_benchmark.md`)

How the methods differ on three cases (USD; same transactions and parameters, only the allocation assumption changes):

| Case | Situation | Proportional | FIFO | Suspected-first |
|---|---|---|---|---|
| B02 mixed balance | A held 10,000 of its own, received 20,000 from the victim, sent 15,000 to B | A 10,000 · B 10,000 | A 15,000 · B 5,000 | A 5,000 · B 15,000 |
| B10 downstream mixing | B received 1,000 victim money and 3,000 other money, then sent 2,000 to C | B 500 · C 500 | C 1,000 | C 1,000 |
| B11 below threshold | B held 99,000, received 1,000 from the victim, sent 50 to C | B 999.50 (0.50 not followed: below the 1 USD threshold) | B 1,000 | B 950 · C 50 |

(`results/e1_method_differences.md`)

**What this means.** The engine does exactly what the specification says, including the corner cases (opening balances, mixing, thresholds, hop and size limits, money returned to the victim), and it never creates or loses money. The B02 row is the key point for the investigator: the *same* transactions put 5,000, 10,000 or 15,000 of the victim's money in account B depending on an assumption that nobody can verify. That is why FraudTrace shows amounts as a range across methods (sensitivity) instead of a single "true" number. E1 checks correctness against a specification; it says nothing about how often that specification finds the right accounts on real data (that is E2).

---

## E2 Chain recovery on the 370 laundering attempts

**Question.** Starting from the simulated victim payment, how much of the laundering chain does FraudTrace show, and how large is the trace an investigator must read?

**Ground truth.** For each attempt, the attempt's own transactions that are *reachable* from its entry account at the source time by time-respecting paths (each next transfer later than the previous one), computed by a separate simple sweep with no window, hop limit or amounts. This is the most any forward tracer could hope to find from that source. 1,958 reachable transactions in total.

**Metrics** (per attempt, then averaged over attempts): *edge recall* = reachable attempt transactions shown as traced edges ÷ reachable ones; *account recall* = the same for accounts; *trace size* = accounts and traced edges; *laundering share* = traced edges labelled laundering ÷ all traced edges; *attributed share* = attributed USD on the attempt's own edges ÷ attributed USD on all traced edges. **Baseline:** naive BFS, which follows every outgoing transaction (time-respecting, same 120 h window and hop limit 6) with no amounts, threshold or size cap.

| Method (default parameters) | Edge recall | Account recall | Recall = 1 | Accounts: median / p90 / max | Edges: median / p90 / max | Laundering share | Attributed share |
|---|---|---|---|---|---|---|---|
| **Proportional (default)** | **0.551** | **0.690** | 38.6 % | 3 / 8 / 41 | 6.5 / 24 / 130 | 0.501 | 0.489 |
| Suspected-first | 0.486 | 0.689 | 33.0 % | 3 / 8 / 46 | 5 / 19 / 109 | 0.474 | 0.445 |
| FIFO | 0.321 | 0.563 | 19.5 % | 2 / 5 / 27 | 2 / 10 / 63 | 0.516 | 0.455 |
| Naive BFS (baseline) | 0.825 | 0.861 | 69.2 % | 6 / 28 / 687 | 20 / 124 / 2,939 | – | – |

370 attempts per row; no trace hit the 300-account cap. Laundering and attributed share are averaged over the traces that have at least one traced edge beyond the source (328 for Proportional). Pooled over all transactions instead of averaged per attempt, Proportional finds 648 of 1,958 reachable transactions (33 %): large attempts are recovered less well than small ones. (`results/e2_by_method.md`, chart `results/e2_trace_size_vs_bfs.png`)

By typology (Proportional):

| Typology | Attempts | Edge recall | Account recall | Median accounts |
|---|---|---|---|---|
| Bipartite | 49 | 0.918 | 0.959 | 3 |
| Stack | 43 | 0.721 | 0.843 | 3 |
| Fan-in | 40 | 0.700 | 0.875 | 3 |
| Random | 41 | 0.558 | 0.671 | 3 |
| Cycle | 54 | 0.523 | 0.731 | 3 |
| Fan-out | 48 | 0.340 | 0.451 | 3 |
| Gather-scatter | 51 | 0.337 | 0.515 | 4 |
| Scatter-gather | 44 | 0.337 | 0.506 | 3.5 |

By victim-payment rule (Proportional): `inflow_ge_first` 0.612 edge recall (113 attempts), `inflow_largest` 0.471 (151), `fallback_start` 0.600 (106). (`results/e2_by_typology.md`, `results/e2_by_rule.md`, `results/e2_by_typology_method.md`, chart `results/e2_edge_recall_by_typology.png`)

**Why reachable transactions were missed** (Proportional, counts of transactions, first matching reason): after the 120 h window 334 · the sender was never reached by the trace 546 · the sender was reached but the transfer carried no victim money under this method 364 · below the follow threshold 39 · money sent back to the victim 15 · hop limit 11 · size cap 0. (`results/e2_miss_reasons.md`)

**Parameter sweep: a sensitivity check, not a tuning step** (Proportional; 370 attempts per setting):

| Window \ hop limit | 3 | 6 | 10 |
|---|---|---|---|
| 24 h | 0.290 (p90 4 accounts) | 0.292 (4) | 0.292 (4) |
| 72 h | 0.443 (5) | 0.459 (7) | 0.462 (7) |
| **120 h** | 0.529 (6) | **0.551 (8)** default | 0.560 (8) |
| 168 h | 0.551 (7) | 0.575 (9) | 0.584 (10) |

Mean edge recall; in brackets the 90th percentile of accounts per trace. (`results/e2_sweep.md`, chart `results/e2_sweep.png`)

**What this means.** With the defaults, FraudTrace shows on average just over half of the laundering chain a perfect forward tracer could reach (55 %) and 69 % of the accounts, in a trace that is small enough to read (median 3 accounts, 90 % of traces at most 8). Naive BFS finds more (83 %) because it follows everything, but it shows twice as many accounts at the median, 3.5× more at the 90th percentile and up to 687 accounts, and it cannot say how much of the victim's money is where. On this sparse synthetic graph the BFS is less explosive than feared, so the honest summary is: *the amount-aware trace gives up about a third of the recall of BFS to be about 3–5× smaller and to put a defensible USD amount on every edge.*

Where recall is lost is informative. A quarter of the misses (334 of 1,310) happen after the 120 h window (attempts that last longer). Most of the rest are a direct consequence of following *amounts*: when a mule account already held other money, Proportional allocation sends only part of the victim's money down each transfer, and transfers that carry none of it are not followed. Fan-out, scatter-gather and gather-scatter suffer most because they split the money into many small parts. FIFO is clearly worst (0.32): in these data mule accounts often hold older money, and FIFO assumes that leaves first. About half of the traced edges are labelled laundering, and about half of the attributed amount sits on the attempt's own edges: a trace is not a list of mules, it mixes in legitimate accounts that genuinely received diluted victim money, which is why a person must review it.

The sweep is a **sensitivity check**: it asks whether the results depend strongly on the window and hop limit that were fixed before the evaluation (D8), not which values score best. They do not: recall rises steadily but slowly with the window (168 h with hop limit 6 gives 0.575 instead of 0.551, +0.024, for about one more account at the 90th percentile), and hop limits above 6 add almost nothing (+0.009 at 120 h) because few traces go that deep. Only very short windows (24 h) clearly hurt. **The defaults stay at 120 h and hop limit 6** (team decision, D51): picking the best cell of this table would fit the defaults to the same 370 attempts they are evaluated on, and the gain would be within what such in-sample fitting can produce.

---

## E3 Pattern detection

**Question.** When a trace covers a laundering attempt, does FraudTrace flag the structure the attempt was built with, and how often does it flag patterns on normal money?

**Method.** On the E2 traces (default parameters). Expected pattern per typology (04 §3): fan-out → FAN_OUT; fan-in → FAN_IN; cycle → CYCLE; scatter-gather and stack → SPLIT_MERGE; gather-scatter → FAN_IN and FAN_OUT at the same account; bipartite and random have none. *Detected* = the expected pattern is in the trace and involves at least one attempt account. *Ceiling* = the same detector run on what a perfect tracer could show from this source (the source plus the attempt's reachable transactions). *False leads* = patterns in 210 traces that start from transactions with no laundering: the 10 negative-control demo cases and 200 random normal transactions (non-self, unlabelled, accounts in no attempt; seed 2026).

| Typology | Expected | Detected | Present in the reachable attempt (ceiling) | Detected when present |
|---|---|---|---|---|
| Fan-out | FAN_OUT | 0.167 | 0.562 | 0.296 |
| Cycle | CYCLE | 0.185 | 0.370 | 0.400 |
| Scatter-gather | SPLIT_MERGE | 0.159 | 0.705 | 0.226 |
| Fan-in | FAN_IN | 0.000 | 0.000 | – |
| Stack | SPLIT_MERGE | 0.000 | 0.000 | – |
| Gather-scatter | FAN_IN + FAN_OUT, same account | 0.000 | 0.000 | – |
| **All six** | | **0.089** | 0.279 | 0.295 |

By method: Proportional 0.089, Suspected-first 0.079, FIFO 0.018. (`results/e3_detection_by_typology.md`, `results/e3_detection_by_method.md`, chart `results/e3_detection_by_typology.png`)

| Traces | Any pattern | Patterns per trace | FAN_OUT | CYCLE | SPLIT_MERGE | RAPID_PASS_THROUGH |
|---|---|---|---|---|---|---|
| 210 normal transactions (false leads) | 21.9 % | 0.30 | 1.9 % | 0.5 % | 0.0 % | 21.4 % |
| 370 attempt victim payments (patterns on attempt accounts) | 68.1 % | 1.55 | 15.1 % | 21.4 % | 2.4 % | 44.9 % |

No FAN_IN appeared in either group. (`results/e3_false_leads.md`, chart `results/e3_false_leads.png`)

**What this means.** The typology-specific detection rate is low: 9 % overall, 16–19 % for fan-out, cycle and scatter-gather. Two separate reasons explain it, and the ceiling column separates them.

1. *Structural limits of tracing from one victim payment.* For fan-in, stack and gather-scatter the expected pattern is **never** present in what a forward trace from one victim payment can reach (ceiling 0 %). A fan-in collects money from many senders, but only one of them carries this victim's money; the "gather" half of gather-scatter is invisible for the same reason. In HI-Small a STACK attempt turned out to be a set of disjoint parallel chains, so from one entry account there is nothing to split and re-merge. The 04 §3 mapping assumed connected layers; that assumption does not hold in this data. No forward tracer could find these patterns from a single source, so they are not detector failures.
2. *Recall.* Where the pattern is reachable, FraudTrace finds it in 23–40 % of attempts, because a pattern needs several of its transfers in the trace and E2 shows that, under amount-based allocation, many of them carry no victim money.

**The most useful E3 signal is this one: 68 % of attempt traces show a pattern on an attempt account, against 22 % of normal traces.** Whatever its type, a pattern is about three times as likely when the money is being laundered, so patterns do carry signal as *leads*. The structural patterns (fan-out, cycle, split-merge) are rare on normal money (at most 1.9 %), so when one appears it is worth a look. RAPID_PASS_THROUGH is the noisy one: it fires on 21 % of normal traces, because ordinary accounts also pass most of an incoming payment on within a day. That is why the UI and report call every pattern a *lead, not proof*.

**Rule changes are future work, not part of this version.** The findings suggest changes: a different expected pattern for STACK, a stricter rapid pass-through rule (a higher share or a shorter interval), detection of fan-in across several victim reports of the same case. None of them was made, because changing the rules now, after seeing these results, would be tuning on the evaluation data, and the numbers above would no longer be an honest test. They are listed under future work below.

---

## E4 Transaction risk model

**Question.** How well does the risk score rank laundering transactions, and what is it really learning?

**Method.** Train 1–6 Sep, validation 7–8 Sep (early stopping and the choice from a 12-point grid), test 9–10 Sep, used once. 845,157 non-self transactions in the test days, of which 954 are labelled laundering (0.113 %). Features use only strictly earlier transactions. B (no payment format) is the deployed model; A (with payment format) and B2 (B without `sender_account_age_min`) are comparisons. `make eval` re-fits A, B2 and logistic regression with the settings `make train` chose on the validation days and checks that every test PR-AUC is identical to `make train`'s (it is).

| Model (test 9–10 Sep) | PR-AUC | ROC-AUC | Precision / recall at top 0.5 % | Precision / recall at top 1 % | Precision@100, day 9 / 10 |
|---|---|---|---|---|---|
| Rule baseline (new payee AND amount > 3× the sender's mean) | 0.008 | 0.555 | 0.100 / 0.441 | 0.050 / 0.441 | 0.35 / 0.35 |
| Logistic regression (B features) | 0.018 | 0.937 | 0.008 / 0.036 | 0.019 / 0.170 | 0.04 / 0.01 |
| XGBoost A (with payment format) | 0.366 | 0.975 | 0.136 / 0.603 | 0.076 / 0.676 | 0.87 / 0.81 |
| **XGBoost B (deployed)** | **0.346** | **0.956** | **0.129 / 0.572** | **0.074 / 0.653** | **0.86 / 0.77** |
| XGBoost B2 (B without account age) | 0.133 | 0.964 | 0.073 / 0.324 | 0.059 / 0.526 | 0.42 / 0.51 |

(`results/e4_risk_metrics.md`, chart `results/e4_pr_curves.png`)

Global SHAP importance of B (mean |SHAP| on 20,000 test transactions): `is_new_payee` 1.99, `log_amount_usd` 1.00, `sender_out_count_24h` 0.36, `sender_distinct_receivers_24h` 0.33, `amount_vs_sender_mean` 0.32, `sender_account_age_min` 0.31, … (`results/e4_shap_global.md`, charts `results/e4_shap_global_B.png`, `results/e4_shap_global_A.png`). Three explanations chosen by rank, not by hand (highest-, middle- and lowest-scored laundering transaction): `results/e4_examples.md`. The lowest-scored one (score 0.012) shows what the model misses: a payment that looks like ordinary activity.

**Two simulator artefacts.**

- *Payment format (A vs B).* In the training days 83 % of all laundering is ACH, and an ACH payment is 30–40× more likely to be laundering than a cash, cheque or card payment (`results/e4_payment_format_artefact.md`). In model A, `format_ach` is the single most important feature (mean |SHAP| 1.72). This is how the simulator generates laundering, not a property of real fraud, so A is not deployed. Removing the format costs little (PR-AUC 0.366 → 0.346): the behavioural features recover most of the signal.
- *Time since the sender first appears in the data (B vs B2, D43).* The dataset starts on 1 Sep, so this feature measures how recently the account *appeared in the simulation*, not its real age. 8.8 % of laundering senders appeared less than a day earlier, against 0.7 % of other senders, and 6.7 % of laundering transactions are the sender's first transaction against 0.6 % (`results/e4_account_age_artefact.md`). Without the feature, PR-AUC falls from 0.346 to 0.133. Much of B's ranking power at the top therefore comes from "a new account that pays a new payee", which is probably how the simulator creates mule accounts. A real bank knows the true account opening date, so we cannot claim this result transfers.

**What this means.** As a ranking for a daily review queue the deployed model is useful *on this data*: of the 100 highest-scored transactions per test day, 77–86 are laundering, against a base rate of 0.11 %, and the top 1 % of scores contains 65 % of all laundering. A simple rule catches 44 % of laundering in a small flagged set but is far less precise at the top. Logistic regression shows why PR-AUC matters on rare events: its ROC-AUC (0.94) looks good, but its top of the list is mostly normal payments (PR-AUC 0.018). Both artefacts mean the absolute numbers are optimistic for real banking. This is the reason the score is only *supporting evidence* next to an edge and never changes tracing or amounts (CLAUDE.md rule 7). Ordinary large or new-payee payments from established senders are mostly *not* pushed to the top (TC6: 3.3 % of them land in the top 1 %).

---

## E5 Performance on the development laptop

**Hardware:** MacBook Air, Apple M4 (10 cores), 16 GB RAM, macOS 15.6.1; DuckDB memory capped at 4 GB for the API and 3 GB for the build (rule 9). The analytics service and the demo backend were running but idle during the measurements.

| Measurement (100 fixed sources: 50 simulated victim payments + 50 random transactions) | p50 | p95 | max | Target |
|---|---|---|---|---|
| Trace request, default parameters, patterns included | 9.6 ms | 30 ms | 49 ms | NFR1: p95 ≤ 5 s |
| Sensitivity (3 methods) | 25 ms | 65 ms | 111 ms | |
| Risk explain, 100 edges in one request (20 repeats) | 19 ms | 20 ms | 20 ms | |
| Risk explain, one edge per request (100 requests) | 3.3 ms | 3.7 ms | 4.0 ms | |
| Report: collect inputs (risk reasons of all edges + source record) | 8.3 ms | 17 ms | 25 ms | |
| Report: PDF rendering with sensitivity, notes, decision | 1.9 ms | 5.1 ms | 12 ms | NFR3: ≤ 5 s |

Exact values in `results/e5_latency.md` (chart `results/e5_latency.png`). The trace timings match M4's `make latency` (p95 29.7 ms). The PDF rendering of the largest trace the parameter bounds allow (1,000 accounts, 5,000 transfers) takes about 0.5 s (`ReportPdfTest`).

| | |
|---|---|
| NFR4 reproducibility: the same trace run twice | identical result for 100 / 100 sources |
| DuckDB build from the raw CSVs | 7.4 s, peak memory 2.4 GB (whole process) |
| DuckDB file | 548 MB after `make data`, 959 MB with the risk features and scores |
| Fresh build vs the live database | same data version |
| Report PDF | median 5 pages / 9 KB, max 7 pages / 19 KB |

(`results/e5_other.md`)

**What this means.** Every interactive step is far inside its target: a trace takes tens of milliseconds, not seconds, and a full report including its data collection takes under 25 ms of work. This comes from the design choices: DuckDB with sorted, indexed edge tables, and a tracer that only reads the accounts it activates instead of loading 5 million transactions into a graph. The whole database builds in under 10 s and peaks at 2.4 GB, so it fits the team's 8 GB laptops. The caveat: these 100 traces are small (median 2 accounts, max 12), because the default threshold and window keep traces focused. Larger traces scale roughly linearly, and the 300-account cap bounds the worst case.

---

## E6 Scam-message checker (optional O1)

**Question.** Can a simple, free text model help an investigator judge a message the victim received?

**Method.** TF-IDF word 1–2 grams + logistic regression (04 §5), trained on the **UCI SMS Spam Collection**: 5,574 English SMS, of which 403 exact duplicates were removed before a stratified 80/20 split (seed 2026), giving 4,136 training and 1,035 test messages (131 spam). Settings were fixed before evaluation; the test split was used once. **The data is spam vs ham** (mostly UK marketing and premium-rate texts vs personal chat), **not scam-specific and not Indian bank messages.** `make eval` checks that refitting gives the same model as `make train-message` (it does).

| UCI test split (spam = positive) | Precision | Recall | F1 | PR-AUC | ROC-AUC | False positives | False negatives |
|---|---|---|---|---|---|---|---|
| Threshold 0.5 (the model's decision) | 0.932 | 0.939 | 0.935 | 0.973 | 0.990 | 9 of 904 ham | 8 of 131 spam |
| Threshold 0.7 (LIKELY_SCAM band) | 0.991 | 0.863 | 0.922 | 0.973 | 0.990 | 1 | 18 |

6.5 % of test messages fall in the UNCLEAR band (0.3–0.7). The false positives are short personal texts with "call now", "free" or "txt" (`results/e6_error_examples.md`, chosen by rank). The regex cues fire on 40.5 % of spam and 0.9 % of ham; on UK spam they mainly see prizes, links and urgency (`results/e6_cue_rates.md`). (`results/e6_message_metrics.md`, chart `results/e6_pr_curve.png`)

**Ten hand-written Indian-context messages: a qualitative check, not counted in any metric** (written before E6 was run; nothing was tuned on them):

| | Message | Cues (shown 1st) | Identifiers (shown 2nd) | Score (shown last) | Band |
|---|---|---|---|---|---|
| H1 | KYC update, account "blocked today" | link, urgency, account threat | URL | 0.63 | unclear |
| H2 | UPI collect "cashback", enter UPI PIN | credential request, prize/refund, payment request | – | 0.79 | likely scam |
| H3 | Fake "customer care" asks for the OTP | credential request | phone | 0.61 | unclear |
| H4 | Courier redelivery fee within 24 h | link, urgency, payment request | URL | 0.42 | unclear |
| H5 | KBC lottery, "processing fee" to a UPI ID | prize/refund, payment request | UPI ID, phone | 0.96 | likely scam |
| G1 | Genuine HDFC OTP alert ("do not share") | none | card number | 0.66 | unclear |
| G2 | Genuine SBI credit alert | none | a/c number, UPI reference | 0.68 | unclear |
| G3 | Genuine ICICI debit alert | none | a/c number | 0.75 | **likely scam** |
| G4 | Genuine credit-card bill reminder | none | – | 0.49 | unclear |
| G5 | Genuine "never share your PIN" warning | none | – | 0.53 | unclear |

(`results/e6_indian_messages.md` has the full texts.)

**What this means.** On the data it was trained on, the checker is very good (F1 0.94, PR-AUC 0.97). On Indian bank messages **the score does not work** (a known limitation, D52): the five scams average 0.68 and the five genuine alerts 0.62. Three of the five scams (H1, H3, H4) score lower than most of the genuine alerts, and a genuine ICICI debit alert is called "likely scam", because genuine bank alerts share words with UK marketing spam ("your", "call", numbers, amounts). The **cues do work** on this small set: every scam raised at least one cue (two or three for most) and no genuine alert raised any, including the alert that says "do not share this OTP". The identifiers (links, UPI IDs, phone and account-like numbers) give the investigator something concrete to check against the trace by hand. This is why the UI and report show cues first, identifiers second and the score last with its caveat. Ten messages written by the team prove nothing statistically; a real evaluation needs a labelled Indian scam-SMS dataset (future work). The checker is supporting evidence about a message, never about a transaction, and nothing links the two automatically (TC15).

---

## Limitations

1. **Synthetic data.** All results are on a simulator's output. The laundering patterns, the ACH share and the account "ages" are artefacts of how IBM's simulator works; numbers will be different, and probably worse, on real bank data.
2. **The victim is simulated.** E2/E3 start from a payment chosen by a rule (D38/D46) because the data has no victims. In 106 of 370 attempts no ordinary inflow existed and the attempt's own first transfer plays the victim. Real APP-fraud victims pay mules directly and may be easier or harder to trace.
3. **The ground truth is an upper bound, not a definition of correct.** "Reachable" ignores amounts, so it includes transfers that, by any allocation, may carry none of the victim's money. Recall against it understates how well the *money* is followed, and no method can reach 100 %.
4. **No balances before 1 Sep 2022.** Opening balances are estimated as a lower bound, so in some traces accounts appear to send more than they hold (the UNEXPLAINED_SHORTFALL flag). This affects every method.
5. **Defaults were chosen before the evaluation** (D8) and kept after it (D51). The sweep is a sensitivity check only; any change based on it would be fitted to these same 370 attempts.
6. **Pattern mapping.** The 04 §3 typology mapping does not fit how HI-Small encodes STACK (parallel chains), and fan-in / gather-scatter cannot be seen from a single victim payment. E3's typology detection rate therefore understates what the detector does on structures it *can* see.
7. **Pattern thresholds were not tuned,** and RAPID_PASS_THROUGH is noisy on normal money (21 % of normal traces).
8. **E5 measures one laptop**, with services running in the background, and excludes the network hop between browser, Spring Boot and FastAPI (a few milliseconds on localhost).
9. **Message checker (E6)** is trained on UK spam vs personal SMS, not on scam messages, and its score does not transfer to Indian bank messages; only the cues were checked on Indian messages, and only on ten hand-written ones.
10. **Optional experiment not run:** E7 (usability study, optional O3).

## Future work (not done, to keep the evaluation honest)

These follow from the results, but were deliberately **not** applied to the code, because changing rules after seeing the evaluation would be tuning on the evaluation data. A later version should make them and evaluate on data it was not designed on (for example another AMLworld set such as HI-Medium).

1. **STACK mapping.** In HI-Small a STACK attempt is a set of parallel chains, so SPLIT_MERGE cannot appear from one entry account. A better expected pattern would be "a chain of fixed length with similar amounts" (E3).
2. **Rapid pass-through noise.** 21 % of normal traces show it. A higher pass-through share, a shorter interval, or a minimum amount could make it more specific (E3).
3. **Fan-in and gather-scatter** can only be seen when several victims' payments are traced together: a "multi-source case" that traces all reported payments of one scam at once (E3).
4. **Window.** Longer windows gain a little recall (E2 sensitivity check); a case-level option "extend the window" could let the investigator widen one trace instead of changing the default.
5. **Risk model features** that do not depend on when an account appears in the simulation (E4).
6. **An Indian scam-SMS dataset** (labelled KYC, UPI, OTP, courier and lottery scams alongside genuine bank alerts) to train and evaluate the message checker properly; until then only the cues are useful on Indian messages (E6). Cue patterns could then also be measured rather than hand-written.

## Files

| Experiment | Tables | Charts |
|---|---|---|
| E1 | `e1_benchmark`, `e1_method_differences`, `e1_summary.json` | – |
| E2 | `e2_by_method`, `e2_by_typology`, `e2_by_rule`, `e2_by_typology_method`, `e2_rule_counts`, `e2_miss_reasons`, `e2_sweep`, `e2_attempts.csv` (per attempt), `e2_summary.json` | `e2_edge_recall_by_typology.png`, `e2_trace_size_vs_bfs.png`, `e2_sweep.png` |
| E3 | `e3_detection_by_typology`, `e3_detection_by_method`, `e3_false_leads`, `e3_negative_traces.csv`, `e3_summary.json` | `e3_detection_by_typology.png`, `e3_false_leads.png` |
| E4 | `e4_risk_metrics`, `e4_shap_global`, `e4_payment_format_artefact`, `e4_account_age_artefact`, `e4_examples`, `e4_summary.json` | `e4_pr_curves.png`, `e4_shap_global_B.png`, `e4_shap_global_A.png` |
| E5 | `e5_latency`, `e5_other`, `e5_summary.json` | `e5_latency.png` |
| E6 | `e6_message_metrics`, `e6_error_examples`, `e6_cue_rates`, `e6_indian_messages`, `e6_summary.json` | `e6_pr_curve.png` |

All tables are in `results/` as `.csv` and `.md`; each markdown table starts with a caption that states the data version, parameters, method and item counts.
