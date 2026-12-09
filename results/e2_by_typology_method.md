**E2 edge and account recall by typology and method (default parameters)**

- 370 attempts × 4 methods; defaults: window 120 h, hop limit 6, follow threshold max(1 USD, 0.1% of the source), max 300 accounts, opening balance ESTIMATED
- Ground truth: attempt transactions reachable from the entry account at the source time by time-respecting paths over the attempt's own non-self transactions (no window or hop limit). Means are per-attempt averages.
- Synthetic data (IBM AML HI-Small, AMLworld); results do not transfer directly to real bank data.
- Source = the SIMULATED victim payment of each attempt (03 §7, D38 + D46): a simulation assumption, because the dataset has no victims.
- Data version fa774011aab4…; engine 1.0.0

| typology | method | attempts | edge_recall | account_recall | median_accounts | median_edges |
|---|---|---|---|---|---|---|
| BIPARTITE | Proportional | 49 | 0.918 | 0.959 | 3 | 7 |
| BIPARTITE | FIFO | 49 | 0.612 | 0.857 | 2 | 2 |
| BIPARTITE | Suspected-first | 49 | 0.796 | 0.959 | 3 | 5 |
| BIPARTITE | Naive BFS | 49 | 1.000 | 1.000 | 4 | 15 |
| CYCLE | Proportional | 54 | 0.523 | 0.731 | 3 | 7 |
| CYCLE | FIFO | 54 | 0.303 | 0.569 | 2 | 2 |
| CYCLE | Suspected-first | 54 | 0.552 | 0.770 | 4 | 6 |
| CYCLE | Naive BFS | 54 | 0.838 | 0.887 | 7 | 19 |
| FAN-IN | Proportional | 40 | 0.700 | 0.875 | 3 | 4 |
| FAN-IN | FIFO | 40 | 0.450 | 0.750 | 2 | 2 |
| FAN-IN | Suspected-first | 40 | 0.650 | 0.875 | 3 | 4 |
| FAN-IN | Naive BFS | 40 | 1.000 | 1.000 | 4 | 21 |
| FAN-OUT | Proportional | 48 | 0.340 | 0.451 | 3 | 5.5 |
| FAN-OUT | FIFO | 48 | 0.168 | 0.355 | 2 | 2 |
| FAN-OUT | Suspected-first | 48 | 0.251 | 0.431 | 3 | 4 |
| FAN-OUT | Naive BFS | 48 | 0.782 | 0.790 | 7 | 27.5 |
| GATHER-SCATTER | Proportional | 51 | 0.337 | 0.515 | 4 | 5 |
| GATHER-SCATTER | FIFO | 51 | 0.162 | 0.408 | 3 | 3 |
| GATHER-SCATTER | Suspected-first | 51 | 0.233 | 0.481 | 3 | 4 |
| GATHER-SCATTER | Naive BFS | 51 | 0.556 | 0.652 | 8 | 20 |
| RANDOM | Proportional | 41 | 0.558 | 0.671 | 3 | 7 |
| RANDOM | FIFO | 41 | 0.271 | 0.490 | 2 | 2 |
| RANDOM | Suspected-first | 41 | 0.517 | 0.700 | 4 | 7 |
| RANDOM | Naive BFS | 41 | 0.852 | 0.868 | 6 | 22 |
| SCATTER-GATHER | Proportional | 44 | 0.337 | 0.506 | 3.5 | 10 |
| SCATTER-GATHER | FIFO | 44 | 0.153 | 0.374 | 3 | 3 |
| SCATTER-GATHER | Suspected-first | 44 | 0.250 | 0.483 | 4 | 6 |
| SCATTER-GATHER | Naive BFS | 44 | 0.642 | 0.741 | 6.5 | 23.5 |
| STACK | Proportional | 43 | 0.721 | 0.843 | 3 | 5 |
| STACK | FIFO | 43 | 0.465 | 0.729 | 2 | 3 |
| STACK | Suspected-first | 43 | 0.657 | 0.841 | 3 | 5 |
| STACK | Naive BFS | 43 | 0.965 | 0.984 | 5 | 17 |
