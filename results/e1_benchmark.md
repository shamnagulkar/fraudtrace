**E1 Benchmark attribution correctness: production engine vs answer keys (tolerance 1e-6)**

- 16 hand-built cases (B01–B15, B07 has two variants) × 3 methods = 48 traces; parameters as stored in each case file (defaults otherwise)
- Answer keys from the independent reference tracer benchmark/reference/ref_tracer.py; never edited
- Exact match: 100%; conservation PASS: 100%; all invariants: 100%
- Hand-built data, not the IBM dataset (no data version applies)

| case | name | method | exact_match | amounts_match | differences | patterns_match | flags_match | conservation | invariants |
|---|---|---|---|---|---|---|---|---|---|
| B01 | Simple chain | Proportional | yes | yes | 0 | yes | yes | PASS | yes |
| B01 | Simple chain | FIFO | yes | yes | 0 | yes | yes | PASS | yes |
| B01 | Simple chain | Suspected-first | yes | yes | 0 | yes | yes | PASS | yes |
| B02 | Mixed balance (report TC11) | Proportional | yes | yes | 0 | yes | yes | PASS | yes |
| B02 | Mixed balance (report TC11) | FIFO | yes | yes | 0 | yes | yes | PASS | yes |
| B02 | Mixed balance (report TC11) | Suspected-first | yes | yes | 0 | yes | yes | PASS | yes |
| B03 | Split-and-merge (report TC8) | Proportional | yes | yes | 0 | yes | yes | PASS | yes |
| B03 | Split-and-merge (report TC8) | FIFO | yes | yes | 0 | yes | yes | PASS | yes |
| B03 | Split-and-merge (report TC8) | Suspected-first | yes | yes | 0 | yes | yes | PASS | yes |
| B04 | Fan-out 1->5 (report TC7) | Proportional | yes | yes | 0 | yes | yes | PASS | yes |
| B04 | Fan-out 1->5 (report TC7) | FIFO | yes | yes | 0 | yes | yes | PASS | yes |
| B04 | Fan-out 1->5 (report TC7) | Suspected-first | yes | yes | 0 | yes | yes | PASS | yes |
| B05 | Cycle A->B->C->A then out (report TC12) | Proportional | yes | yes | 0 | yes | yes | PASS | yes |
| B05 | Cycle A->B->C->A then out (report TC12) | FIFO | yes | yes | 0 | yes | yes | PASS | yes |
| B05 | Cycle A->B->C->A then out (report TC12) | Suspected-first | yes | yes | 0 | yes | yes | PASS | yes |
| B06 | Time order (report TC9) | Proportional | yes | yes | 0 | yes | yes | PASS | yes |
| B06 | Time order (report TC9) | FIFO | yes | yes | 0 | yes | yes | PASS | yes |
| B06 | Time order (report TC9) | Suspected-first | yes | yes | 0 | yes | yes | PASS | yes |
| B07a | Time window (report TC10) | Proportional | yes | yes | 0 | yes | yes | PASS | yes |
| B07a | Time window (report TC10) | FIFO | yes | yes | 0 | yes | yes | PASS | yes |
| B07a | Time window (report TC10) | Suspected-first | yes | yes | 0 | yes | yes | PASS | yes |
| B07b | Hop limit (report TC10) | Proportional | yes | yes | 0 | yes | yes | PASS | yes |
| B07b | Hop limit (report TC10) | FIFO | yes | yes | 0 | yes | yes | PASS | yes |
| B07b | Hop limit (report TC10) | Suspected-first | yes | yes | 0 | yes | yes | PASS | yes |
| B08 | Self-transfer | Proportional | yes | yes | 0 | yes | yes | PASS | yes |
| B08 | Self-transfer | FIFO | yes | yes | 0 | yes | yes | PASS | yes |
| B08 | Self-transfer | Suspected-first | yes | yes | 0 | yes | yes | PASS | yes |
| B09 | Unexplained shortfall (report TC13) | Proportional | yes | yes | 0 | yes | yes | PASS | yes |
| B09 | Unexplained shortfall (report TC13) | FIFO | yes | yes | 0 | yes | yes | PASS | yes |
| B09 | Unexplained shortfall (report TC13) | Suspected-first | yes | yes | 0 | yes | yes | PASS | yes |
| B10 | Downstream mixing | Proportional | yes | yes | 0 | yes | yes | PASS | yes |
| B10 | Downstream mixing | FIFO | yes | yes | 0 | yes | yes | PASS | yes |
| B10 | Downstream mixing | Suspected-first | yes | yes | 0 | yes | yes | PASS | yes |
| B11 | Below follow-threshold | Proportional | yes | yes | 0 | yes | yes | PASS | yes |
| B11 | Below follow-threshold | FIFO | yes | yes | 0 | yes | yes | PASS | yes |
| B11 | Below follow-threshold | Suspected-first | yes | yes | 0 | yes | yes | PASS | yes |
| B12 | Fan-out + fan-in + split-merge with 3 branches | Proportional | yes | yes | 0 | yes | yes | PASS | yes |
| B12 | Fan-out + fan-in + split-merge with 3 branches | FIFO | yes | yes | 0 | yes | yes | PASS | yes |
| B12 | Fan-out + fan-in + split-merge with 3 branches | Suspected-first | yes | yes | 0 | yes | yes | PASS | yes |
| B13 | Size cap | Proportional | yes | yes | 0 | yes | yes | PASS | yes |
| B13 | Size cap | FIFO | yes | yes | 0 | yes | yes | PASS | yes |
| B13 | Size cap | Suspected-first | yes | yes | 0 | yes | yes | PASS | yes |
| B14 | Money sent back to the victim | Proportional | yes | yes | 0 | yes | yes | PASS | yes |
| B14 | Money sent back to the victim | FIFO | yes | yes | 0 | yes | yes | PASS | yes |
| B14 | Money sent back to the victim | Suspected-first | yes | yes | 0 | yes | yes | PASS | yes |
| B15 | Fan-in 5->1 (report TC7) | Proportional | yes | yes | 0 | yes | yes | PASS | yes |
| B15 | Fan-in 5->1 (report TC7) | FIFO | yes | yes | 0 | yes | yes | PASS | yes |
| B15 | Fan-in 5->1 (report TC7) | Suspected-first | yes | yes | 0 | yes | yes | PASS | yes |
