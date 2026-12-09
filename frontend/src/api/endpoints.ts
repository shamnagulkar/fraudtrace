import { api, downloadFile } from './client'
import type {
  AccountSummary, AuditEntry, CaseDetail, CaseSummary, DecisionDto, LoginResponse, MessageDto, Method, NoteDto, Outcome, Page,
  ReportDto, RiskResponse, SensitivityResponse, TraceRun, TransactionRecord, User,
} from './types'

/** Trace parameters as the backend takes them; a missing field means "engine default". */
export interface TraceParamsInput {
  method?: Method
  windowHours?: number
  hopLimit?: number
  minFollowUsd?: number | null
  maxAccounts?: number
  openingBalanceMode?: 'ESTIMATED' | 'ZERO'
}

const qs = (params: Record<string, string | number | undefined | null>) => {
  const p = new URLSearchParams()
  Object.entries(params).forEach(([k, v]) => { if (v !== undefined && v !== null && v !== '') p.set(k, String(v)) })
  const s = p.toString()
  return s ? `?${s}` : ''
}

export const endpoints = {
  login: (username: string, password: string) => api<LoginResponse>('POST', '/auth/login', { username, password }),
  me: () => api<User>('GET', '/auth/me'),

  cases: (f: { status?: string; origin?: string; from?: string; to?: string; sort?: string; page?: number; size?: number }) =>
    api<Page<CaseSummary>>('GET', `/cases${qs(f)}`),
  createCase: (sourceTxId: number, complaintSummary: string) =>
    api<CaseSummary>('POST', '/cases', { sourceTxId, complaintSummary }),
  case: (id: number) => api<CaseDetail>('GET', `/cases/${id}`),
  updateCase: (id: number, body: { status?: string; assignedTo?: number | null }) =>
    api<CaseSummary>('PATCH', `/cases/${id}`, body),

  searchTransactions: (f: Record<string, string | number | undefined>) =>
    api<Page<TransactionRecord> & { limit: number; offset: number }>('GET', `/transactions/search${qs(f)}`),
  transaction: (txId: number) => api<TransactionRecord>('GET', `/transactions/${txId}`),
  account: (key: string) => api<AccountSummary>('GET', `/accounts/${encodeURIComponent(key)}/summary`),

  runTrace: (caseId: number, params: TraceParamsInput) => api<TraceRun>('POST', `/cases/${caseId}/traces`, params),
  runSensitivity: (caseId: number, params: TraceParamsInput) =>
    api<SensitivityResponse>('POST', `/cases/${caseId}/traces/sensitivity`, params),
  traceRun: (id: number) => api<TraceRun>('GET', `/traces/${id}`),
  risk: (traceId: number) => api<RiskResponse>('POST', `/traces/${traceId}/risk`),

  generateReport: (caseId: number, traceRunId: number) => api<ReportDto>('POST', `/cases/${caseId}/reports`, { traceRunId }),
  caseReports: (caseId: number) => api<ReportDto[]>('GET', `/cases/${caseId}/reports`),
  reports: (page = 0, size = 20) => api<Page<ReportDto>>('GET', `/reports${qs({ page, size })}`),
  downloadReport: (r: ReportDto) => downloadFile(`/reports/${r.id}/download`, `${r.caseRef}_report_${r.id}.pdf`),
  addNote: (caseId: number, body: string) => api<NoteDto>('POST', `/cases/${caseId}/notes`, { body }),
  addMessage: (caseId: number, text: string) => api<MessageDto>('POST', `/cases/${caseId}/messages`, { text }),
  decide: (caseId: number, outcome: Outcome, rationale: string, traceRunId: number | null) =>
    api<DecisionDto>('POST', `/cases/${caseId}/decision`, { outcome, rationale, traceRunId }),

  users: () => api<User[]>('GET', '/admin/users'),
  createUser: (u: { username: string; fullName: string; role: string; password: string }) =>
    api<User>('POST', '/admin/users', u),
  updateUser: (id: number, body: { active?: boolean; role?: string; fullName?: string }) =>
    api<User>('PATCH', `/admin/users/${id}`, body),
  audit: (f: { user?: string; action?: string; from?: string; to?: string; page?: number; size?: number }) =>
    api<Page<AuditEntry>>('GET', `/admin/audit${qs(f)}`),
}
