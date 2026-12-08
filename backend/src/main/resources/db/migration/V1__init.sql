-- FraudTrace schema (02_ARCHITECTURE §3). MySQL ignores inline "REFERENCES" on a column,
-- so every foreign key is written as a FOREIGN KEY constraint (D44).
-- There is NO ground-truth column anywhere: the seed answer key lives only in results/.

CREATE TABLE users (
  id BIGINT AUTO_INCREMENT PRIMARY KEY,
  username VARCHAR(50) NOT NULL UNIQUE,
  password_hash VARCHAR(100) NOT NULL,
  full_name VARCHAR(100) NOT NULL,
  role ENUM('ADMIN','INVESTIGATOR') NOT NULL,
  active BOOLEAN NOT NULL DEFAULT TRUE,
  created_at DATETIME(3) NOT NULL
);

CREATE TABLE cases (
  id BIGINT AUTO_INCREMENT PRIMARY KEY,
  case_ref VARCHAR(20) NOT NULL UNIQUE,               -- e.g. FT-2026-0001
  source_tx_id BIGINT NOT NULL,                       -- DuckDB transactions.tx_id
  source_amount_usd DECIMAL(18,2) NOT NULL,
  source_risk_score DOUBLE NULL,
  complaint_summary VARCHAR(1000) NULL,
  origin ENUM('SIMULATED_COMPLAINT','MANUAL') NOT NULL,
  status ENUM('OPEN','IN_REVIEW','CLOSED') NOT NULL DEFAULT 'OPEN',
  created_by BIGINT NOT NULL,
  assigned_to BIGINT NULL,
  created_at DATETIME(3) NOT NULL,
  updated_at DATETIME(3) NOT NULL,
  CONSTRAINT fk_cases_created_by FOREIGN KEY (created_by) REFERENCES users(id),
  CONSTRAINT fk_cases_assigned_to FOREIGN KEY (assigned_to) REFERENCES users(id),
  INDEX ix_cases_source (source_tx_id)
);

CREATE TABLE trace_runs (
  id BIGINT AUTO_INCREMENT PRIMARY KEY,
  case_id BIGINT NOT NULL,
  method ENUM('PROPORTIONAL','FIFO','SUSPECTED_FIRST') NOT NULL,
  params_json JSON NOT NULL,                          -- resolved parameters, as the engine used them
  result_json LONGTEXT NOT NULL,                      -- full TraceResult from analytics, stored as received
  total_attributed_held_usd DECIMAL(18,2) NULL,
  accounts_count INT NULL,
  edges_count INT NULL,
  truncated BOOLEAN NOT NULL,
  data_version VARCHAR(64) NOT NULL,
  engine_version VARCHAR(20) NOT NULL,
  model_version VARCHAR(64) NULL,
  created_by BIGINT NOT NULL,
  created_at DATETIME(3) NOT NULL,
  CONSTRAINT fk_trace_runs_case FOREIGN KEY (case_id) REFERENCES cases(id),
  CONSTRAINT fk_trace_runs_user FOREIGN KEY (created_by) REFERENCES users(id)
);

CREATE TABLE notes (                                  -- append-only: no update/delete endpoints
  id BIGINT AUTO_INCREMENT PRIMARY KEY,
  case_id BIGINT NOT NULL,
  author_id BIGINT NOT NULL,
  body TEXT NOT NULL,
  created_at DATETIME(3) NOT NULL,
  CONSTRAINT fk_notes_case FOREIGN KEY (case_id) REFERENCES cases(id),
  CONSTRAINT fk_notes_author FOREIGN KEY (author_id) REFERENCES users(id)
);

CREATE TABLE decisions (                              -- latest row = current decision; history kept
  id BIGINT AUTO_INCREMENT PRIMARY KEY,
  case_id BIGINT NOT NULL,
  outcome ENUM('ESCALATE','NO_FURTHER_ACTION','NEEDS_MORE_INFO') NOT NULL,
  rationale TEXT NOT NULL,
  trace_run_id BIGINT NULL,
  decided_by BIGINT NOT NULL,
  decided_at DATETIME(3) NOT NULL,
  CONSTRAINT fk_decisions_case FOREIGN KEY (case_id) REFERENCES cases(id),
  CONSTRAINT fk_decisions_trace FOREIGN KEY (trace_run_id) REFERENCES trace_runs(id),
  CONSTRAINT fk_decisions_user FOREIGN KEY (decided_by) REFERENCES users(id)
);

CREATE TABLE message_evidence (                       -- optional O1 (not used before M7+)
  id BIGINT AUTO_INCREMENT PRIMARY KEY,
  case_id BIGINT NOT NULL,
  source ENUM('VICTIM_SUPPLIED') NOT NULL,
  message_text TEXT NOT NULL,
  score DOUBLE NULL,
  cues_json JSON NULL,
  checker_version VARCHAR(64) NULL,
  added_by BIGINT NOT NULL,
  created_at DATETIME(3) NOT NULL,
  CONSTRAINT fk_messages_case FOREIGN KEY (case_id) REFERENCES cases(id),
  CONSTRAINT fk_messages_user FOREIGN KEY (added_by) REFERENCES users(id)
);

CREATE TABLE reports (                                -- filled from M8
  id BIGINT AUTO_INCREMENT PRIMARY KEY,
  case_id BIGINT NOT NULL,
  trace_run_id BIGINT NOT NULL,
  file_path VARCHAR(255) NOT NULL,
  sha256 CHAR(64) NOT NULL,
  reviewed BOOLEAN NOT NULL,
  generated_by BIGINT NOT NULL,
  created_at DATETIME(3) NOT NULL,
  CONSTRAINT fk_reports_case FOREIGN KEY (case_id) REFERENCES cases(id),
  CONSTRAINT fk_reports_trace FOREIGN KEY (trace_run_id) REFERENCES trace_runs(id),
  CONSTRAINT fk_reports_user FOREIGN KEY (generated_by) REFERENCES users(id)
);

CREATE TABLE audit_log (                              -- append-only; written only by AuditService
  id BIGINT AUTO_INCREMENT PRIMARY KEY,
  user_id BIGINT NULL,
  username VARCHAR(50) NULL,
  action VARCHAR(50) NOT NULL,
  entity_type VARCHAR(30) NULL,
  entity_id VARCHAR(40) NULL,
  details_json JSON NULL,
  success BOOLEAN NOT NULL,
  ip VARCHAR(45) NULL,
  created_at DATETIME(3) NOT NULL,
  INDEX ix_audit_created (created_at),
  INDEX ix_audit_user (user_id)
);
