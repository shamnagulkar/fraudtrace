**E3 Detection rate by allocation method (typologies with an expected pattern)**

- 280 attempts per method; defaults: window 120 h, hop limit 6, follow threshold max(1 USD, 0.1% of the source), max 300 accounts, opening balance ESTIMATED
- Synthetic data (IBM AML HI-Small, AMLworld); results do not transfer directly to real bank data.
- Source = the SIMULATED victim payment of each attempt (03 §7, D38 + D46): a simulation assumption, because the dataset has no victims.
- Data version fa774011aab4…; engine 1.0.0

| method | attempts | detection_rate | FAN-OUT | FAN-IN | CYCLE | SCATTER-GATHER | STACK | GATHER-SCATTER |
|---|---|---|---|---|---|---|---|---|
| Proportional | 280 | 0.089 | 0.167 | 0.000 | 0.185 | 0.159 | 0.000 | 0.000 |
| FIFO | 280 | 0.018 | 0.042 | 0.000 | 0.037 | 0.023 | 0.000 | 0.000 |
| Suspected-first | 280 | 0.079 | 0.104 | 0.000 | 0.204 | 0.114 | 0.023 | 0.000 |
