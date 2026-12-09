# FraudTrace: one entry point for setup, tests and running the services.
# Works on macOS (Homebrew) and Windows via WSL2/Ubuntu (apt). See README.md.
SHELL := /bin/bash
.DEFAULT_GOAL := help

ROOT := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))
VENV := $(ROOT)/.venv
PY   := $(VENV)/bin/python

# --- Toolchain selection ------------------------------------------------------
# The project pins Python 3.11, Java 21 and Node 26. Pick them explicitly so that a
# different default in the user's shell (conda Python, another JDK in JAVA_HOME,
# an nvm Node) is never used by accident.
UNAME := $(shell uname -s)
ifeq ($(UNAME),Darwin)
  BREW      := $(shell brew --prefix 2>/dev/null || echo /opt/homebrew)
  PYTHON311 ?= $(BREW)/opt/python@3.11/bin/python3.11
  JDK21     := $(BREW)/opt/openjdk@21/libexec/openjdk.jdk/Contents/Home
  NODE_DIR  := $(BREW)/opt/node/bin
  MYSQL_BIN := $(BREW)/opt/mysql@8.4/bin
else
  PYTHON311 ?= python3.11
  JDK21     := $(firstword $(wildcard /usr/lib/jvm/java-21-openjdk-*))
  NODE_DIR  :=
  MYSQL_BIN := /usr/bin
endif
ifneq ($(wildcard $(JDK21)/bin/java),)
  export JAVA_HOME := $(JDK21)
endif
ifneq ($(and $(NODE_DIR),$(wildcard $(NODE_DIR)/node)),)
  export PATH := $(NODE_DIR):$(PATH)
endif

MVN := cd $(ROOT)/backend && ./mvnw -B -ntp
NPM := cd $(ROOT)/frontend && npm

# Placeholder for commands that a later milestone implements.
define not_yet
@echo "'make $@' is implemented in milestone $(1) (see docs/07_ROADMAP.md)."; exit 1
endef

.PHONY: reproduce train-message screenshots env help doctor setup setup-analytics setup-backend setup-frontend lock-analytics \
        test test-analytics test-backend test-frontend test-e2e benchmark-keys \
        db-setup data verify-data trace openapi latency train seed demo-reset eval run-analytics run-backend run-frontend \
        start stop run-backend-e2e

help: ## List the available commands
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  make %-16s %s\n", $$1, $$2}'

doctor: ## Print the tool versions this project will use
	@echo "Python : $$($(PYTHON311) --version 2>&1)  ($(PYTHON311))"
	@echo "venv   : $$($(PY) --version 2>&1 || echo 'missing: run make setup')"
	@echo "Java   : $$("$${JAVA_HOME:+$$JAVA_HOME/bin/}java" -version 2>&1 | head -1)  (JAVA_HOME=$$JAVA_HOME)"
	@echo "Node   : $$(node --version 2>&1)  npm $$(npm --version 2>&1)"
	@echo "MySQL  : $$($(MYSQL_BIN)/mysql --version 2>/dev/null || echo 'not found in $(MYSQL_BIN)')"

# --- Setup ----------------------------------------------------------------------
setup: setup-analytics setup-backend setup-frontend ## Create .venv and install all dependencies

setup-analytics: ## Create .venv (Python 3.11) and install the pinned analytics dependencies
	@command -v $(PYTHON311) >/dev/null || { echo "Python 3.11 not found ($(PYTHON311)). See README.md."; exit 1; }
	test -x $(PY) || $(PYTHON311) -m venv $(VENV)
	$(PY) -m pip install --quiet --upgrade pip
	$(PY) -m pip install --quiet -r $(ROOT)/analytics/requirements.lock
	$(PY) -m pip install --quiet --no-deps -e $(ROOT)/analytics

setup-backend: ## Download the backend's Maven dependencies
	$(MVN) -q dependency:go-offline

setup-frontend: ## Install the frontend's npm dependencies (exact versions from package-lock.json)
	$(NPM) ci --no-fund --no-audit

lock-analytics: ## Rewrite analytics/requirements.lock from the current .venv
	$(PY) -m pip freeze --exclude-editable > $(ROOT)/analytics/requirements.lock

# --- Tests ----------------------------------------------------------------------
test: test-analytics test-backend test-frontend ## Run all tests

test-analytics: ## pytest analytics/tests
	$(PY) -m pytest $(ROOT)/analytics/tests

test-backend: ## mvn test (JUnit)
	$(MVN) test

test-frontend: ## npm test (Vitest)
	$(NPM) test

test-e2e: ## Playwright smoke test on the real stack; needs run-analytics + run-backend (M7)
	$(NPM) run test:e2e

screenshots: ## Report screenshots (1440x900) + sample PDF -> results/screenshots/ on the DEMO stack; needs make start; run make demo-reset afterwards (M12)
	$(NPM) exec -- playwright test -c playwright.screenshots.config.ts

benchmark-keys: ## Regenerate benchmark/cases/*.json with the reference tracer
	$(PY) $(ROOT)/benchmark/reference/make_cases.py

db-setup: ## Create MySQL databases fraudtrace + fraudtrace_test and the app user (asks for the root password) (M6)
	MYSQL_BIN=$(MYSQL_BIN) $(ROOT)/scripts/setup_mysql.sh

# --- Later milestones -----------------------------------------------------------
data: ## Build data/processed/fraudtrace.duckdb from data/raw, then verify it (M1)
	cd $(ROOT) && $(PY) -m fraudtrace.data.ingest
	cd $(ROOT) && $(PY) -m fraudtrace.data.verify

verify-data: ## Re-check the built database against 03_DATA §2 and rules R1–R9
	cd $(ROOT) && $(PY) -m fraudtrace.data.verify

trace: ## Trace one transaction: make trace TX=<tx_id> [ARGS="--method FIFO --json out.json"] (M2)
	@test -n "$(TX)" || { echo "usage: make trace TX=<tx_id> [ARGS=...]"; exit 1; }
	cd $(ROOT) && $(PY) -m fraudtrace.tracing.cli $(TX) $(ARGS)

train: ## Train the risk model, write tx_features/tx_scores, metrics -> results/ (M5; stop the API first)
	cd $(ROOT) && $(PY) -m fraudtrace.risk.train

train-message: ## Optional O1: download the UCI SMS Spam Collection if needed, train the message checker
	cd $(ROOT) && $(PY) -m fraudtrace.message.train

seed: ## Create the 40 simulated demo cases; needs run-analytics + run-backend (M6)
	cd $(ROOT) && $(PY) -m fraudtrace.seed.make_seed_cases

demo-reset: ## Wipe cases/runs/notes/decisions/reports/audit from the demo DB (users kept), then make seed; asks first (M9)
	MYSQL_BIN=$(MYSQL_BIN) $(ROOT)/scripts/demo_reset.sh

eval: ## Run evaluation E1-E6 into results/ (M10/O1; needs make data, make train, make train-message). Only some: make eval E="e2 e3"
	cd $(ROOT) && $(PY) -m fraudtrace.eval.run $(E)

reproduce: ## From the raw CSVs: make data, make train, make train-message, make eval (about 12 min; stop the analytics API first)
	$(MAKE) data
	$(MAKE) train
	$(MAKE) train-message
	$(MAKE) eval

openapi: ## Write the analytics API contract to docs/openapi-analytics.json (M4)
	cd $(ROOT) && $(PY) -m fraudtrace.api.export_openapi

latency: ## Trace latency p50/p95 over 100 sources through the API -> results/ (M4)
	cd $(ROOT) && $(PY) -m fraudtrace.api.latency

env: ## Create .env from .env.example with fresh random secrets (never printed; keeps an existing .env) (M12)
	@bash $(ROOT)/scripts/make_env.sh

run-analytics: ## Analytics API (FastAPI) on 127.0.0.1:8001, key from .env (M4)
	cd $(ROOT) && $(VENV)/bin/uvicorn --factory fraudtrace.api.main:create_app --host 127.0.0.1 --port 8001 \
	    $(if $(wildcard $(ROOT)/.env),--env-file $(ROOT)/.env)

# --- Run ------------------------------------------------------------------------
start: ## Start MySQL, analytics, backend and frontend in order, waiting for each to be healthy (M9)
	MYSQL_BIN=$(MYSQL_BIN) $(ROOT)/scripts/start.sh

stop: ## Stop frontend, backend and analytics (MySQL keeps running) (M9)
	$(ROOT)/scripts/stop.sh

run-backend: ## Spring Boot on port 8080
	$(MVN) spring-boot:run

run-frontend: ## Vite dev server on port 5173
	$(NPM) run dev

run-backend-e2e: ## Backend for the Playwright test only: port 8081, database fraudtrace_test, wiped at start (M9)
	$(MVN) -q spring-boot:run -Dspring-boot.run.profiles=e2e
