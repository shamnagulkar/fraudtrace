**E2 why reachable attempt transactions were not traced (counts of transactions, all 370 attempts)**

- defaults: window 120 h, hop limit 6, follow threshold max(1 USD, 0.1% of the source), max 300 accounts, opening balance ESTIMATED; first matching reason, in the column order
- 'no victim money left': the sender was traced, but under this allocation method the transfer carried no attributed victim money (the account had already passed it on, or for FIFO older money left first)
- Ground truth: attempt transactions reachable from the entry account at the source time by time-respecting paths over the attempt's own non-self transactions (no window or hop limit). Means are per-attempt averages.
- Synthetic data (IBM AML HI-Small, AMLworld); results do not transfer directly to real bank data.
- Source = the SIMULATED victim payment of each attempt (03 §7, D38 + D46): a simulation assumption, because the dataset has no victims.
- Data version fa774011aab4…; engine 1.0.0

| method | reachable_edges | traced | after the trace window | hop limit reached | below the follow threshold | money went back to the victim | size cap reached | sender not reached by the trace | sent before victim money reached the sender | no victim money left in the sender |
|---|---|---|---|---|---|---|---|---|---|---|
| Proportional | 1,958 | 648 | 334 | 11 | 39 | 15 | 0 | 546 | 1 | 364 |
| FIFO | 1,958 | 342 | 334 | 1 | 2 | 9 | 0 | 667 | 0 | 603 |
| Suspected-first | 1,958 | 528 | 334 | 12 | 3 | 11 | 0 | 535 | 0 | 535 |
