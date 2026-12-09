**E4 Global SHAP importance (mean |SHAP|, log-odds), B (deployed) and A (with payment format)**

- 20,000 random test transactions (seed 2026); TreeSHAP
- Synthetic data (IBM AML HI-Small, AMLworld); results do not transfer directly to real bank data.
- Data version fa774011aab4…

| feature | mean_abs_shap_B | mean_abs_shap_A |
|---|---|---|
| is_new_payee | 1.9899 | 0.9830 |
| format_ach | – | 1.7182 |
| log_amount_usd | 1.0004 | 0.6876 |
| sender_out_count_24h | 0.3639 | 1.0703 |
| sender_distinct_receivers_24h | 0.3276 | 0.7754 |
| amount_vs_sender_mean | 0.3237 | 0.4569 |
| sender_account_age_min | 0.3095 | 0.2735 |
| sender_passthrough_ratio_24h | 0.1002 | 0.1392 |
| minutes_since_sender_last_inflow | 0.0988 | 0.1836 |
| receiver_distinct_senders_24h | 0.0968 | 0.0685 |
| hour_of_day | 0.0927 | 0.1092 |
| format_credit_card | – | 0.0741 |
| sender_in_count_24h | 0.0410 | 0.0284 |
| format_bitcoin | – | 0.0293 |
| format_wire | – | 0.0289 |
| format_cheque | – | 0.0277 |
| format_cash | – | 0.0222 |
| cross_bank | 0.0187 | 0.0016 |
| cross_currency | 0.0000 | 0.0000 |
| format_reinvestment | – | 0.0000 |
