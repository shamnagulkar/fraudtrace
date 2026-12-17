

https://github.com/user-attachments/assets/a83a74ec-7c3e-4405-b8b6-334707fdea51

# FraudTrace

A bank-side investigation tool for Authorised Push Payment (APP) fraud. Starting from a reported transaction, it traces where the money went across mule accounts, detects mule-network patterns, estimates attributable amounts under stated assumptions, and produces an evidence-linked report. **A human investigator makes every final decision.**

Final-year B.Tech project, VPKBIET Baramati (SPPU), 2026–27. The specification is in [`docs/`](docs/) and the build rules for Claude Code are in [`CLAUDE.md`](CLAUDE.md). Progress per milestone is in [`docs/PROGRESS.md`](docs/PROGRESS.md).

## Pinned versions

| Area | Tool | Version | Installed with |
|---|---|---|---|
| Analytics | Python | 3.11.18 | Homebrew `python@3.11` / apt `python3.11` |
| | DuckDB · FastAPI · uvicorn · pydantic | 2.0.1 · 0.165.2 · 0.55.0 · 2.14.4 | `make setup` (pip, `analytics/requirements.lock`) |
| | NetworkX · XGBoost · SHAP · scikit-learn | 3.6.1 · 3.2.0 · 0.51.0 · 1.9.1 | 〃 |
| | NumPy · pandas · pytest · httpx · matplotlib | 2.4.6 · 3.1.2 · 9.2.0 · 0.29.0 · 3.11.2 | 〃 |
| Backend | Java (OpenJDK) | 21.0.13 (LTS) | Homebrew `openjdk@21` / apt `openjdk-21-jdk` |
| | Spring Boot | **3.5.16** (see note below) | Maven, `backend/pom.xml` |
| | OpenPDF (report PDF, M8) | 3.0.7 | Maven (`backend/pom.xml`) |
| | Maven | 3.9.11 | Maven wrapper `backend/mvnw` (downloads itself) |
| | Spring Security · Hibernate · Flyway · MySQL Connector/J | 6.5.11 · 6.6.53 · 11.7.2 · 9.7.0 | managed by the Spring Boot parent |
| | JWT (Spring's Nimbus JOSE) · WireMock (tests) | 9.37.4 · 3.13.2 | 〃 · pinned in `backend/pom.xml` |
| Frontend | Node.js · npm | 26.14.0 (LTS) · 11.21.3 | Homebrew `node` / nvm (`.nvmrc`) |
| | React · TypeScript · Vite · Vitest | 19.3.1 · 7.0.2 · 8.4.1 · 5.1.2 | `make setup` (npm, `frontend/package-lock.json`) |
| | React Router · TanStack Query · Tailwind CSS | 8.5.3 · 5.108.6 · 4.3.5 | `make setup` |
| | Cytoscape.js · cytoscape-dagre | 3.35.0 · 4.1.0 | `make setup` |
| | Testing Library · jsdom · Playwright | 16.3.3 · 31.0.1 · 1.65.2 | `make setup`; browser once: `cd frontend && npx playwright install chromium` |
| Database | MySQL | 8.4.13 LTS (macOS) · 8.0.x (Ubuntu 24.04) | Homebrew `mysql@8.4` / apt `mysql-server` |

Libraries for later milestones (OpenPDF, Tailwind CSS, Cytoscape.js, …) are added and pinned in the milestone that needs them.

> **Spring Boot 3.5.16 is past free open-source support** (no more free security fixes). It was chosen to match the Stage I report and for wider tutorial and library compatibility. This is acceptable for a local academic demo that is never deployed publicly (DECISION_LOG D34).

## Set up a machine

### macOS (Apple Silicon)

```bash
# 1. Tools (native arm64 builds). libomp is needed by XGBoost.
brew install python@3.11 openjdk@21 node mysql@8.4 libomp git gh

# 2. Project dependencies: creates .venv and installs everything pinned
make setup
make doctor     # prints the versions the project will use
```
Then continue with **From scratch to a running demo** below (`make test` needs `.env` and MySQL first).

The Makefile always uses Homebrew's Python 3.11, Java 21, Node and MySQL 8.4, even if your shell defaults to something else (a conda environment, another JDK in `JAVA_HOME`, an nvm Node). **Do not use conda for this project.** If Anaconda auto-activates `base`, turn it off with `conda config --set auto_activate_base false`.

`mysql@8.4` is not added to `PATH` by Homebrew. MySQL is needed from M6 (DECISION_LOG D44):

```bash
# FraudTrace's MySQL listens on port 3307, so it never clashes with another MySQL on 3306.
# Add these lines under [mysqld] in /opt/homebrew/etc/my.cnf (and a [client] section with port = 3307):
#   port = 3307
#   socket = /tmp/mysql-fraudtrace.sock
#   mysqlx-port = 33070
#   mysqlx-socket = /tmp/mysqlx-fraudtrace.sock
brew services start mysql@8.4
make db-setup     # creates databases fraudtrace + fraudtrace_test and the app user (password from .env)
```
If nothing else uses port 3306 on your laptop you may keep 3306 instead: then change the port in `MYSQL_URL` and `MYSQL_TEST_URL` in `.env`. `make db-setup` asks for the MySQL root password only if root has one.

### Windows: WSL2 with Ubuntu

Use WSL2 with Ubuntu 24.04 and follow these Linux steps inside it. Keep the repository in the Linux file system (e.g. `~/fraudtrace`), not under `/mnt/c`, because builds are much faster there.

```bash
# 1. Tools
sudo apt update
sudo apt install -y build-essential git make curl unzip openjdk-21-jdk mysql-server
sudo add-apt-repository -y ppa:deadsnakes/ppa      # Python 3.11 (Ubuntu 24.04 ships 3.12)
sudo apt install -y python3.11 python3.11-venv
curl -o- https://raw.githubusercontent.com/nvm-sh/nvm/v0.40.3/install.sh | bash   # then reopen the terminal
nvm install          # reads .nvmrc (Node 26)

# 2. Project dependencies
make setup
make doctor
```
Then continue with **From scratch to a running demo** below; on WSL2 start MySQL with `sudo service mysql start` instead of `brew services`.

On x86-64 Linux, pip also installs XGBoost's NVIDIA NCCL library (about 200 MB). It is unused (no GPU needed) and harmless.

## From scratch to a running demo (every teammate, in this order)

Checked on a fresh clone (M12). Times are for a MacBook Air M4.

```bash
git clone <repo-url> fraudtrace && cd fraudtrace
make setup                 # 1. .venv + Python, Maven and npm dependencies (about 7 min the first time)
make env                   # 2. .env with fresh random secrets (never printed; git-ignored)
brew services start mysql@8.4   #    (MySQL on port 3307, see above; WSL2: sudo service mysql start)
make db-setup              # 3. databases + app user, password taken from .env
#                            4. copy the 3 Kaggle files into data/raw/ (see "Get the data")
make data                  # 5. data/processed/fraudtrace.duckdb (about 10 s)
make train                 # 6. risk model + scores (about 9 min)
make train-message         # 7. message checker (downloads UCI SMS data, seconds)
make test                  # 8. analytics + backend + frontend tests, all should pass
make start                 # 9. MySQL, analytics, backend, frontend; open http://localhost:5173
make seed                  # 10. the 40 demo cases (once; later use make demo-reset)
```

Sign in as `inv1` (investigator) or `admin`; the passwords are the `SEED_INV1_PASSWORD` / `SEED_ADMIN_PASSWORD` lines in your own `.env`. Each teammate has their own `.env`, so passwords differ per laptop. Stop everything with `make stop`. For `make test-e2e` and `make screenshots`, install the browser once: `cd frontend && npx playwright install chromium`.

On an 8 GB laptop, close other apps before `make train`, and do not run `make train` while `make start` is up (both use DuckDB memory).

## Get the data (needed from milestone M1)

The IBM *Transactions for Anti Money Laundering (AML)* dataset, variant **HI-Small** (licence CDLA-Sharing-1.0). From [Kaggle](https://www.kaggle.com/datasets/ealtman2019/ibm-transactions-for-anti-money-laundering-aml), download only these three files into `data/raw/`:

```
data/raw/HI-Small_Trans.csv
data/raw/HI-Small_Patterns.txt
data/raw/HI-Small_accounts.csv
```

`data/` is git-ignored. Never commit raw or processed data; `make data` rebuilds everything from `data/raw/`.

## Commands

Run `make help` for the full list.

| Command | What it does | Available from |
|---|---|---|
| `make setup` | create `.venv`, install all pinned dependencies | M0 |
| `make env` | create `.env` from `.env.example` with random secrets (never printed; keeps an existing `.env`) | M12 |
| `make screenshots` | report screenshots (1440×900) + a sample PDF → `results/screenshots/`; needs `make start`; run `make demo-reset` afterwards | M12 |
| `make doctor` | print the tool versions in use | M0 |
| `make test` | `test-analytics` (pytest) + `test-backend` (mvn test; needs MySQL; the real-service smoke test runs only while `make run-analytics` is up) + `test-frontend` (npm test) | M0 |
| `make benchmark-keys` | regenerate `benchmark/cases/*.json` with the reference tracer | M0 |
| `make db-setup` | create the MySQL databases `fraudtrace`, `fraudtrace_test` and the app user (asks for the root password if root has one) | M6 |
| `make run-backend` | Spring Boot API on 127.0.0.1:8080 (needs MySQL; reads `.env`); creates users admin/inv1/inv2 on first start | M0, M6 |
| `make run-frontend` | the web app on http://localhost:5173 (needs run-analytics + run-backend); sign in as `inv1` / `SEED_INV1_PASSWORD` from `.env` | M0, M7 |
| `make test-e2e` | Playwright end-to-end test (login → new case → trace → sensitivity → pattern → note → decision → report PDF → admin audit log). It starts its own backend on 8081 with the **test** database and its own Vite on 5174, so the demo data is never touched; only the analytics service must be running | M7, M9 |
| `make start` | start MySQL, analytics, backend and frontend in order, waiting until each is healthy; prints the URL and where the passwords are; logs in `logs/` | M9 |
| `make stop` | stop the frontend, backend and analytics (MySQL keeps running) | M9 |
| `make demo-reset` | after typing `RESET`: delete all cases, trace runs, notes, decisions, message evidence, reports and audit rows from the demo database (users are kept), then `make seed` again. Demo walkthrough: `docs/DEMO_SCRIPT.md` | M9 |
| `make data` | build `data/processed/fraudtrace.duckdb` (about 10 s, 548 MB), then run `verify-data` | M1 |
| `make verify-data` | re-check the database against the known data facts and rules R1–R9 | M1 |
| `make trace TX=<id>` | trace one transaction and print a summary with patterns (`ARGS="--method FIFO --json out.json --sensitivity"`) | M2, M3 |
| `make train` | build risk features, train 5 models (incl. B2, D43), score every non-self transaction, write `results/risk_metrics.*` (about 7–9 min; stop the API first) | M5 |
| `make openapi` | write the analytics API contract to `docs/openapi-analytics.json` | M4 |
| `make latency` | trace latency p50/p95 over 100 sources → `results/m4_trace_latency.json` | M4 |
| `make run-analytics` | analytics API on 127.0.0.1:8001; needs `ANALYTICS_INTERNAL_KEY` in `.env` (`make env`) | M4 |
| `make seed` | create the 40 simulated demo cases (30 from laundering attempts, 10 negative controls); needs `run-analytics` and `run-backend`; answer key only in `results/seed_answer_key.json` | M6 |
| `make train-message` | optional O1: download the UCI SMS Spam Collection (SHA-256 checked) into `data/raw/sms/` and train the message checker → `data/models/message_checker.joblib` (seconds) | O1 |
| `make eval` | evaluation E1–E6 → `results/` (CSV + markdown tables, PNG charts; about 3 min). Needs `make data`, `make train` and `make train-message`. Some only: `make eval E="e2 e3"`. Summary: `docs/RESULTS.md` | M10 |
| `make reproduce` | from the raw CSVs: `make data`, `make train`, `make train-message`, `make eval` (about 12 min; stop the analytics API first) | M10 |

Secrets go in `.env` (copy `.env.example`); `.env` is never committed.

## Repository layout

```
CLAUDE.md  README.md  Makefile  .env.example  .nvmrc
docs/                 specification, decision log, progress; docs/reference/ = Stage I report
benchmark/cases/      hand-built tracing cases with answer keys (B01–B15)
benchmark/reference/  reference tracer (the oracle) and the case generator
analytics/            Python: data pipeline, tracing, patterns, risk model, API
backend/              Spring Boot (Java 21, Maven wrapper)
frontend/             React + TypeScript + Vite
data/                 raw and processed data (git-ignored)
results/              evaluation outputs (committed)
```
