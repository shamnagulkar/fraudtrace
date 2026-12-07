# 01 — Project Requirements

## 1. Problem statement
Given a reported Authorised Push Payment (APP) fraud transaction, FraudTrace traces the movement of funds forward across multiple (mule) accounts. It detects mule-network patterns such as split-and-merge, fan-out, fan-in and cycles. It reports how much of the victim's money is **observed**, **attributable** or **unresolved** under explicit, selectable assumptions. Every conclusion is linked to the exact transaction records. The final decision is always made by a human investigator.

## 2. Users and roles
| Role | Can do |
|---|---|
| INVESTIGATOR | View case queue, open/create cases, search transactions, run traces, view evidence, add victim-supplied message, add notes, record decision, generate report |
| ADMIN | Everything above + manage users + view audit log |

## 3. Scope

### 3.1 MVP (must be delivered)
| ID | Feature |
|---|---|
| M1 | Data pipeline: IBM AML HI-Small → cleaned DuckDB database (data rules R1–R9) |
| M2 | **Tracing engine**: forward multi-hop, time-respecting tracing from a source transaction with 3 allocation methods (Proportional, FIFO, Suspected-first), configurable time window, hop limit, follow-threshold and size cap; amount conservation; money sent back to the victim is reported separately as *returned to victim* |
| M3 | **Pattern detection** on the traced subgraph: FAN_OUT, FAN_IN, CYCLE, SPLIT_MERGE, RAPID_PASS_THROUGH |
| M4 | **Sensitivity view**: the same trace under all 3 methods, giving a low–high range of attributable amount |
| M5 | **Transaction risk score** (XGBoost) for every transaction + SHAP top reasons in plain language, shown beside traced edges |
| M6 | Secure backend: login (JWT), roles, case management, notes, decision, audit log |
| M7 | Investigator dashboard: case queue, transaction search, interactive trace graph, evidence panel, fund-flow timeline, notes/decision |
| M8 | **Evidence-linked PDF report** with parameters, assumptions, amounts, paths, patterns, risk reasons, message evidence (or NOT AVAILABLE), decision (or NOT REVIEWED), versions |
| M9 | Benchmark + evaluation scripts producing the numbers for the final report |

### 3.2 Optional (only after the MVP works end to end)
| ID | Feature |
|---|---|
| O1 | Scam-message checker for victim-supplied text: TF-IDF + Logistic Regression baseline, rule cues; score + cues stored as a separate evidence section |
| O2 | DistilBERT version of the message checker (fine-tuned on free Google Colab) |
| O3 | Small usability study (5–8 classmates, task success + SUS questionnaire) |

### 3.3 Out of scope (state this in the final report)
Real bank data or integration; real-time monitoring; automatically linking messages to transactions; legal determination of guilt; cross-dataset generalisation claims; GNN models; cryptocurrency tracing.

## 4. Main use case (the storyline)
1. A victim's complaint reaches the bank. In this project, complaints are **simulated**: the first transaction of an IBM laundering attempt is treated as "the victim's payment" (plus some normal transactions as negative controls).
2. The investigator opens the case (or creates one by searching for a transaction).
3. They choose trace parameters (defaults are pre-filled) and run the trace.
4. FraudTrace shows the traced graph, amounts per account and edge, detected patterns, risk reasons per edge, flags and assumptions.
5. The investigator compares allocation methods (sensitivity), drills into raw transactions, and adds notes and the victim-supplied message if available.
6. The investigator records a decision: ESCALATE / NO_FURTHER_ACTION / NEEDS_MORE_INFO, with a rationale.
7. FraudTrace generates the evidence-linked PDF report. Every action is in the audit log.

## 5. Functional requirements
| ID | Requirement |
|---|---|
| FR1 | Users log in with username/password; JWT expires after 60 min; failed logins are audited |
| FR2 | Case queue lists cases with status, created date, source amount (USD), source transaction risk score; filter by status; sort by risk or date |
| FR3 | Create a case from a transaction ID chosen via transaction search (by bank+account, date range, amount range) |
| FR4 | Run a trace with parameters: method, window (hours), hop limit, min follow amount, max accounts, opening-balance mode. Each run is stored immutably with its parameters and data/engine version |
| FR5 | Trace result contains: per-edge observed/attributed/unattributed/unresolved amounts; per-account held amount at window end; exit buckets (returned to victim, hop limit, below threshold, size cap); flags; patterns; summary |
| FR6 | Sensitivity: run all 3 methods for the same parameters and show per-account and total ranges |
| FR7 | Any graph edge opens the original transaction record (all raw fields except the ground-truth `Is Laundering` label, FR14) |
| FR8 | Each traced edge shows the risk score and top 3 SHAP reasons as sentences; the risk score never alters amounts |
| FR9 | Detected patterns list their type, accounts and transaction IDs, and highlight them on the graph |
| FR10 | Investigator notes (append-only), decision with rationale, case status changes |
| FR11 | (O1) Add victim-supplied message text to a case; show checker score and cues; otherwise NOT AVAILABLE |
| FR12 | Generate a PDF report for a chosen trace run; reports are stored with a SHA-256 hash; report before a decision is marked NOT REVIEWED |
| FR13 | Admin can create/disable users and view/filter the audit log |
| FR14 | Ground-truth labels are never exposed by any investigator-facing API or screen |

## 6. Non-functional requirements
| ID | Requirement | Target |
|---|---|---|
| NFR1 | Trace latency with default parameters on an 8 GB laptop | p95 ≤ 5 s; report the measured value honestly |
| NFR2 | Graph rendering | up to 300 nodes without freezing; larger traces collapse low-amount branches |
| NFR3 | Report generation | ≤ 5 s |
| NFR4 | Reproducibility | the same parameters + data version → identical trace result (deterministic ordering) |
| NFR5 | Security | BCrypt passwords, JWT, RBAC enforced in the backend, analytics service not publicly reachable (internal API key), input validation |
| NFR6 | Auditability | every login, case action, trace run, note, decision and report is audited once, with user and time |
| NFR7 | Cost | ₹0: open-source software and free data only |
| NFR8 | Explainability | every number on screen can be traced to transaction IDs and stated assumptions |

## 7. Assumptions and constraints (also shown in every report)
- The data is synthetic (IBM AMLworld) money-laundering data, not real APP-fraud data. The "reported transaction" is a simulated starting point.
- There are no true account balances. The opening balance is estimated as a lower bound (see 04_ALGORITHMS §2.3).
- Amounts are converted to USD using exchange rates derived from the dataset itself.
- Allocation methods are accounting assumptions, not facts. Results are shown as a range.
- Detected patterns are leads, not proof. Legitimate payroll or merchant flows can look similar.
- Results on synthetic data do not prove real-world accuracy.
