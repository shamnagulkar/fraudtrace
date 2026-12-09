# FraudTrace: 10-minute demo script

Three seeded cases, chosen because each one shows something different:

| Case | Reported payment | What it shows | Time |
|---|---|---|---|
| **FT-2026-0037** (main) | tx 1470332 · 5,711.28 USD | **Fan-out** and **rapid pass-through** across 11 accounts and 4 hops; a small amount below the follow threshold; the full workflow up to the report | ~6 min |
| **FT-2026-0015** | tx 1226798 · 686,553.32 USD | **Split-merge**: the money splits into three routes that re-join in one account; method sensitivity | ~2 min |
| **FT-2026-0007** | tx 3910516 · 46,062.74 AUD (≈ 32,603.86 USD) | **Negative control**: 2 accounts, no patterns, low risk. The tool does not invent a story | ~1 min |

All numbers below are for the default parameters (Proportional, 120 h window, hop limit 6, automatic follow threshold, 300 accounts, estimated opening balance). The seed is deterministic, so after `make demo-reset` the same case numbers come back.

## Before the demo (2 minutes, not part of the 10)

1. `make start`. It prints the URL (http://localhost:5173) and says where the passwords are (`SEED_INV1_PASSWORD`, `SEED_ADMIN_PASSWORD` in `.env`).
2. `make demo-reset` and type `RESET`. This gives a clean queue: no old traces, notes, decisions or reports. Users are kept.
3. Browser at 100% zoom, window at least 1366 px wide. Open one tab and sign out.

---

## 0:00 · Login and the case queue (1 min)

**Click:** sign in as `inv1`.

**Say:** "FraudTrace is a bank-side investigation workspace. A customer reports that they were tricked into a payment (authorised push-payment fraud). The investigator wants to know where the money went. The data is IBM's synthetic AML dataset: 5 million transactions in September 2022. Nothing here is real customer data."

**Point at:** the queue sorted by *source risk score*, which is the model's score for the reported payment itself. The filters cover status, origin and the date a case was opened.

**Say:** "The risk score only orders the queue. It never changes the tracing or any amount. A person makes every decision, and every action I take is written to an audit log."

## 1:00 · Main case FT-2026-0037: run the trace (2 min)

**Click:** open **FT-2026-0037**. It is low in the risk order (page 2), so the quickest way is http://localhost:5173/cases/37. Point at the header: reported payment tx 1470332, 5,711.28 USD, and the risk badge.

**Click:** **Run trace** with the defaults.

**Say:** "The tracer starts at the reported payment and follows the money forward in time only. It works hop by hop, inside a 120-hour window, and touches only the accounts it reaches. That is why it takes under 100 ms on 5 million rows."

**Point at, in this order:**
1. **Where the money is now**: 99.7 % (5,694.40 USD) is held in 10 traced accounts. 16.88 USD (0.3 %) went below the follow threshold and was not followed. Click the top account (01674-800906D70, 3,747.87): it is selected in the graph.
2. **Fund flow graph**: victim on the left, then one column per hop. Node size is the amount still held. Edge width is the attributed amount and edge colour is the risk band. "6 transfers · 287" means six real transfers between the same two accounts, merged into one edge.
3. **Summary tab**: **Conservation check PASS**. Held + returned + every exit add up to the reported amount, on every trace. **Evidence completeness 2/5**: opening balances are *not* known, because the data starts on 1 Sep. **Victim-supplied message: NOT AVAILABLE**, because none was attached, and we never show that as "safe".

**Say:** "Amounts are *attributed* amounts under a stated assumption. Proportional means money leaves an account in the same mix as its balance. The Assumptions tab lists every assumption in plain words."

## 3:00 · Patterns and evidence (1.5 min)

**Click:** **Patterns (4)** tab, then the first **Fan out** card.

**Say (it reads the card):** "01674-800906D70 sent suspected funds to 3 different accounts within 24 hours. The graph dims everything except that pattern."

**Click:** the **Rapid pass-through** card for 011904-800CBB1A0: "it passed on 100 % of the 218.21 USD it received within 23.3 h."

**Say:** "Patterns are leads, not proof. That is written on the screen too. The thresholds are in one config file, and the detection is rule-based, so each one can be explained."

**Click:** an edge in the graph, then the **Selected item** tab. It lists every transfer behind the edge with its time, amount and risk score. **Risk** tab: transfers sorted by risk with the top reasons, such as "First ever payment from this account to this payee". "Supporting evidence only."

**Point at:** **Flags · 2**: *unexplained shortfall*. "An account sent more than we can see it holding, because its balance before 1 Sep is not in the data. We flag that instead of hiding it."

## 4:30 · Sensitivity (1 min)

**Click:** **Sensitivity**.

**Say:** "Allocation is an assumption, so we run all three methods: Proportional, FIFO and Suspected-first. Each account's held amount is shown as a min–max range. If an amount changes a lot between methods, the investigator should not rely on one number." The three runs are saved in **Trace runs** on the left.

## 5:30 · Note, decision, report (1.5 min)

**Click:** add a note: *"Fan-out from 01674-800906D70 within 24 h; ask the receiving banks to check 00410-80098DC70 and 019729-806418020."* → **Add note**. "Notes cannot be edited or deleted."

**Click:** Decision → **Escalate**, rationale *"Rapid onward movement through two hops; refer to the mule-account team"*, based on the run on screen → **Save decision**. "Neutral outcomes only: escalate, no further action, needs more info. No 'guilty'."

**Click:** **Generate report**, then **Download** in *Reports for this case*. Open the PDF.

**Say:** "The PDF has the case, parameters, assumptions, amounts with the conservation check, the diagram, patterns, notes and the decision. It is marked *Reviewed* because a decision existed when it was generated. The SHA-256 of the PDF is stored. If the file is changed on disk, the download is refused, so the report is tamper-evident."

## 7:00 · FT-2026-0015: split-merge (1.5 min)

**Click:** **FT-2026-0015** (http://localhost:5173/cases/15) → **Run trace**.

**Point at:** 6 accounts, 18 transfers, all 686,553.32 USD held, PASS. **Patterns (3)** → **Split merge**: "Funds split from 0012979-80D9A9270 into 3 routes that re-joined at 0140257-80F0169B0 within 61.1 h." This is the classic layering shape. Also point at the fan-out and fan-in cards that make it up.

**Click:** **Sensitivity**. **Say:** "Here the method matters. FIFO keeps everything in the first account (its own older money leaves first), while Proportional and Suspected-first push some down the three routes. The range column makes that uncertainty visible."

## 8:30 · FT-2026-0007: negative control (1 min)

**Click:** **FT-2026-0007** (http://localhost:5173/cases/7) → **Run trace**.

**Say:** "This one was picked as a control. The money reaches one account, a small 283 USD trickles on, there are no patterns, and the risk score is 0.01. The tool shows a short, quiet trace and no alarm. A tool that finds 'mules' everywhere would be useless."

(Note for questions: this case has a hidden answer key, which is a negative here. Answer keys are used only by the evaluation scripts, `make eval`. They never appear in the app or the API.)

## 9:30 · Admin and audit log (30 s)

**Click:** **Log out** → sign in as `admin` → **Audit log**, filter User = `inv1`.

**Point at:** CASE_VIEW, TRACE_RUN, TRACE_SENSITIVITY, NOTE_ADD, DECISION_SET and REPORT_GENERATE, each with time, entity and details (the report's SHA-256). Failed logins and refused actions are logged too. **Users** page: the admin creates and deactivates accounts. Passwords are BCrypt hashes.

**Close:** "So: trace forward in time, account for every dollar, show the assumptions and the uncertainty, flag patterns as leads, and leave the decision and the audit trail to a person."

---

## If something goes wrong

- A page shows an error about the analytics service → `make start` again (it only starts what is not running).
- The queue looks cluttered from rehearsals → `make demo-reset` (asks for `RESET`).
- To stop everything → `make stop` (MySQL is left running).
