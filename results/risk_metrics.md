# Risk model, test days 9-10 Sep

Synthetic data (IBM AML HI-Small); supporting evidence only.

| Model | pr_auc | roc_auc | precision_top_0.5% | recall_top_0.5% | precision_top_1.0% | recall_top_1.0% | precision_at_100_day_9 | precision_at_100_day_10 |
|---|---|---|---|---|---|---|---|---|
| Rule baseline (new payee AND amount > 3x mean) | 0.0082 | 0.5552 | 0.0996 | 0.4413 | 0.0498 | 0.4413 | 0.3500 | 0.3500 |
| Logistic regression (B features) | 0.0182 | 0.9369 | 0.0080 | 0.0356 | 0.0192 | 0.1698 | 0.0400 | 0.0100 |
| XGBoost A (with payment format) | 0.3661 | 0.9750 | 0.1361 | 0.6027 | 0.0763 | 0.6761 | 0.8700 | 0.8100 |
| XGBoost B (no payment format, DEPLOYED) | 0.3464 | 0.9565 | 0.1292 | 0.5723 | 0.0737 | 0.6530 | 0.8600 | 0.7700 |
| XGBoost B2 (B without sender_account_age_min) | 0.1333 | 0.9642 | 0.0731 | 0.3239 | 0.0594 | 0.5262 | 0.4200 | 0.5100 |

## Global SHAP importance, variant B (mean |SHAP|, 20,000 test transactions)

| Rank | Feature | mean abs SHAP |
|---|---|---|
| 1 | is_new_payee | 1.9899 |
| 2 | log_amount_usd | 1.0004 |
| 3 | sender_out_count_24h | 0.3639 |
| 4 | sender_distinct_receivers_24h | 0.3276 |
| 5 | amount_vs_sender_mean | 0.3237 |
| 6 | sender_account_age_min | 0.3095 |
| 7 | sender_passthrough_ratio_24h | 0.1002 |
| 8 | minutes_since_sender_last_inflow | 0.0988 |
| 9 | receiver_distinct_senders_24h | 0.0968 |
| 10 | hour_of_day | 0.0927 |
| 11 | sender_in_count_24h | 0.0410 |
| 12 | cross_bank | 0.0187 |
| 13 | cross_currency | 0.0000 |
