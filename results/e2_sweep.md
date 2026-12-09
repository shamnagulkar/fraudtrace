**E2 parameter sweep: window × hop limit (Proportional; other parameters at their defaults)**

- 370 attempts per setting, 12 settings; follow threshold and size cap at defaults
- Evaluation only: the defaults are not tuned on these attempts
- Ground truth: attempt transactions reachable from the entry account at the source time by time-respecting paths over the attempt's own non-self transactions (no window or hop limit). Means are per-attempt averages.
- Synthetic data (IBM AML HI-Small, AMLworld); results do not transfer directly to real bank data.
- Source = the SIMULATED victim payment of each attempt (03 §7, D38 + D46): a simulation assumption, because the dataset has no victims.
- Data version fa774011aab4…; engine 1.0.0

| window_h | hop_limit | default | attempts | edge_recall | account_recall | median_accounts | p90_accounts | median_edges | laundering_share | attributed_share | truncated_share |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 24 | 3 | no | 370 | 0.290 | 0.542 | 2 | 4 | 2 | 0.532 | 0.418 | 0.000 |
| 24 | 6 | no | 370 | 0.292 | 0.544 | 2 | 4 | 2 | 0.525 | 0.415 | 0.000 |
| 24 | 10 | no | 370 | 0.292 | 0.544 | 2 | 4 | 2 | 0.525 | 0.415 | 0.000 |
| 72 | 3 | no | 370 | 0.443 | 0.622 | 3 | 5 | 4 | 0.512 | 0.474 | 0.000 |
| 72 | 6 | no | 370 | 0.459 | 0.641 | 3 | 7 | 4 | 0.497 | 0.469 | 0.000 |
| 72 | 10 | no | 370 | 0.462 | 0.643 | 3 | 7 | 4 | 0.497 | 0.469 | 0.000 |
| 120 | 3 | no | 370 | 0.529 | 0.667 | 3 | 6 | 5 | 0.521 | 0.496 | 0.000 |
| 120 | 6 | yes | 370 | 0.551 | 0.690 | 3 | 8 | 6.5 | 0.501 | 0.489 | 0.000 |
| 120 | 10 | no | 370 | 0.560 | 0.698 | 3 | 8 | 6.5 | 0.503 | 0.489 | 0.000 |
| 168 | 3 | no | 370 | 0.551 | 0.689 | 3 | 7 | 6 | 0.505 | 0.481 | 0.000 |
| 168 | 6 | no | 370 | 0.575 | 0.712 | 3 | 9 | 7 | 0.480 | 0.471 | 0.000 |
| 168 | 10 | no | 370 | 0.584 | 0.720 | 3 | 10 | 8 | 0.481 | 0.471 | 0.000 |
