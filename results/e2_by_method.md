**E2 chain recovery by method, and the naive BFS baseline (all typologies)**

- 370 attempts per row; defaults: window 120 h, hop limit 6, follow threshold max(1 USD, 0.1% of the source), max 300 accounts, opening balance ESTIMATED
- Naive BFS: follows every outgoing transaction (time-respecting, same window and hop limit), no amounts, no threshold, no size cap; it has no attributed amounts
- Ground truth: attempt transactions reachable from the entry account at the source time by time-respecting paths over the attempt's own non-self transactions (no window or hop limit). Means are per-attempt averages.
- Synthetic data (IBM AML HI-Small, AMLworld); results do not transfer directly to real bank data.
- Source = the SIMULATED victim payment of each attempt (03 §7, D38 + D46): a simulation assumption, because the dataset has no victims.
- Data version fa774011aab4…; engine 1.0.0

| method | attempts | edge_recall | account_recall | share with edge recall 1 | median_accounts | p90_accounts | max_accounts | median_edges | p90_edges | max_edges | laundering_share | n (laund.) | attributed_share | n (attr.) | share truncated |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| FIFO | 370 | 0.321 | 0.563 | 0.195 | 2 | 5 | 27 | 2 | 10 | 63 | 0.516 | 256 | 0.455 | 256 | 0.000 |
| Naive BFS | 370 | 0.825 | 0.861 | 0.692 | 6 | 28 | 687 | 20 | 124.3 | 2,939 | – | 0 | – | 0 | 0.000 |
| Proportional | 370 | 0.551 | 0.690 | 0.386 | 3 | 8 | 41 | 6.5 | 24 | 130 | 0.501 | 328 | 0.489 | 328 | 0.000 |
| Suspected-first | 370 | 0.486 | 0.689 | 0.330 | 3 | 8 | 46 | 5 | 19 | 109 | 0.474 | 333 | 0.445 | 333 | 0.000 |
