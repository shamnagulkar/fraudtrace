**E3 False leads: patterns found in traces that start from transactions with no laundering**

- 210 negative traces (10 seed negative controls + 200 random non-self, unlabelled transactions whose accounts are in no attempt, seed 2026); defaults: window 120 h, hop limit 6, follow threshold max(1 USD, 0.1% of the source), max 300 accounts, opening balance ESTIMATED; method Proportional
- Columns FAN_OUT…RAPID_PASS_THROUGH: share of traces with ≥ 1 pattern of that type. For the attempt row, only patterns that involve an attempt account are counted
- A pattern on normal data is a false lead only for this evaluation: it can be real, harmless structure
- Synthetic data (IBM AML HI-Small, AMLworld); results do not transfer directly to real bank data.
- Source = the SIMULATED victim payment of each attempt (03 §7, D38 + D46): a simulation assumption, because the dataset has no victims.
- Data version fa774011aab4…; engine 1.0.0

| group | traces | any_pattern | patterns_per_trace | median_accounts | FAN_OUT | FAN_IN | CYCLE | SPLIT_MERGE | RAPID_PASS_THROUGH |
|---|---|---|---|---|---|---|---|---|---|
| Seed negative controls (10) | 10 | 0.200 | 0.200 | 1 | 0.000 | 0.000 | 0.000 | 0.000 | 0.200 |
| Random normal transactions (200) | 200 | 0.220 | 0.305 | 1 | 0.020 | 0.000 | 0.005 | 0.000 | 0.215 |
| All negatives (210) | 210 | 0.219 | 0.300 | 1 | 0.019 | 0.000 | 0.005 | 0.000 | 0.214 |
| For comparison: attempt victim payments (370) | 370 | 0.681 | 1.549 | 3 | 0.151 | 0.019 | 0.214 | 0.024 | 0.449 |
