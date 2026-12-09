# 04 — Algorithms

All defaults live in `analytics/fraudtrace/config.py`.

## 1. Vocabulary
- **Source transaction e0** = the reported victim payment `V → v0` of amount `a0` (USD) at position `p0 = (ts_min0, tx_id0)`.
- **Active account** = an account that has received suspected (victim-derived) funds during the trace. `v0` is active from `p0`. The victim account `V` (the sender of e0) is **never activated**: a traced transfer back to `V` leaves the trace as `EXIT_RETURNED_TO_VICTIM` (D20).
- **Ledger** = for each active account, a list of **lots** `(amount_usd, suspected: bool, order)`. A lot is a pile of money with a known origin class. `order` increases with arrival.
- Per traced edge we report (Stage I report §9.5.2):
  - `observed` = transaction amount (fact)
  - `attributed` a* = the part estimated to be the victim's money (assumption-dependent)
  - `unattributed` = `observed − attributed − unresolved` (other known funds)
  - `unresolved` u = the part the known ledger cannot explain (the account sent more than it was known to hold)
  - Invariants: `0 ≤ a* ≤ observed`; `a* + unattributed + u = observed`.

## 2. Tracing engine (`tracing/engine.py`) — MVP core
### 2.1 Parameters (defaults)
| Param | Default | Why |
|---|---|---|
| `method` | PROPORTIONAL | the neutral middle estimate; FIFO and SUSPECTED_FIRST are shown in the sensitivity view |
| `window_hours` W | 120 (5 days) | 90% of IBM laundering attempts finish within ~4.6 days |
| `hop_limit` H | 6 (max 10) | the reported tx is hop 1; covers typical layering depth; the IBM headers mention up to 10 hops |
| `min_follow_usd` ε | `max(1.0, 0.001 × a0)` | stops "dust" from spreading through busy accounts |
| `max_accounts` N | 300 | keeps traces readable and fast; reaching it marks the trace `truncated` |
| `opening_balance_mode` | ESTIMATED | see 2.3 |

### 2.2 Allocation methods (`tracing/allocation.py`)
When active account `x` sends amount `a`, let `L` = total ledger, `S` = suspected part. `draw = min(a, L)`, `u = a − draw`.
| Method | Rule | Attributed a* |
|---|---|---|
| PROPORTIONAL | money leaves in the same mix as the balance; every lot shrinks by `draw/L` | `draw × S / L` |
| FIFO | oldest lots leave first (`order` ascending) | suspected amount consumed |
| SUSPECTED_FIRST | suspected lots leave first, then oldest | `min(draw, S)` — **upper bound** for the victim |

**Change from the Stage I report:** the report's "poison-type" method (attribute the whole transfer whenever any suspected funds are present) is replaced by SUSPECTED_FIRST. It gives the same answer in the report's own example (TC11 = 15,000), but unlike poison-type it never attributes more than the account actually received from the victim, so the report's invariant "attributed out ≤ suspected received" holds for all three methods. (DECISION_LOG D9.)

Report example (benchmark B02): opening balance 10,000, victim receipt 20,000, transfer out 15,000 → PROPORTIONAL 10,000; FIFO 5,000; SUSPECTED_FIRST 15,000.

### 2.3 Opening balance (rule R8)
No real balances exist. When account `y` is activated at position `p`:
- ESTIMATED (default): `opening(y) = max(0, Σ amount_usd received by y before p − Σ amount_usd sent by y before p)`, using all non-self transactions since the dataset start. This is a **lower bound** (it assumes zero balance on 1 Sep 2022). Flag `OPENING_BALANCE_ESTIMATED`.
- ZERO: `opening(y) = 0` (the most victim-favourable assumption; for comparison).
"Before p" means `ts_min < t` or (`ts_min = t` and `tx_id < id`). The opening lot is inserted **before** the first suspected lot (it is older).

### 2.4 Event processing (exact semantics — the reference is `benchmark/reference/ref_tracer.py`)
Events = transactions ordered by `(ts_min, tx_id)`. Eligible events: position `> p0` and `ts_min ≤ ts_min0 + W×60`. Skip self-transfers.
```
activate v0: ledger[v0] = [opening(v0) unsuspected, a0 suspected]; hop[v0] = 1; record e0 as SOURCE edge
for each eligible event o = (x → y, amount a) in order:
    if x not active and y not active: skip
    if x active: (a*, u) = Allocate(ledger[x], a, method)   else: a* = 0, u = 0
    if a* > 0:
        if y active:                       status = TRACED; hop[y] = min(hop[y], hop[x]+1)
        elif y == V:                       status = EXIT_RETURNED_TO_VICTIM  (V is never activated)
        elif hop[x] >= H:                  status = EXIT_HOP_LIMIT        (y not activated)
        elif a* < ε:                       status = EXIT_BELOW_THRESHOLD  (y not activated)
        elif active_count >= N:            status = EXIT_SIZE_CAP; truncated = true
        else: activate y at position(o) with opening(y); hop[y] = hop[x]+1; status = TRACED
        record the edge (observed a, attributed a*, unresolved u, status)
        if u > 0: flag UNEXPLAINED_SHORTFALL on x
    if y active:
        if status == TRACED: credit ledger[y] with lot (a*, suspected) and lot (a − a*, unsuspected)
        else:                credit ledger[y] with lot (a − a*, unsuspected)   # unrelated money mixing in
```
Notes:
- **Cycles** terminate naturally: a lot can be consumed only once, so nothing is double-counted (B05).
- **Same-minute order**: the dataset has minute resolution only, so ties are broken by `tx_id`. Stated as an assumption.
- **Hop** of an account is set when it is activated (`hop[x] + 1`) and lowered if a later traced edge reaches it from an account with a smaller hop. The lowered value is **not** passed on to accounts it has already sent money to (the reference tracer does exactly this; D21). An edge's hop = `hop[x] + 1` at the time of the edge.
- **Returned to victim** is checked before the hop-limit, threshold and size-cap exits, so money going back to `V` is always counted as returned (D20).
- **Unresolved money is credited to the receiver** as unsuspected funds: the receiver gets the lot `a − a*`, which includes `u`. This is a deliberate change from Stage I Alg. 9.3 line 11, which credited only `a − a* − u` (D28). The receiver really did receive `a`; leaving `u` out would make its ledger too small, so when it later sent the money on, the same missing amount would be flagged as a shortfall a second time.

### 2.5 Scalable implementation (never scan all 5M rows)
Use a min-heap of events keyed by `(ts_min, tx_id)` and a `seen_tx` set.
On activating account `y` at position `p`: query `out_edges` and `in_edges` where `acct = y` and position `> p` and `ts_min ≤ end` (they are sorted and indexed by acct). Push each unseen tx into the heap. Pop events in order and apply 2.4.
This is equivalent to the full scan: the only events that matter touch an active account at their time, and each account's events from its activation onward are loaded when it activates. Build a NetworkX `MultiDiGraph` (one edge per transaction, key = `tx_id`, so two transfers between the same two accounts keep their own IDs; D29) from the trace edges **only** for pattern detection.
**Equivalence test:** for the benchmark cases, and for 20 random IBM sources with a small window, the heap version must equal a brute-force scan version (kept in `tests/` as an oracle).

### 2.6 Outputs and checks
- `held_attributed(acct)` = suspected lots remaining at the window end.
- **Conservation** (must PASS on every trace): `a0 = Σ held_attributed + returned_to_victim + exited_hop_limit + exited_below_threshold + exited_size_cap`. Tolerance: relative `1e-6 × a0` on real data; the benchmark tests use an absolute `1e-6`, as the reference tracer does (D27).
- **Per-account check** (Stage I §9.5.2; D32): for every account, attributed sent ≤ attributed received (for `v0`, received includes `a0`).
- Per account: received/sent/held attributed, opening balance, hop, flags.
- Flags: `OPENING_BALANCE_ESTIMATED`, `UNEXPLAINED_SHORTFALL` (message: the account's balance before 1 Sep 2022 is not in the dataset, so money it held earlier cannot be seen; D39), `HOP_LIMIT_REACHED`, `SIZE_CAP_REACHED`, `HIGH_ACTIVITY_ACCOUNT` (account with > 200 transactions in the window: likely a business/hub, so interpret allocation with care).
- Evidence-completeness checklist (see 02_ARCHITECTURE §6).

### 2.7 Sensitivity
Run all 3 methods with identical parameters. For each account, and for the total held in traced accounts, show `min–max` across methods and which method gives which value. Implemented in `tracing/sensitivity.py` (D40): `{proportional, fifo, suspected_first, ranges}`, where `ranges.total_held` and each `ranges.accounts[i].held` give `values` per method, `min`, `max`, and `min_methods` / `max_methods` (ties within `1e-6 × a0` list every method). An account a method does not reach holds 0 under that method (`traced_by` lists the methods that reached it). Accounts are sorted by their largest possible held amount.

## 3. Pattern detection (`patterns/detect.py`) — on the SOURCE and TRACED edges only
Exit edges are excluded (D24). The benchmark requires this: in B13, A pays 3 accounts within 24 h but only 2 are traced, and no FAN_OUT is expected.
**Time order** in patterns is the tracing order `(ts_min, tx_id)`: *time-respecting* means each next edge has a larger position (D25).

| Pattern | Definition (defaults) |
|---|---|
| FAN_OUT | account sends to ≥ `k_out = 3` distinct receivers within any 24 h window |
| FAN_IN | account receives from ≥ `k_in = 3` distinct senders within any 24 h window |
| CYCLE | time-respecting closed path (each next edge later in `(ts_min, tx_id)` order) of length ≤ 6 that returns to its start; report each cycle once (canonical rotation: start at the sender of the cycle's earliest edge) |
| SPLIT_MERGE | Stage I report Algorithm 9.2: from each account `s` with ≥ 2 distinct receivers, enumerate time-respecting simple paths of length 2..H; group by end account `m`; greedily choose internally node-disjoint paths (earliest first = ordered by the position of their first edge, then of their next edges; D25); report if ≥ `b = 2` paths. Cap at 10,000 paths per source (if hit: flag `PATTERN_SEARCH_TRUNCATED`) |
| RAPID_PASS_THROUGH | let `t1` = the account's first attributed receipt; flag it if the attributed amount it sends in `[t1, t1 + 24 h]` (inclusive) is ≥ 80% of the attributed amount it receives in the same interval (D26) |
Implementation details (D40): patterns are computed from the trace edges inside the engine, after tracing, and never change any amount. FAN_OUT/FAN_IN are reported once per account, with every transfer that lies in some qualifying 24 h window (`details.max_distinct_in_24h`). A CYCLE ring of accounts found again later is reported once with `details.occurrences`. SPLIT_MERGE routes are 2..`hop_limit` transfers long and must start at different times, as must CYCLE paths. The 10,000-path cap applies to each start of a CYCLE or SPLIT_MERGE search. RAPID_PASS_THROUGH counts only SOURCE/TRACED edges (D24), so money that leaves through an exit edge is not counted as passed on. Patterns are listed in the order FAN_OUT, FAN_IN, CYCLE, SPLIT_MERGE, RAPID_PASS_THROUGH, then by their first transfer.
Each pattern has: type, accounts, tx_ids, details, and a one-sentence explanation with numbers (e.g. "Funds split from A into 3 routes that re-joined at D within 6 h"). Patterns are **leads**: the UI and report say so.
IBM typology → expected FraudTrace pattern (for evaluation): FAN-OUT→FAN_OUT; FAN-IN→FAN_IN; CYCLE→CYCLE; SCATTER-GATHER→SPLIT_MERGE; GATHER-SCATTER→FAN_IN and FAN_OUT at the same account; STACK→SPLIT_MERGE; BIPARTITE, RANDOM→no single expected pattern (reported descriptively).

## 4. Transaction risk score (`risk/`) — MVP, secondary
**Goal:** give each transaction a risk score and plain-language reasons, shown beside traced edges. It **never** changes tracing.
**Data:** 1–10 Sep only (R5). Time split: train 1–6 Sep, validation 7–8 Sep, test 9–10 Sep. Label = `is_laundering`. Only **non-self** transactions are trained on and scored, and features use only non-self history; a self-transfer has no score ("not scored: self-transfer"; D42).
**Features** (sender = from account, receiver = to account; computed in DuckDB with window functions using **strictly earlier transactions only**: transactions in an earlier minute, `ts_min < t`. Same-minute transactions are excluded because their order within a minute is unknown. Stage I §9.3 allowed `≤ t`; D30):
| Feature | Meaning |
|---|---|
| `log_amount_usd` | log(1 + amount) |
| `amount_vs_sender_mean` | amount ÷ mean of the sender's earlier outgoing amounts (null if < 3 earlier) |
| `is_new_payee` | 1 if the sender never paid this receiver before |
| `sender_out_count_24h`, `sender_in_count_24h` | sender activity in the previous 24 h |
| `sender_distinct_receivers_24h`, `receiver_distinct_senders_24h` | fan-out / fan-in signals |
| `sender_passthrough_ratio_24h` | sender's outgoing USD ÷ incoming USD over the previous 24 h |
| `minutes_since_sender_last_inflow` | how fast money leaves after arriving |
| `sender_account_age_min` | minutes since the sender was first seen |
| `hour_of_day` | minute-level timestamps make this possible |
| `cross_bank`, `cross_currency` | 0/1 |
| `payment_format` (one-hot) | **only in variant A** |
**Models:** XGBoost (`tree_method=hist`, `scale_pos_weight` = neg/pos, early stopping on validation PR-AUC, small grid search). Two variants: **A with payment_format, B without**. ACH carries ~87% of laundering, which is a simulator artefact, so **B is the deployed model** and A is reported for comparison. Baselines: (1) a rule (new payee AND amount_vs_sender_mean > 3) and (2) logistic regression on the same features.
**Scoring:** after training, score all transactions and store them in `tx_scores` with `model_version`. Transactions from 1–6 Sep were seen in training (the UI tooltip says so); 11–18 Sep is outside the model's validated period (flag it).
**SHAP** (`risk/explain.py`): `shap.TreeExplainer` on demand for the requested tx_ids (≤ 500). Check additivity: Σ shap + base_value = model margin (TC14).
**Reasons** (`risk/reasons.py`): the top 3 positive contributions, mapped through templates with real values, e.g.
- `is_new_payee=1` → "First ever payment from this account to this payee."
- `amount_vs_sender_mean=7.2` → "Amount is 7.2× this account's average outgoing payment."
- `minutes_since_sender_last_inflow=14` → "Sent 14 minutes after the account received funds."
- `receiver_distinct_senders_24h=9` → "Receiver got money from 9 different accounts in the last 24 h."
Label in the UI: "Risk score 0.87 — model trained on synthetic data; supporting evidence only."
Implementation (D42): `risk/features.py` (one SQL query, also run by the TC5 test on truncated copies), `risk/train.py` (`make train`), `risk/explain.py`, `risk/reasons.py`. The model file keeps only the trees up to the best early-stopping iteration, so score, margin and SHAP use the same trees. A trace's evidence checklist reports whether every traced transaction has a score; the score never changes tracing.

## 5. Scam-message checker (`message/checker.py`) — OPTIONAL O1
- **Data:** UCI SMS Spam Collection (free, ~5.5k English SMS, spam/ham). It is spam, not scam-specific: stated as a limitation.
- **Model:** TF-IDF (word 1–2 grams) + Logistic Regression, stratified 80/20 split. Report precision, recall, F1, PR-AUC.
- **Cues** (regex, shown separately from the score): link/short URL; urgency ("immediately", "within 24 hours"); account blocked / KYC update; OTP/PIN/password request; prize/lottery/refund; payment request (UPI/transfer).
- **Explanation:** the top 5 contributing words (coefficient × tf-idf).
- **Identifiers** (D52): every URL, phone number, UPI ID (`name@handle`) and account-number-like string in the message, listed as "Identifiers mentioned in the message". Never matched against traces automatically: that is a human step (TC15).
- **Output** (D52; in display order): `{cues[{code, description, evidence}], identifiers[{type, value}], score, score_title, score_band: "LIKELY_SCAM"(≥0.7)|"UNCLEAR"|"LIKELY_GENUINE"(≤0.3), top_terms[{term, weight}], checker_version, note}`. The band is called `score_band`, not `label`, because "label" means ground truth in this project and the leak tests forbid it. `score_title` = "Spam-likelihood (model trained on UCI SMS spam data; not calibrated for Indian bank messages)". The UI and report show cues first, identifiers second and the score last.
- Stored only as **victim-supplied evidence** on a case. Never linked to transactions by the system.
- O2 (stretch): fine-tune DistilBERT on free Colab, export, and compare with the baseline.
