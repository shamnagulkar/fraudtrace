**E2 chain recovery by typology (Proportional, default parameters)**

- 370 attempts; defaults: window 120 h, hop limit 6, follow threshold max(1 USD, 0.1% of the source), max 300 accounts, opening balance ESTIMATED; method Proportional
- Ground truth: attempt transactions reachable from the entry account at the source time by time-respecting paths over the attempt's own non-self transactions (no window or hop limit). Means are per-attempt averages.
- Synthetic data (IBM AML HI-Small, AMLworld); results do not transfer directly to real bank data.
- Source = the SIMULATED victim payment of each attempt (03 §7, D38 + D46): a simulation assumption, because the dataset has no victims.
- Data version fa774011aab4…; engine 1.0.0

| typology | attempts | edge_recall | account_recall | share with edge recall 1 | median_accounts | p90_accounts | max_accounts | median_edges | p90_edges | max_edges | laundering_share | n (laund.) | attributed_share | n (attr.) | share truncated |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BIPARTITE | 49 | 0.918 | 0.959 | 0.918 | 3 | 6 | 8 | 7 | 20.2 | 34 | 0.490 | 41 | 0.346 | 41 | 0.000 |
| CYCLE | 54 | 0.523 | 0.731 | 0.185 | 3 | 7.7 | 15 | 7 | 19.4 | 43 | 0.443 | 46 | 0.599 | 46 | 0.000 |
| FAN-IN | 40 | 0.700 | 0.875 | 0.700 | 3 | 6.1 | 11 | 4 | 18.2 | 33 | 0.385 | 33 | 0.382 | 33 | 0.000 |
| FAN-OUT | 48 | 0.340 | 0.451 | 0.188 | 3 | 10.3 | 41 | 5.5 | 29.6 | 84 | 0.462 | 39 | 0.464 | 39 | 0.000 |
| GATHER-SCATTER | 51 | 0.337 | 0.515 | 0.059 | 4 | 10 | 12 | 5 | 24 | 38 | 0.580 | 46 | 0.473 | 46 | 0.000 |
| RANDOM | 41 | 0.558 | 0.671 | 0.390 | 3 | 7 | 13 | 7 | 27 | 28 | 0.511 | 39 | 0.485 | 39 | 0.000 |
| SCATTER-GATHER | 44 | 0.337 | 0.506 | 0.136 | 3.5 | 10.7 | 38 | 10 | 29.8 | 130 | 0.559 | 42 | 0.637 | 42 | 0.000 |
| STACK | 43 | 0.721 | 0.843 | 0.605 | 3 | 5 | 10 | 5 | 20 | 34 | 0.552 | 42 | 0.489 | 42 | 0.000 |
| All | 370 | 0.551 | 0.690 | 0.386 | 3 | 8 | 41 | 6.5 | 24 | 130 | 0.501 | 328 | 0.489 | 328 | 0.000 |
