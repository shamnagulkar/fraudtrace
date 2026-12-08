# FraudTrace

A bank-side investigation tool for Authorised Push Payment (APP) fraud. Starting from a reported transaction, it traces where the money went across mule accounts, detects mule-network patterns, estimates attributable amounts under stated assumptions, and produces an evidence-linked report. **A human investigator makes every final decision.**

Final-year B.Tech project, VPKBIET Baramati (SPPU), 2026–27. The specification is in [`docs/`](docs/) and the build rules for Claude Code are in [`CLAUDE.md`](CLAUDE.md). Progress per milestone is in [`docs/PROGRESS.md`](docs/PROGRESS.md).

## Pinned versions

| Area | Tool | Version | Installed with |
|---|---|---|---|
| Analytics | Python | 3.11.18 | Homebrew `python@3.11` / apt `python3.11` |
| | DuckDB · FastAPI · uvicorn · pydantic | 2.0.1 · 0.165.2 · 0.55.0 · 2.14.4 | `make setup` (pip, `analytics/requirements.lock`) |
| | NetworkX · XGBoost · SHAP · scikit-learn | 3.6.1 · 3.2.0 · 0.51.0 · 1.9.1 | 〃 |
| | NumPy · pandas · pytest · httpx | 2.4.6 · 3.1.2 · 9.2.0 · 0.29.0 | 〃 |
| Backend | Java (OpenJDK) | 21.0.13 (LTS) | Homebrew `openjdk@21` / apt `openjdk-21-jdk` |
| | Spring Boot | **3.5.16** (see note below) | Maven, `backend/pom.xml` |
| | Maven | 3.9.11 | Maven wrapper `backend/mvnw` (downloads itself) |
| Frontend | Node.js · npm | 26.14.0 (LTS) · 11.21.3 | Homebrew `node` / nvm (`.nvmrc`) |
| | React · TypeScript · Vite · Vitest | 19.3.1 · 7.0.2 · 8.4.1 · 5.1.2 | `make setup` (npm, `frontend/package-lock.json`) |
| Database | MySQL | 8.4.13 LTS (macOS) · 8.0.x (Ubuntu 24.04) | Homebrew `mysql@8.4` / apt `mysql-server` |

Libraries for later milestones (Spring Security, Flyway, OpenPDF, Tailwind CSS, Cytoscape.js, …) are added and pinned in the milestone that needs them.

> **Spring Boot 3.5.16 is past free open-source support** (no more free security fixes). It was chosen to match the Stage I report and for wider tutorial and library compatibility. This is acceptable for a local academic demo that is never deployed publicly (DECISION_LOG D34).

## Set up a machine

### macOS (Apple Silicon)

```bash
# 1. Tools (native arm64 builds). libomp is needed by XGBoost.
brew install python@3.11 openjdk@21 node mysql@8.4 libomp git gh

# 2. Project dependencies: creates .venv and installs everything pinned
make setup
make doctor     # prints the versions the project will use
make test       # analytics + backend + frontend tests
```

The Makefile always uses Homebrew's Python 3.11, Java 21, Node and MySQL 8.4, even if your shell defaults to something else (a conda environment, another JDK in `JAVA_HOME`, an nvm Node). **Do not use conda for this project.** If Anaconda auto-activates `base`, turn it off with `conda config --set auto_activate_base false`.

`mysql@8.4` is not added to `PATH` by Homebrew. MySQL is first needed in M6. To start it then: `brew services start mysql@8.4`.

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
make test
```

On x86-64 Linux, pip also installs XGBoost's NVIDIA NCCL library (about 200 MB). It is unused (no GPU needed) and harmless.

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
| `make doctor` | print the tool versions in use | M0 |
| `make test` | `test-analytics` (pytest) + `test-backend` (mvn test) + `test-frontend` (npm test) | M0 |
| `make benchmark-keys` | regenerate `benchmark/cases/*.json` with the reference tracer | M0 |
| `make run-backend` | Spring Boot on port 8080 | M0 (empty app) |
| `make run-frontend` | Vite dev server on port 5173 | M0 (template page) |
| `make data` | build `data/processed/fraudtrace.duckdb` (about 10 s, 548 MB), then run `verify-data` | M1 |
| `make verify-data` | re-check the database against the known data facts and rules R1–R9 | M1 |
| `make trace TX=<id>` | trace one transaction and print a summary with patterns (`ARGS="--method FIFO --json out.json --sensitivity"`) | M2, M3 |
| `make train` | build risk features, train 4 models, score every non-self transaction, write `results/risk_metrics.*` (about 7 min; stop the API first) | M5 |
| `make openapi` | write the analytics API contract to `docs/openapi-analytics.json` | M4 |
| `make latency` | trace latency p50/p95 over 100 sources → `results/m4_trace_latency.json` | M4 |
| `make run-analytics` | analytics API on 127.0.0.1:8001; needs `ANALYTICS_INTERNAL_KEY` in `.env` (`cp .env.example .env`, then `openssl rand -hex 32`) | M4 |
| `make seed` | create the simulated demo cases | M6 |
| `make eval` | run all evaluation experiments into `results/` | M10 |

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
