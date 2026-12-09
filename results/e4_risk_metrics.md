**E4 Transaction risk models on the test days 9–10 Sep**

- 845,157 non-self test transactions, 954 labelled laundering (0.113%); train 1–6 Sep, validation 7–8 Sep (early stopping and grid choice), test used once
- XGBoost: tree_method hist, scale_pos_weight = negatives/positives, early stopping 50 on validation PR-AUC; chosen parameters A {'max_depth': 8, 'learning_rate': 0.05, 'min_child_weight': 10}, B risk-B-11c2b2d73046, B2 {'max_depth': 6, 'learning_rate': 0.05, 'min_child_weight': 1}
- precision_at_100: precision among the 100 highest scores of each test day (an investigator's daily queue)
- Synthetic data (IBM AML HI-Small, AMLworld); results do not transfer directly to real bank data.
- Data version fa774011aab4…

| model | pr_auc | roc_auc | precision_top_0.5% | recall_top_0.5% | precision_top_1.0% | recall_top_1.0% | precision_at_100_day_9 | precision_at_100_day_10 |
|---|---|---|---|---|---|---|---|---|
| Rule baseline (new payee AND amount > 3x mean) | 0.0082 | 0.5552 | 0.0996 | 0.4413 | 0.0498 | 0.4413 | 0.3500 | 0.3500 |
| Logistic regression (B features) | 0.0182 | 0.9369 | 0.0080 | 0.0356 | 0.0192 | 0.1698 | 0.0400 | 0.0100 |
| XGBoost A (with payment format) | 0.3661 | 0.9750 | 0.1361 | 0.6027 | 0.0763 | 0.6761 | 0.8700 | 0.8100 |
| XGBoost B (no payment format, DEPLOYED) | 0.3464 | 0.9565 | 0.1292 | 0.5723 | 0.0737 | 0.6530 | 0.8600 | 0.7700 |
| XGBoost B2 (B without sender_account_age_min) | 0.1333 | 0.9642 | 0.0731 | 0.3239 | 0.0594 | 0.5262 | 0.4200 | 0.5100 |
