**E6 Message checker on the UCI test split (spam = positive)**

- UCI SMS Spam Collection (Almeida & Gómez Hidalgo 2011): SPAM vs HAM, mostly UK marketing and premium-rate texts vs personal chat. NOT scam-specific and NOT Indian bank messages.
- 1,035 test messages (131 spam, 904 ham) from 5,574 rows after removing 403 exact duplicates; stratified 80/20 split, seed 2026; training 4,136 messages
- Checker msg-4697d30d3888: TF-IDF word 1–2 grams (min_df 2) + logistic regression (balanced class weights); settings fixed before evaluation, no tuning
- 67 test messages (6.5%) fall in the UNCLEAR band (0.3–0.7)
- Reproduces `make train-message`: True

| Threshold | Precision | Recall | F1 | PR-AUC | ROC-AUC | TP | FP | FN | TN |
|---|---|---|---|---|---|---|---|---|---|
| 0.5 (model decision) | 0.932 | 0.939 | 0.935 | 0.973 | 0.990 | 123 | 9 | 8 | 895 |
| 0.7 (LIKELY_SCAM band) | 0.991 | 0.863 | 0.922 | 0.973 | 0.990 | 113 | 1 | 18 | 903 |
