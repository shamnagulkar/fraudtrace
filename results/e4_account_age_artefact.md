**E4 Time since the sender first appears in the data (test days): the B vs B2 artefact (D43)**

- 845,157 test transactions
- sender_account_age_min counts from the sender's first transaction IN THIS DATASET (which starts 1 Sep 2022), not the account's real age
- Synthetic data (IBM AML HI-Small, AMLworld); results do not transfer directly to real bank data.
- Data version fa774011aab4…

| group | transactions | median_days_since_first_seen | share_first_seen_within_1_day | share_first_transaction |
|---|---|---|---|---|
| laundering | 954 | 8.373 | 0.088 | 0.067 |
| not laundering | 844,203 | 8.439 | 0.007 | 0.006 |
