# 02 — Architecture, Database and APIs

## 1. Overview
```
 Browser (React SPA :5173)
        │  HTTPS/JSON + JWT
        ▼
 Spring Boot backend (:8080)  ──JPA/Flyway──▶  MySQL 8 (users, cases, trace runs, notes,
        │                                       decisions, message evidence, reports, audit)
        │  REST + X-Internal-Key (server-to-server only)
        ▼
 Python analytics service, FastAPI (:8001)  ──read-only──▶  DuckDB file data/processed/fraudtrace.duckdb
   tracing · patterns · risk scores + SHAP · (optional) message checker      (transactions, accounts, fx,
                                                                              features, scores, attempts)
```
- The **frontend talks only to Spring Boot**. Spring Boot is the only caller of the analytics service.
- **Analytics is stateless.** It computes and returns results. **Spring Boot persists** every trace run (parameters + full result JSON) so that cases and reports are reproducible even if the code changes later.
- DuckDB is opened **read-only** by the API (one connection per request or a small pool, `memory_limit='4GB'`). It is written only by offline scripts (`make data`, `make train`).
- Why two databases: MySQL holds the application's transactional records (what the Stage I report specified). DuckDB holds the 5M-row analytical dataset, because it is file-based, needs no server, and is fast for column scans and indexed lookups on a laptop.

## 2. Repository layout
```
fraudtrace/
  CLAUDE.md  README.md  Makefile  .gitignore  .env.example   # no docker-compose: MySQL comes from Homebrew/apt (D33)
  docs/                      # these spec files; docs/reference/ holds the Stage I report
  benchmark/cases/*.json     # hand-built cases with answer keys
  benchmark/reference/       # reference tracer (oracle)
  data/raw/                  # IBM CSV/TXT files (git-ignored)
  data/processed/            # fraudtrace.duckdb (git-ignored)
  results/                   # evaluation outputs (CSV/JSON/PNG) + seed_answer_key.json; committed (private repo, D33)
  analytics/
    pyproject.toml
    fraudtrace/
      config.py              # all defaults in one place
      data/ingest.py  data/fx.py  data/patterns.py  data/verify.py
      tracing/engine.py  tracing/allocation.py  tracing/models.py (pydantic)
      patterns/detect.py
      risk/features.py  risk/train.py  risk/explain.py  risk/reasons.py
      message/checker.py     # optional O1
      api/main.py  api/routes_*.py
      eval/trace_eval.py  eval/pattern_eval.py  eval/risk_eval.py  eval/perf.py
      seed/make_seed_cases.py  # simulated complaints for the demo
    tests/
  backend/                   # Spring Boot (Maven)
    src/main/java/.../{auth,user,casefile,trace,note,decision,message,report,audit,analytics(client),config}
    src/main/resources/db/migration/V1__init.sql ...
  frontend/                  # Vite React TS
    src/{api,pages,components/graph,components/evidence,hooks,types}
```

## 3. MySQL schema (Flyway V1)
In `V1__init.sql` every foreign key is a `FOREIGN KEY` constraint (MySQL ignores inline `REFERENCES`; D44). Port 3307 (D44).
```sql
CREATE TABLE users (
  id BIGINT AUTO_INCREMENT PRIMARY KEY,
  username VARCHAR(50) UNIQUE NOT NULL,
  password_hash VARCHAR(100) NOT NULL,
  full_name VARCHAR(100) NOT NULL,
  role ENUM('ADMIN','INVESTIGATOR') NOT NULL,
  active BOOLEAN NOT NULL DEFAULT TRUE,
  created_at DATETIME(3) NOT NULL);

CREATE TABLE cases (
  id BIGINT AUTO_INCREMENT PRIMARY KEY,
  case_ref VARCHAR(20) UNIQUE NOT NULL,          -- e.g. FT-2026-0001
  source_tx_id BIGINT NOT NULL,                  -- DuckDB transactions.tx_id
  source_amount_usd DECIMAL(18,2) NOT NULL,
  source_risk_score DOUBLE NULL,
  complaint_summary VARCHAR(1000) NULL,
  origin ENUM('SIMULATED_COMPLAINT','MANUAL') NOT NULL,
  status ENUM('OPEN','IN_REVIEW','CLOSED') NOT NULL DEFAULT 'OPEN',
  created_by BIGINT NOT NULL REFERENCES users(id),
  assigned_to BIGINT NULL REFERENCES users(id),
  created_at DATETIME(3) NOT NULL, updated_at DATETIME(3) NOT NULL);
-- NOTE: no ground-truth column here. The seed script keeps its answer key in results/seed_answer_key.json only.

CREATE TABLE trace_runs (
  id BIGINT AUTO_INCREMENT PRIMARY KEY,
  case_id BIGINT NOT NULL REFERENCES cases(id),
  method ENUM('PROPORTIONAL','FIFO','SUSPECTED_FIRST') NOT NULL,
  params_json JSON NOT NULL,
  result_json LONGTEXT NOT NULL,                 -- full TraceResult from analytics
  total_attributed_held_usd DECIMAL(18,2), accounts_count INT, edges_count INT,
  truncated BOOLEAN NOT NULL, data_version VARCHAR(64) NOT NULL, engine_version VARCHAR(20) NOT NULL,
  model_version VARCHAR(64) NULL,
  created_by BIGINT NOT NULL REFERENCES users(id), created_at DATETIME(3) NOT NULL);

CREATE TABLE notes (
  id BIGINT AUTO_INCREMENT PRIMARY KEY, case_id BIGINT NOT NULL REFERENCES cases(id),
  author_id BIGINT NOT NULL REFERENCES users(id), body TEXT NOT NULL, created_at DATETIME(3) NOT NULL);
-- append-only: no update/delete endpoints

CREATE TABLE decisions (
  id BIGINT AUTO_INCREMENT PRIMARY KEY, case_id BIGINT NOT NULL REFERENCES cases(id),
  outcome ENUM('ESCALATE','NO_FURTHER_ACTION','NEEDS_MORE_INFO') NOT NULL,
  rationale TEXT NOT NULL, trace_run_id BIGINT NULL REFERENCES trace_runs(id),
  decided_by BIGINT NOT NULL REFERENCES users(id), decided_at DATETIME(3) NOT NULL);
-- latest row = current decision; history kept

CREATE TABLE message_evidence (            -- optional O1
  id BIGINT AUTO_INCREMENT PRIMARY KEY, case_id BIGINT NOT NULL REFERENCES cases(id),
  source ENUM('VICTIM_SUPPLIED') NOT NULL, message_text TEXT NOT NULL,
  score DOUBLE NULL, score_band VARCHAR(20) NULL, cues_json JSON NULL, analysis_json JSON NULL,   -- score_band, analysis_json: V2 (D52)
  checker_version VARCHAR(64) NULL,                                                        -- no transaction column (TC15)
  added_by BIGINT NOT NULL REFERENCES users(id), created_at DATETIME(3) NOT NULL);

CREATE TABLE reports (
  id BIGINT AUTO_INCREMENT PRIMARY KEY, case_id BIGINT NOT NULL REFERENCES cases(id),
  trace_run_id BIGINT NOT NULL REFERENCES trace_runs(id),
  file_path VARCHAR(255) NOT NULL, sha256 CHAR(64) NOT NULL, reviewed BOOLEAN NOT NULL,
  generated_by BIGINT NOT NULL REFERENCES users(id), created_at DATETIME(3) NOT NULL);

CREATE TABLE audit_log (
  id BIGINT AUTO_INCREMENT PRIMARY KEY, user_id BIGINT NULL, username VARCHAR(50) NULL,
  action VARCHAR(50) NOT NULL,     -- LOGIN_SUCCESS, LOGIN_FAILURE, ACCESS_DENIED, CASE_CREATE, CASE_VIEW, CASE_UPDATE,
                                   -- TRACE_RUN, TRACE_SENSITIVITY, NOTE_ADD, MESSAGE_ADD, DECISION_SET, REPORT_GENERATE,
                                   -- USER_CREATE, USER_UPDATE, USER_DISABLE, USER_ENABLE (D44)
  entity_type VARCHAR(30) NULL, entity_id VARCHAR(40) NULL, details_json JSON NULL,
  success BOOLEAN NOT NULL, ip VARCHAR(45) NULL, created_at DATETIME(3) NOT NULL,
  INDEX (created_at), INDEX (user_id));
```
Seed (Flyway V2 or a `CommandLineRunner` in the dev profile): `admin` (ADMIN) and `inv1`, `inv2` (INVESTIGATOR), with passwords from `.env`.

## 4. Analytics API (FastAPI, internal; every request needs header `X-Internal-Key`)
| Method & path | Purpose |
|---|---|
| `GET /health` | status + `data_version` (SHA-256 of the DuckDB build manifest, excluding its build time: D23) + model version |
| `GET /transactions/search?bank=&account=&from_ts=&to_ts=&min_usd=&max_usd=&limit=50&offset=0` | search (no labels in output) |
| `GET /transactions/{tx_id}` | raw record: all original fields except `Is Laundering` + USD amount + risk score |
| `GET /accounts/{account_key}/summary` | bank, entity name, first/last seen, in/out counts and USD totals |
| `POST /trace` | body = TraceParams → TraceResult (§6) |
| `POST /trace/sensitivity` | TraceParams without method → `{proportional, fifo, suspected_first, ranges}` |
| `POST /risk/explain` | `{tx_ids:[...]}` (max 500) → per tx: score, base_value, top_reasons[3], shap_values |
| `POST /message/analyze` | (optional O1) `{text}` → `{cues[], identifiers[], score, score_title, score_band, top_terms[], checker_version, note}` (04 §5, D52); 503 if `make train-message` has not run |

Implementation (M4, D41): `analytics/fraudtrace/api/`; the contract is exported to `docs/openapi-analytics.json` (`make openapi`; a test keeps it in sync). Every endpoint requires `X-Internal-Key` (401 otherwise); the service refuses to start without a proper key. Errors use the backend's shape `{timestamp, status, error, message, path}`: 401 bad key, 404 unknown transaction/account, 422 invalid parameters (bounds of §7, unknown fields, a self-transfer as trace source). `risk_score` is `null` with `risk_score_status = "NOT_AVAILABLE"` until M5; `model_version` is `null`. `/risk/explain` was added in M5 and `/message/analyze` in O1.

## 5. Backend public API (Spring Boot, prefix `/api`, JWT required except login)
| Method & path | Role | Notes |
|---|---|---|
| `POST /auth/login` | — | → `{token, expiresAt, user}`; audit success/failure |
| `GET /auth/me` | any | |
| `GET /cases?status=&origin=&from=&to=&sort=risk|date&page=` | any | queue; `from`/`to` = yyyy-MM-dd (UTC, inclusive) on the day the case was opened (M9) |
| `POST /cases` | any | `{sourceTxId, complaintSummary}`; validates the tx exists via analytics |
| `GET /cases/{id}` | any | case + latest decision + trace run list + message evidence + notes; audit CASE_VIEW |
| `PATCH /cases/{id}` | any | `{status?, assignedTo?}` |
| `GET /transactions/search` / `GET /transactions/{txId}` | any | proxied to analytics |
| `GET /accounts/{key}/summary` | any | proxied |
| `POST /cases/{id}/traces` | any | params → calls analytics `/trace`, stores a trace_run, returns it |
| `POST /cases/{id}/traces/sensitivity` | any | calls `/trace/sensitivity`, stores 3 runs |
| `GET /traces/{traceId}` | any | stored run |
| `POST /traces/{traceId}/risk` | any | risk explanations for that run's edges (cached in memory) |
| `POST /cases/{id}/notes`, `GET /cases/{id}/notes` | any | append-only |
| `POST /cases/{id}/decision` | any | `{outcome, rationale, traceRunId}` |
| `POST /cases/{id}/messages` | any | optional O1; body `{text}` only; calls `/message/analyze` and stores the message as VICTIM_SUPPLIED evidence on the case (stored even if the checker is unavailable, analysis then NOT AVAILABLE); audit MESSAGE_ADD. `GET` lists them. No update/delete (D52) |
| `POST /cases/{id}/reports` | any | `{traceRunId}` → generates PDF; `GET /reports/{id}/download` (re-checks the SHA-256; header `X-Report-SHA256`); `GET /cases/{id}/reports` and `GET /reports?page=&size=` list them (D48) |
| `GET /admin/users`, `POST /admin/users`, `PATCH /admin/users/{id}` | ADMIN | |
| `GET /admin/audit?user=&action=&from=&to=&page=` | ADMIN | |
| `POST /admin/seed-cases` | ADMIN | used only by `make seed`: `{cases:[{sourceTxId, complaintSummary}]}` → simulated cases; skips existing (D44) |
Errors use one JSON shape: `{timestamp, status, error, message, path}` (the analytics API uses the same shape). Access denied → 403 + audit `ACCESS_DENIED` (report TC1).

## 6. TraceParams and TraceResult (shared contract; generate TS and Java types from it)
```jsonc
// TraceParams
{ "source_tx_id": 123456, "method": "PROPORTIONAL",   // PROPORTIONAL | FIFO | SUSPECTED_FIRST
  "window_hours": 120, "hop_limit": 6, "min_follow_usd": null,  // null → max(1.0, 0.001*source amount)
  "max_accounts": 300, "opening_balance_mode": "ESTIMATED" }    // ESTIMATED | ZERO
// Bounds (§7) are checked by the backend and the analytics API, not by the engine (D31).

// TraceResult
{ "engine_version": "1.0.0", "data_version": "…", "params": { … resolved values … },
  "source": { "tx_id": 123456, "from_account": "B70-8000A1", "to_account": "B12-80ACE2",
              "ts": "2022-09-03T10:15", "amount_usd": 20000.0 },
  "nodes": [ { "account": "B12-80ACE2", "bank": "12", "entity_name": "…", "hop": 1,
               "opening_balance_usd": 10000.0, "received_attributed_usd": 20000.0,
               "sent_attributed_usd": 10000.0, "held_attributed_usd": 10000.0,
               "first_activated_ts": "…", "flags": ["OPENING_BALANCE_ESTIMATED"] } ],
  "edges": [ { "tx_id": 123457, "from": "…", "to": "…", "ts": "…", "hop": 2,
               "observed_usd": 15000.0, "attributed_usd": 10000.0, "unattributed_usd": 5000.0,
               "unresolved_usd": 0.0, "payment_format": "ACH",
               "original": { "amount_paid": 15000.0, "payment_currency": "US Dollar",
                             "amount_received": 15000.0, "receiving_currency": "US Dollar" },
               "status": "TRACED" } ],                 // SOURCE | TRACED
  "exit_edges": [ { "tx_id": 1, "from": "…", "to": "…", "attributed_usd": 0.5,
                    "status": "EXIT_BELOW_THRESHOLD" } ],   // | EXIT_RETURNED_TO_VICTIM | EXIT_HOP_LIMIT | EXIT_SIZE_CAP
  "summary": { "source_amount_usd": 20000.0, "held_in_traced_accounts_usd": 20000.0,
               "returned_to_victim_usd": 0, "exited_hop_limit_usd": 0, "exited_below_threshold_usd": 0, "exited_size_cap_usd": 0,
               "conservation_check": "PASS", "accounts": 2, "edges": 2, "max_hop_reached": 2,
               "truncated": false, "runtime_ms": 412 },
  "patterns": [ { "type": "SPLIT_MERGE", "accounts": ["…"], "tx_ids": [1,2,3,4],
                  "details": { "source": "…", "merge": "…", "branches": [[1,3],[2,4]] },
                  "explanation": "Funds split from A into 2 routes that re-joined at D within 9 h." } ],
  "flags": [ { "code": "UNEXPLAINED_SHORTFALL", "account": "…", "tx_id": 1,
               "message": "Account sent 500.00 USD more than its known balance. Its balance before 1 Sep 2022 is not in the dataset, so money it held earlier cannot be seen." } ],
  "assumptions": [ "Allocation method: Proportional — …", "Opening balance: estimated lower bound — …",
                   "Currency converted to USD at dataset-derived rates", "Window 120 h, hop limit 6" ],
  "evidence_completeness": { "checks": [ {"name": "Opening balances known", "status": "ESTIMATED"},
                                         {"name": "Trace complete (no size cap)", "status": "YES"},
                                         {"name": "All suspected funds followed to window end", "status": "NO", "detail": "…"},
                                         {"name": "Risk scores available", "status": "YES"},
                                         {"name": "Victim-supplied message", "status": "NOT_AVAILABLE"} ],
                             "score": "3/5" } }
```
Account key format: `"{bank}-{account}"` (rule R1). Timestamps are ISO-8601 strings in UTC (the dataset has no time zone).

## 7. Security
- Spring Security stateless JWT (HS256, secret from `.env`, ≥ 32 bytes); BCrypt cost 10; CORS restricted to the frontend origin.
- RBAC with `@PreAuthorize`; the frontend hides admin pages, but the backend enforces.
- Analytics binds to `127.0.0.1` and rejects requests without the correct `X-Internal-Key`.
- Validation: Bean Validation on DTOs; parameter bounds (window 1–720 h, hop 1–10, max_accounts 10–1000). The bounds are enforced in the backend and the analytics API only; the tracing engine accepts any positive values (the benchmark uses e.g. `max_accounts = 3`; D31).
- **Analytics responses are validated** before they are stored or shown (Stage I §5.5; D32): the backend checks every analytics response against the §6 contract (required fields, types, enum values), and for a TraceResult also `conservation_check = PASS` and the per-edge invariants `0 ≤ attributed ≤ observed` and `attributed + unattributed + unresolved = observed`. An invalid response → HTTP 502 with the standard error shape, nothing stored, and an audit row with `success = false`.
- Audit writes go through one `AuditService` (used by controllers and the auth handlers), so each action is logged exactly once (TC17).

## 8. Report PDF (OpenPDF, generated in the backend)
Sections in order: (1) header — case ref, generated time, user, report SHA-256, **NOT REVIEWED** banner if no decision; (2) reported transaction; (3) parameters + assumptions; (4) summary amounts + conservation check; (5) sensitivity table across the 3 methods if a sensitivity run exists; (6) accounts table (hop, held attributed, flags); (7) traced transactions table (IDs, time, observed/attributed/unresolved, risk score, top reason); (8) patterns with transaction IDs; (9) victim-supplied message evidence or **NOT AVAILABLE**; (10) investigator notes and decision; (11) limitations (from 01_REQUIREMENTS §7); (12) versions — data, engine, model, checker. No statement of guilt anywhere (TC16). Implementation details (hashes, diagram, file storage): D48.
