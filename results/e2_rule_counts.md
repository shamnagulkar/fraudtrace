**E2 number of attempts per typology and victim-payment rule**

- 370 named attempts
- Synthetic data (IBM AML HI-Small, AMLworld); results do not transfer directly to real bank data.
- Source = the SIMULATED victim payment of each attempt (03 §7, D38 + D46): a simulation assumption, because the dataset has no victims.
- Data version fa774011aab4…; engine 1.0.0

| typology | inflow_ge_first | inflow_largest | fallback_start | total |
|---|---|---|---|---|
| BIPARTITE | 22 | 13 | 14 | 49 |
| CYCLE | 19 | 12 | 23 | 54 |
| FAN-IN | 11 | 19 | 10 | 40 |
| FAN-OUT | 12 | 25 | 11 | 48 |
| GATHER-SCATTER | 7 | 29 | 15 | 51 |
| RANDOM | 14 | 19 | 8 | 41 |
| SCATTER-GATHER | 12 | 17 | 15 | 44 |
| STACK | 16 | 17 | 10 | 43 |
| All | 113 | 151 | 106 | 370 |
