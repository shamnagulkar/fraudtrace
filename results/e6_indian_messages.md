**E6 Ten hand-written Indian-context messages: QUALITATIVE check only, not counted in any metric**

- Written by the team before E6 was run; nothing was tuned on them. 'Written as' is the author's intent, not data
- Checker msg-4697d30d3888: TF-IDF word 1–2 grams (min_df 2) + logistic regression (balanced class weights); settings fixed before evaluation, no tuning. Score = spam-likelihood, not calibrated for Indian bank messages

| ID | Kind | Written as | Cues (1) | Identifiers (2) | Score (3) | Band | Message |
|---|---|---|---|---|---|---|---|
| H1 | KYC | scam | LINK, URGENCY, ACCOUNT_THREAT | URL http://sbi-kyc-update.in/verify | 0.627 | UNCLEAR | Dear Customer, your SBI account will be blocked today due to pending KYC. Update your PAN immediately at http://sbi-kyc-update.in/verify to avoid suspension. |
| H2 | UPI collect | scam | CREDENTIAL_REQUEST, PRIZE_OR_REFUND, PAYMENT_REQUEST | none | 0.787 | LIKELY_SCAM | Congratulations! You have received a cashback of Rs 2,000 from PhonePe. Approve the collect request on your UPI app and enter your UPI PIN to receive it in your account. |
| H3 | OTP | scam | CREDENTIAL_REQUEST | PHONE 9123456789 | 0.611 | UNCLEAR | This is HDFC Bank customer care. A suspicious transaction was found on your card. Please share the OTP you just received to cancel it, otherwise Rs 49,999 will be debited. Call 9123456789. |
| H4 | Courier | scam | LINK, URGENCY, PAYMENT_REQUEST | URL https://indiapost-redeliver.top/pay | 0.422 | UNCLEAR | India Post: your parcel is held at our warehouse due to an incomplete address. Pay Rs 25 redelivery fee within 24 hours at https://indiapost-redeliver.top/pay or it will be returned. |
| H5 | Lottery | scam | PRIZE_OR_REFUND, PAYMENT_REQUEST | UPI_ID kbc.prize2026@ybl, PHONE +91 98765 43210 | 0.962 | LIKELY_SCAM | KBC Lucky Draw: your mobile number has won Rs 25,00,000! To claim your prize send Rs 8,500 processing fee to kbc.prize2026@ybl and WhatsApp +91 98765 43210. |
| G1 | OTP alert | genuine | none | ACCOUNT_NUMBER XX1234 | 0.664 | UNCLEAR | 123456 is your OTP for a transaction of Rs 2,500.00 at AMAZON on HDFC Bank card XX1234. Valid for 10 mins. Do not share this OTP with anyone. -HDFC Bank |
| G2 | Credit alert | genuine | none | ACCOUNT_NUMBER a/c XX4321, ACCOUNT_NUMBER 634512345678 | 0.682 | UNCLEAR | Rs 5,000.00 credited to your a/c XX4321 on 08-12-26 by UPI ref 634512345678. Avl bal Rs 12,340.50. -SBI |
| G3 | Debit alert | genuine | none | ACCOUNT_NUMBER A/c XX7788 | 0.754 | LIKELY_SCAM | Your A/c XX7788 is debited for Rs 1,250.00 on 07-12-26 towards NEFT to RAMESH K. If not done by you, call 1800 1234 (toll free). -ICICI Bank |
| G4 | Bill reminder | genuine | none | none | 0.494 | UNCLEAR | Dear Customer, your credit card statement for Nov is generated. Total due Rs 8,420.00, minimum due Rs 421.00, due date 22-12-26. Ignore if already paid. -Axis Bank |
| G5 | Fraud warning | genuine | none | none | 0.528 | UNCLEAR | Bank never asks for your PIN, OTP or password. Never share them with anyone, even if the caller says they are from the bank. -SBI |
