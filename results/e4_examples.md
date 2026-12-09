**E4 Three example explanations (model B) for laundering transactions of the test days**

- Chosen by rank, not by hand: the highest-, the middle- and the lowest-scored laundering transaction
- Reasons = the top 3 positive SHAP contributions, written as sentences (04 §4)
- Synthetic data (IBM AML HI-Small, AMLworld); results do not transfer directly to real bank data.
- Data version fa774011aab4…

| which | tx_id | score | reasons |
|---|---|---|---|
| highest-scored | 1,928,517 | 0.990 | First ever payment from this account to this payee. / The sender's first transaction in this dataset was 7.5 days earlier. / Amount of 19,845.21 USD. |
| middle | 4,996,541 | 0.966 | First ever payment from this account to this payee. / The sender's first transaction in this dataset was 9.6 days earlier. / The sender has fewer than 3 earlier payments, so its usual amount is unknown. |
| lowest-scored | 4,756,603 | 0.012 | The sender's first transaction in this dataset was 8.5 days earlier. / Receiver got money from 2 different account(s) in the previous 24 h. / Sent 10.1 hours after the account received funds. |
