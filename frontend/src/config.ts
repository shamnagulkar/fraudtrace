/** Frontend settings in one place (CLAUDE.md: "configurable" -> one config file). */

/** Risk colour bands for display only. They are NOT decisions (05_UI "Graph rules"). */
export const RISK_BANDS = { mediumFrom: 0.3, highFrom: 0.7 }

/** Above this many traced accounts the graph shows the top accounts and groups the rest (05_UI). */
export const GRAPH_MAX_NODES = 300
/** How many accounts stay visible when grouping is needed. */
export const GRAPH_TOP_N = 150

/** Parameter bounds, mirrored from the backend (02 §7, D31): the backend checks them again. */
export const BOUNDS = {
  windowHours: { min: 1, max: 720, default: 120 },
  hopLimit: { min: 1, max: 10, default: 6 },
  maxAccounts: { min: 10, max: 1000, default: 300 },
}

/** Fixed limitations shown with every result (01_REQUIREMENTS §7). */
export const LIMITATIONS = [
  'The data is synthetic (IBM AMLworld) money-laundering data, not real APP-fraud data. The reported transaction is a simulated starting point.',
  'There are no true account balances. The opening balance is estimated as a lower bound.',
  'Amounts are converted to USD using exchange rates derived from the dataset itself.',
  'Allocation methods are accounting assumptions, not facts. Results are shown as a range.',
  'Detected patterns are leads, not proof. Legitimate payroll or merchant flows can look similar.',
  'Results on synthetic data do not prove real-world accuracy.',
]
