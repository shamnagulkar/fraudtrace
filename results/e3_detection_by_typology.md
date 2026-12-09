**E3 Pattern detection rate per typology (Proportional, default parameters)**

- 370 attempts; defaults: window 120 h, hop limit 6, follow threshold max(1 USD, 0.1% of the source), max 300 accounts, opening balance ESTIMATED; mapping from 04 §3
- detection_rate: the expected pattern is found in the trace and involves ≥ 1 attempt account
- pattern_in_reachable_attempt: the same detector finds it on the attempt's own reachable transactions (a ceiling for any tracer starting at this source); detection_when_present = detected ÷ present
- share_with_X: share of traces with ≥ 1 pattern of type X involving an attempt account
- Synthetic data (IBM AML HI-Small, AMLworld); results do not transfer directly to real bank data.
- Source = the SIMULATED victim payment of each attempt (03 §7, D38 + D46): a simulation assumption, because the dataset has no victims.
- Data version fa774011aab4…; engine 1.0.0

| typology | expected_pattern | attempts | detection_rate | present in reachable attempt | detection_when_present | any pattern on attempt accounts | share_with_FAN_OUT | share_with_FAN_IN | share_with_CYCLE | share_with_SPLIT_MERGE | share_with_RAPID_PASS_THROUGH |
|---|---|---|---|---|---|---|---|---|---|---|---|
| FAN-OUT | FAN_OUT | 48 | 0.167 | 0.562 | 0.296 | 0.646 | 0.167 | 0.000 | 0.188 | 0.021 | 0.417 |
| FAN-IN | FAN_IN | 40 | 0.000 | 0.000 | – | 0.450 | 0.100 | 0.000 | 0.175 | 0.025 | 0.300 |
| CYCLE | CYCLE | 54 | 0.185 | 0.370 | 0.400 | 0.667 | 0.148 | 0.000 | 0.185 | 0.000 | 0.519 |
| SCATTER-GATHER | SPLIT_MERGE | 44 | 0.159 | 0.705 | 0.226 | 0.682 | 0.318 | 0.159 | 0.227 | 0.159 | 0.341 |
| STACK | SPLIT_MERGE | 43 | 0.000 | 0.000 | – | 0.744 | 0.023 | 0.000 | 0.233 | 0.000 | 0.605 |
| GATHER-SCATTER | FAN_IN+FAN_OUT same account | 51 | 0.000 | 0.000 | – | 0.745 | 0.314 | 0.000 | 0.196 | 0.000 | 0.431 |
| BIPARTITE | none (descriptive) | 49 | – | – | – | 0.551 | 0.061 | 0.000 | 0.245 | 0.000 | 0.347 |
| RANDOM | none (descriptive) | 41 | – | – | – | 0.805 | 0.049 | 0.000 | 0.268 | 0.000 | 0.634 |
| All with an expected pattern |  | 280 | 0.089 | 0.279 | 0.295 | 0.661 | – | – | – | – | – |
