import type { RiskResponse, TraceResult, TraceRun, TransactionRecord } from '../api/types'

/** Victim V pays A 1000 USD (tx 1); A sends 800 to B (tx 2, 600 attributed); A sends 5 below the threshold (tx 3). */
export const result: TraceResult = {
  engine_version: '1.0.0', data_version: 'data-test',
  params: { source_tx_id: 1, method: 'PROPORTIONAL', window_hours: 120, hop_limit: 6, min_follow_usd: 10, max_accounts: 300, opening_balance_mode: 'ESTIMATED' },
  source: { tx_id: 1, from_account: '70-V', to_account: '12-A', ts: '2022-09-03T10:15', amount_usd: 1000 },
  nodes: [
    { account: '12-A', bank: '12', entity_name: null, hop: 1, opening_balance_usd: 0, received_attributed_usd: 1000, sent_attributed_usd: 600, held_attributed_usd: 395, first_activated_ts: '2022-09-03T10:15', flags: ['OPENING_BALANCE_ESTIMATED'] },
    { account: '15-B', bank: '15', entity_name: null, hop: 2, opening_balance_usd: 0, received_attributed_usd: 600, sent_attributed_usd: 0, held_attributed_usd: 600, first_activated_ts: '2022-09-03T12:00', flags: [] },
  ],
  edges: [
    { tx_id: 1, from: '70-V', to: '12-A', ts: '2022-09-03T10:15', hop: 1, observed_usd: 1000, attributed_usd: 1000, unattributed_usd: 0, unresolved_usd: 0, payment_format: 'ACH', original: null, status: 'SOURCE' },
    { tx_id: 2, from: '12-A', to: '15-B', ts: '2022-09-03T12:00', hop: 2, observed_usd: 800, attributed_usd: 600, unattributed_usd: 150, unresolved_usd: 50, payment_format: 'Wire', original: null, status: 'TRACED' },
  ],
  exit_edges: [{ tx_id: 3, from: '12-A', to: '20-C', ts: '2022-09-03T13:00', hop: 2, observed_usd: 5, attributed_usd: 5, status: 'EXIT_BELOW_THRESHOLD' }],
  summary: { source_amount_usd: 1000, held_in_traced_accounts_usd: 995, returned_to_victim_usd: 0, exited_hop_limit_usd: 0, exited_below_threshold_usd: 5, exited_size_cap_usd: 0, conservation_check: 'PASS', accounts: 2, edges: 2, max_hop_reached: 2, truncated: false, runtime_ms: 4 },
  patterns: [{ type: 'RAPID_PASS_THROUGH', accounts: ['12-A'], tx_ids: [1, 2], details: {}, explanation: 'Account 12-A passed on 80% of what it received within 2 h.' }],
  flags: [{ code: 'UNEXPLAINED_SHORTFALL', account: '12-A', tx_id: 2, message: 'Account sent more than its known balance.' }],
  assumptions: ['Allocation method: Proportional', 'Window 120 h, hop limit 6'],
  evidence_completeness: { checks: [{ name: 'Opening balances known', status: 'ESTIMATED' }, { name: 'Risk scores available', status: 'YES' }, { name: 'Victim-supplied message', status: 'NOT_AVAILABLE' }], score: '1/3' },
}

export const run: TraceRun = {
  id: 7, caseId: 3, method: 'PROPORTIONAL', totalAttributedHeldUsd: 995, accounts: 2, edges: 2, truncated: false,
  dataVersion: 'data-test', engineVersion: '1.0.0', modelVersion: 'risk-B-test', createdBy: 2, createdAt: '2026-12-08T10:00:00Z',
  params: result.params, result,
}

export const risk: RiskResponse = {
  traceRunId: 7, modelVersion: 'risk-B-test', note: 'Supporting evidence only.',
  items: [
    { tx_id: 1, status: 'SCORED', score: 0.42, top_reasons: [{ feature: 'log_amount_usd', value: 6.9, shap: 0.4, tx_id: 1, text: 'Amount of 1,000.00 USD.' }] },
    { tx_id: 2, status: 'SCORED', score: 0.91, top_reasons: [
      { feature: 'is_new_payee', value: 1, shap: 2, tx_id: 2, text: 'First ever payment from this account to this payee.' },
      { feature: 'sender_out_count_24h', value: 4, shap: 0.5, tx_id: 2, text: 'The sender made 4 payment(s) in the previous 24 h.' },
      { feature: 'hour_of_day', value: 12, shap: 0.1, tx_id: 2, text: 'Sent between 12:00 and 12:59.' }] },
    { tx_id: 3, status: 'SCORED', score: 0.1, top_reasons: [] },
  ],
}

export const record2: TransactionRecord = {
  tx_id: 2, ts: '2022-09-03T12:00', from_bank: '12', from_account: 'A', from_key: '12-A', to_bank: '15', to_account: 'B',
  to_key: '15-B', amount_paid: 740, payment_currency: 'Euro', amount_received: 800, receiving_currency: 'US Dollar',
  payment_format: 'Wire', amount_usd: 800, is_self_transfer: false, risk_score: 0.91, risk_score_status: 'SCORED',
  risk_model_version: 'risk-B-test',
}

/** The same trace with a second, parallel transfer A -> B (tx 4, 400 attributed). */
export const parallelResult: TraceResult = {
  ...result,
  edges: [...result.edges, { ...result.edges[1], tx_id: 4, ts: '2022-09-03T12:30', observed_usd: 400, attributed_usd: 400, unattributed_usd: 0, unresolved_usd: 0 }],
  nodes: [result.nodes[0], { ...result.nodes[1], received_attributed_usd: 1000, held_attributed_usd: 1000 }],
}
export const parallelRun: TraceRun = { ...run, result: parallelResult }
