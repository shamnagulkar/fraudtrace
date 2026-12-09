**E5 Latency on the development laptop (milliseconds)**

- Hardware: Apple M4 (10 cores), 16.0 GB RAM, Mac16,12, macOS-15.6.1-arm64-arm-64bit, Python 3.11.18, Java 21.0.13.1
- 100 fixed sources (seed 2026, as `make latency`): 50 simulated victim payments + 50 random non-self transactions; defaults: window 120 h, hop limit 6, follow threshold max(1 USD, 0.1% of the source), max 300 accounts, opening balance ESTIMATED; method Proportional; one warm-up request not counted
- Requests go through the real FastAPI app in-process (validation, engine, patterns, JSON); the localhost socket and the Spring Boot hop are left out (a few ms)
- Risk explain: 100 random traced edges from these traces (638 available), 20 repeats of the 100-edge request; the API allows up to 500 tx_ids per request
- PDF rendering: ReportPdf (OpenPDF) on the same 100 real traces, 5 warm-up renders not counted; the 'collect' step is the analytics calls the backend makes
- Data version fa774011aab4…; nearest-rank percentiles

| measurement | n | p50_ms | p95_ms | max_ms | mean_ms | target |
|---|---|---|---|---|---|---|
| Trace request (POST /trace, patterns included) | 100 | 9.4 | 30.8 | 40.3 | 13.6 | NFR1 p95 ≤ 5,000 ms |
|   of which engine runtime | 100 | 8 | 29 | 38 | 11.8 |  |
| Sensitivity request (3 methods) | 100 | 26.4 | 67.2 | 111.7 | 33.8 |  |
| Risk explain, 100 edges in one request | 20 | 20.3 | 22.8 | 30.3 | 21.1 |  |
| Risk explain, one edge per request | 100 | 3.2 | 3.5 | 3.9 | 3.3 |  |
| Risk explain, all edges of a trace | 100 | 5.8 | 13.6 | 15.3 | 6.9 |  |
| Report: collect inputs (explain + source record) | 100 | 8.4 | 16.4 | 18.3 | 9.5 |  |
| Report: PDF rendering (with sensitivity) | 100 | 2.6 | 5.8 | 12.9 | 3.0 | NFR3 ≤ 5,000 ms |
| Report: collect + render (sum of p95s, upper bound) | 100 | – | 22.2 | – | – | NFR3 ≤ 5,000 ms |
