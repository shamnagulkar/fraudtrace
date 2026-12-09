**E2 chain recovery by victim-payment rule (Proportional, default parameters)**

- 370 attempts; defaults: window 120 h, hop limit 6, follow threshold max(1 USD, 0.1% of the source), max 300 accounts, opening balance ESTIMATED; method Proportional
- fallback_start: no ordinary inflow was found, so the entry account plays the victim and only the start transaction's branch can be followed
- Ground truth: attempt transactions reachable from the entry account at the source time by time-respecting paths over the attempt's own non-self transactions (no window or hop limit). Means are per-attempt averages.
- Synthetic data (IBM AML HI-Small, AMLworld); results do not transfer directly to real bank data.
- Source = the SIMULATED victim payment of each attempt (03 §7, D38 + D46): a simulation assumption, because the dataset has no victims.
- Data version fa774011aab4…; engine 1.0.0

| rule | attempts | edge_recall | account_recall | share with edge recall 1 | median_accounts | p90_accounts | max_accounts | median_edges | p90_edges | max_edges | laundering_share | n (laund.) | attributed_share | n (attr.) | share truncated |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| fallback_start | 106 | 0.600 | 0.694 | 0.358 | 2.5 | 7 | 14 | 4 | 18 | 56 | 0.398 | 77 | 0.552 | 77 | 0.000 |
| inflow_ge_first | 113 | 0.612 | 0.764 | 0.487 | 3 | 8.8 | 41 | 15 | 27.8 | 130 | 0.477 | 109 | 0.361 | 109 | 0.000 |
| inflow_largest | 151 | 0.471 | 0.633 | 0.331 | 3 | 8 | 12 | 6 | 19 | 44 | 0.576 | 142 | 0.553 | 142 | 0.000 |
| All | 370 | 0.551 | 0.690 | 0.386 | 3 | 8 | 41 | 6.5 | 24 | 130 | 0.501 | 328 | 0.489 | 328 | 0.000 |
