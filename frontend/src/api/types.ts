/** Types for the backend API and the shared trace contract (02 §5 and §6). No label fields exist here (CLAUDE.md rule 5). */

export type Role = 'ADMIN' | 'INVESTIGATOR'
export type Method = 'PROPORTIONAL' | 'FIFO' | 'SUSPECTED_FIRST'
export type CaseStatus = 'OPEN' | 'IN_REVIEW' | 'CLOSED'
export type CaseOrigin = 'SIMULATED_COMPLAINT' | 'MANUAL'
export type Outcome = 'ESCALATE' | 'NO_FURTHER_ACTION' | 'NEEDS_MORE_INFO'

export interface User { id: number; username: string; fullName: string; role: Role; active: boolean; createdAt: string }
export interface LoginResponse { token: string; expiresAt: string; user: User }
export interface Page<T> { items: T[]; page: number; size: number; total: number }

export interface CaseSummary {
  id: number; caseRef: string; status: CaseStatus; origin: CaseOrigin; createdAt: string
  sourceTxId: number; sourceAmountUsd: number; sourceRiskScore: number | null; assignedTo: string | null
  lastTrace: { traceRunId: number; method: Method; accounts: number; createdAt: string } | null
  decision: Outcome | null
}
export interface DecisionDto { id: number; outcome: Outcome; rationale: string; traceRunId: number | null; decidedBy: string; decidedAt: string }
/** The message checker's output (optional O1). Shown in this order: cues, identifiers, then the score. */
export interface MessageAnalysis {
  cues: { code: string; description: string; evidence: string }[]
  identifiers: { type: 'URL' | 'PHONE' | 'UPI_ID' | 'ACCOUNT_NUMBER'; value: string }[]
  score: number; score_title: string; score_band: 'LIKELY_SCAM' | 'UNCLEAR' | 'LIKELY_GENUINE'
  top_terms: { term: string; weight: number }[]; checker_version: string; note: string
}
/** A victim-supplied message attached to the case by an investigator; never linked to a transaction (TC15). */
export interface MessageDto {
  id: number; source: 'VICTIM_SUPPLIED'; text: string; addedBy: string; createdAt: string
  analysisStatus: 'ANALYZED' | 'NOT_AVAILABLE'; analysis: MessageAnalysis | null; analysisProblem: string | null
}
export interface NoteDto { id: number; author: string; body: string; createdAt: string }
export interface TraceRunSummary {
  id: number; method: Method; totalAttributedHeldUsd: number; accounts: number; edges: number; truncated: boolean
  dataVersion: string; engineVersion: string; modelVersion: string | null; createdBy: string; createdAt: string
}
export interface CaseDetail {
  id: number; caseRef: string; status: CaseStatus; origin: CaseOrigin; sourceTxId: number; sourceAmountUsd: number
  sourceRiskScore: number | null; complaintSummary: string | null; createdBy: string; assignedTo: string | null
  createdAt: string; updatedAt: string; latestDecision: DecisionDto | null; decisions: DecisionDto[]
  traceRuns: TraceRunSummary[]; notes: NoteDto[]; messageEvidence: MessageDto[]
}

/** A transaction record as the analytics service returns it (FR7: everything except the label). */
export interface TransactionRecord {
  tx_id: number; ts: string; from_bank: string; from_account: string; from_key: string
  to_bank: string; to_account: string; to_key: string; amount_paid: number; payment_currency: string
  amount_received: number; receiving_currency: string; payment_format: string; amount_usd: number
  is_self_transfer: boolean; risk_score: number | null
  risk_score_status: 'SCORED' | 'NOT_SCORED_SELF_TRANSFER' | 'NOT_AVAILABLE' | 'NOT_FOUND'
  risk_model_version: string | null
}
export interface AccountSummary {
  account_key: string; bank: string; account: string; bank_name: string | null; entity_name: string | null
  first_seen: string | null; last_seen: string | null; in_count: number; in_usd: number; out_count: number
  out_usd: number; self_transfer_count: number
}

export interface TraceNode {
  account: string; bank: string | null; entity_name: string | null; hop: number; opening_balance_usd: number
  received_attributed_usd: number; sent_attributed_usd: number; held_attributed_usd: number
  first_activated_ts: string; flags: string[]
}
export type EdgeStatus = 'SOURCE' | 'TRACED'
export type ExitStatus = 'EXIT_RETURNED_TO_VICTIM' | 'EXIT_HOP_LIMIT' | 'EXIT_BELOW_THRESHOLD' | 'EXIT_SIZE_CAP'
export interface TraceEdge {
  tx_id: number; from: string; to: string; ts: string; hop: number; observed_usd: number; attributed_usd: number
  unattributed_usd: number; unresolved_usd: number; payment_format: string | null
  original: { amount_paid: number; payment_currency: string; amount_received: number; receiving_currency: string } | null
  status: EdgeStatus
}
export interface ExitEdge { tx_id: number; from: string; to: string; ts: string; hop: number; observed_usd: number; attributed_usd: number; status: ExitStatus }
export interface Pattern { type: string; accounts: string[]; tx_ids: number[]; details: Record<string, unknown>; explanation: string }
export interface Flag { code: string; account: string | null; tx_id: number | null; message: string }
export interface TraceSummary {
  source_amount_usd: number; held_in_traced_accounts_usd: number; returned_to_victim_usd: number
  exited_hop_limit_usd: number; exited_below_threshold_usd: number; exited_size_cap_usd: number
  conservation_check: string; accounts: number; edges: number; max_hop_reached: number; truncated: boolean; runtime_ms: number
}
export interface TraceResult {
  engine_version: string; data_version: string; params: Record<string, unknown>
  source: { tx_id: number; from_account: string; to_account: string; ts: string; amount_usd: number }
  nodes: TraceNode[]; edges: TraceEdge[]; exit_edges: ExitEdge[]; summary: TraceSummary; patterns: Pattern[]
  flags: Flag[]; assumptions: string[]
  evidence_completeness: { checks: { name: string; status: string; detail?: string | null }[]; score: string }
}
export interface TraceRun {
  id: number; caseId: number; method: Method; totalAttributedHeldUsd: number; accounts: number; edges: number
  truncated: boolean; dataVersion: string; engineVersion: string; modelVersion: string | null; createdBy: number
  createdAt: string; params: Record<string, unknown>; result: TraceResult
}

export interface RiskReason { feature: string; value: number | null; shap: number; tx_id: number; text: string }
export interface RiskItem {
  tx_id: number; status: 'SCORED' | 'NOT_SCORED_SELF_TRANSFER' | 'NOT_FOUND' | 'NOT_AVAILABLE'
  score: number | null; top_reasons: RiskReason[]; message?: string | null; period_note?: string | null
}
export interface RiskResponse { traceRunId: number; modelVersion: string; note: string | null; items: RiskItem[] }

export interface MethodRange { values: Record<string, number>; min: number; max: number; min_methods: string[]; max_methods: string[] }
export interface SensitivityResponse {
  runs: TraceRun[]
  ranges: { total_held: MethodRange; accounts: { account: string; traced_by: string[]; held: MethodRange }[] }
}

export interface AuditEntry {
  id: number; createdAt: string; userId: number | null; username: string | null; action: string
  entityType: string | null; entityId: string | null; detailsJson: string | null; success: boolean; ip: string | null
}

/** A generated report PDF (M8). `reviewed` = a decision existed when it was generated. */
export interface ReportDto {
  id: number; caseId: number; caseRef: string; traceRunId: number; method: Method | null; sha256: string
  reviewed: boolean; generatedBy: string; createdAt: string
}
