# CLAUDE.md — FraudTrace

You are implementing **FraudTrace**, a final-year B.Tech project (VPKBIET Baramati, SPPU, 2026–27): a bank-side investigation platform that traces where funds from a reported suspicious (APP-fraud) transaction went across mule accounts. It shows the paths, detects mule patterns, estimates attributable amounts under stated assumptions, and produces an evidence-linked report. **A human investigator makes every final decision.**

## Read these first (source of truth)
| File | What it fixes |
|---|---|
| `docs/01_REQUIREMENTS.md` | Scope, MVP vs optional, functional and non-functional requirements |
| `docs/02_ARCHITECTURE.md` | Services, repo layout, MySQL schema, all APIs, security |
| `docs/03_DATA.md` | IBM AML dataset, data rules R1–R9, preprocessing pipeline, DuckDB tables |
| `docs/04_ALGORITHMS.md` | Tracing engine (exact semantics), pattern detection, risk model, message checker |
| `docs/05_UI.md` | Screens and interactions |
| `docs/06_TESTING_AND_EVALUATION.md` | Tests (TC/B cases) and evaluation experiments |
| `docs/07_ROADMAP.md` | Milestones in build order; definition of done for each |
| `docs/DECISION_LOG.md` | Every decision and why. Do not silently contradict it |
| `benchmark/cases/*.json` | Hand-built tracing cases WITH answer keys |
| `benchmark/reference/ref_tracer.py` | Tiny reference tracer that produced those answer keys (the oracle) |
| `docs/reference/stage1_report.pdf` | The Stage I report. The spec refines it; every change is logged in `docs/DECISION_LOG.md` |

If a doc is ambiguous or two docs conflict, **stop and ask** rather than guess. If you must deviate, add an entry to `docs/DECISION_LOG.md` explaining why.

## Non-negotiable rules
1. **Build one milestone at a time** (`docs/07_ROADMAP.md`). Do not scaffold later milestones early. Finish the milestone's tests and definition of done, then stop and summarise.
2. **Tracing engine correctness first.** The production tracer must reproduce every answer key in `benchmark/cases/` for all three methods (tolerance 1e-6), and the money-conservation invariant must hold on every trace.
3. **Never load all ~5M transactions into one NetworkX graph or a pandas DataFrame of strings.** Data lives in DuckDB. The tracer queries only the accounts it activates. NetworkX is used only on the small traced subgraph.
4. **Never use future information.** Risk features use strictly earlier transactions only. Tracing never follows an edge backwards in time.
5. **Ground-truth labels (`is_laundering`, attempt membership) are hidden from the investigator UI and API responses.** They are used only by training and evaluation scripts.
6. **Never invent a link between a message and a transaction.** A message is stored only as victim-supplied evidence attached to a case by a human. If absent, show `NOT AVAILABLE`, never "0 risk" or "safe".
7. **The risk score never changes tracing or attributed amounts.** It is supporting evidence shown beside an edge.
8. **Zero cost.** Only free/open-source tools and free data. No paid APIs or cloud services.
9. **Target machine: MacBook Air M4 (Apple Silicon, 16 GB RAM, 256 GB SSD, fanless).** Must also run on teammates' 8 GB laptops: cap DuckDB memory (offline build: `SET memory_limit='3GB'; SET threads=4`; read-only API connection: `memory_limit='4GB'`; D19), use typed columns. Use native arm64 builds (Homebrew Python/Java/Node/MySQL). Keep the total project disk use under ~15 GB.
10. Raw and processed data are never committed (`data/` is git-ignored). Scripts recreate everything.
11. Commit after every working step with clear messages. Never commit secrets (use `.env` + `.env.example`). Push to GitHub automatically at the end of each milestone, and only after all tests pass (D33).
12. Prefer simple, explainable code. The team must be able to explain every part in a viva.

## Stack (fixed in the Stage I report; do not change)
- **analytics/**: Python 3.11, FastAPI, DuckDB, NetworkX, XGBoost, SHAP, scikit-learn, pytest
- **backend/**: Java 17+ (21 LTS preferred), Spring Boot 3, Spring Security (JWT, BCrypt), Spring Data JPA, Flyway, MySQL 8, OpenPDF (report PDF), JUnit 5
- **frontend/**: React + TypeScript + Vite + Tailwind CSS + Cytoscape.js (with cytoscape-dagre), React Router, TanStack Query
- **infra**: MySQL 8 installed with Homebrew (default, lighter on RAM/disk). Docker Compose for MySQL is optional
Pin current stable versions when scaffolding and record them in `README.md`.
- **Python** runs only from the project `.venv` (built from Homebrew `python@3.11` on macOS, `python3.11` on WSL2/Ubuntu). Never use a conda environment.

## Commands (create these and keep them working)
- `make setup` → creates `.venv` and installs analytics, backend and frontend dependencies
- `make test` → all tests (`test-analytics`, `test-backend` = `mvn test`, `test-frontend` = `npm test`)
- `make data` → download instructions check + preprocessing into `data/processed/fraudtrace.duckdb`
- `make test-analytics` → `pytest analytics/tests`
- `make run-analytics` → `uvicorn` on port 8001
- `make run-backend` → Spring Boot on port 8080
- `make run-frontend` → Vite on port 5173
- `make eval` → runs all evaluation experiments and writes `results/`
- `make train` → trains the risk model and writes `tx_features` / `tx_scores` (M5)
- `make seed` → creates the simulated demo cases (M6)
- `make benchmark-keys` → regenerates `benchmark/cases/*.json` with the reference tracer

## Working style
- Before coding a milestone, restate its scope and list the files you will create. Then implement with tests.
- Explain non-obvious code with short comments that a student can read aloud in a viva.
- When a requirement says "configurable", put the default in one config file (`analytics/fraudtrace/config.py` / `application.yml`).
