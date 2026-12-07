# 07 — Implementation Roadmap

**No calendar dates.** The project is built continuously, as fast as possible, milestone by milestone in this order. Each milestone ends with: tests green → commit + push to GitHub (push only when all tests pass; D33) → short summary in `docs/PROGRESS.md`. Then the next milestone starts.

| # | Milestone | Definition of done |
|---|---|---|
| **M0** | Repo + environment | Monorepo layout, Makefile, `.gitignore` (data/ excluded), `.env.example`, README with pinned versions; Python/Java/Node/MySQL installed via Homebrew (macOS) or apt (WSL2/Ubuntu), and the README covers both; `pytest`, `mvn test`, `npm test` run (empty); pushed to GitHub |
| **M1** | Data pipeline | `make data` builds DuckDB from the 3 raw files with rules R1–R9; FX rates; attempts parsed and joined; `verify.py` prints every fact in 03_DATA §2; data tests pass |
| **M2** | **Tracing engine** (critical) | Passes **all benchmark cases (B01–B15)** + invariants + equivalence + determinism tests; CLI prints a summary |
| **M3** | Pattern detection + sensitivity | 5 patterns with explanations; benchmark pattern expectations pass |
| **M4** | Analytics API | FastAPI endpoints with the internal key; label-leak test; OpenAPI exported; trace p95 measured |
| **M5** | Risk model + SHAP | Leakage test; TC6 check; variants A/B + baselines; metrics in `results/`; `tx_scores`; `/risk/explain` + reasons; additivity test |
| **M6** | Backend | Auth/JWT/RBAC, users, cases, trace runs, notes, decisions, audit, analytics client with response validation (02 §7); TC1/TC17; `make seed` |
| **M7** | Frontend | S1–S6 against the real backend; graph rules; sensitivity view; decision flow |
| **M8** | Report PDF | Report sections; NOT REVIEWED / NOT AVAILABLE; SHA-256; TC4/TC16 |
| **M9** | Integration + E2E | Playwright smoke test; full demo on seed cases; bug-fix pass → tag `v1.0-mvp` |
| **M10** | Evaluation | `make eval` → E1–E5 tables/figures; defaults justified; DECISION_LOG updated |
| **M11** | Optional O1 (then O2/O3) | Message checker + E6 |
| **M12** | Final report material | Results chapter from `results/`; demo script; viva notes explaining every module |

If teammates work in parallel: P1 data+tracing (M1–M4), P2 risk (M5), P3 backend (M6), P4 frontend (M7). P3/P4 can start early against mocked responses built from 02_ARCHITECTURE §6.

Rule: if time gets short, cut from the **optional** list first, never from M2, M3, M8 or E1/E2.

## Risks and fallbacks
| Risk | Fallback (already allowed by the spec) |
|---|---|
| Trace too slow on a laptop | lower `max_accounts` / raise ε; precompute per-account offsets; report the measured latency honestly |
| Graph too big to render | top-N + grouped branches (05_UI) |
| DuckDB build runs out of memory | lower `memory_limit`, `threads=2`; build per-table |
| Spring ↔ FastAPI integration delays | freeze the JSON contract early; mock with WireMock / MSW |
| Risk model is weak without payment format | that is a finding, not a failure: report A vs B honestly |
| Time runs short | drop O1–O3 first. **Never** drop M2, M3, M8 or E1/E2 |

## How to use Claude Code
1. Put this folder into the repo root, then open Claude Code in the repo.
2. First prompt: "Read CLAUDE.md and all files in docs/. Summarise the project in 10 lines and list any contradictions or questions. Do not write code yet."
3. Then: "Implement milestone M0 only." … then M1, M2, … one at a time. Review the diff and run the tests yourself after each milestone.
