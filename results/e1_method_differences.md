**E1 How the allocation methods differ on three benchmark cases (USD)**

- B02 mixed balance: A already held 10,000 of its own money, received 20,000 from the victim V, sent 15,000 to B
- B10 downstream mixing: B received 1,000 victim money and 3,000 unrelated money, then sent 2,000 to C
- B11 below threshold: B held 99,000 of its own, received 1,000 from V, sent 50 to C (follow threshold 1 USD)
- Same transactions, same parameters; only the allocation assumption changes

| case | name | method | victim_amount | held_per_account | accounts_reached | below_threshold_exit |
|---|---|---|---|---|---|---|
| B02 | Mixed balance (report TC11) | Proportional | 20,000.0 | A 10,000.0, B 10,000.0 | 2 | 0.0 |
| B02 | Mixed balance (report TC11) | FIFO | 20,000.0 | A 15,000.0, B 5,000.0 | 2 | 0.0 |
| B02 | Mixed balance (report TC11) | Suspected-first | 20,000.0 | A 5,000.0, B 15,000.0 | 2 | 0.0 |
| B10 | Downstream mixing | Proportional | 1,000.0 | B 500.0, C 500.0 | 3 | 0.0 |
| B10 | Downstream mixing | FIFO | 1,000.0 | C 1,000.0 | 3 | 0.0 |
| B10 | Downstream mixing | Suspected-first | 1,000.0 | C 1,000.0 | 3 | 0.0 |
| B11 | Below follow-threshold | Proportional | 1,000.0 | B 999.5 | 1 | 0.5 |
| B11 | Below follow-threshold | FIFO | 1,000.0 | B 1,000.0 | 1 | 0.0 |
| B11 | Below follow-threshold | Suspected-first | 1,000.0 | B 950.0, C 50.0 | 2 | 0.0 |
