**E5 Reproducibility, sizes and the database build**

- Hardware: Apple M4 (10 cores), 16.0 GB RAM, Mac16,12, macOS-15.6.1-arm64-arm-64bit, Python 3.11.18, Java 21.0.13.1
- Raw data: IBM AML HI-Small (3 files); data version fa774011aab4…
- Synthetic data (IBM AML HI-Small, AMLworld); results do not transfer directly to real bank data.

| measurement | value |
|---|---|
| NFR4 reproducibility: identical trace result on a second run | 100 / 100 |
| Trace size: accounts (median / max) | 2 / 12 |
| Trace size: traced edges (median / max) | 5 / 44 |
| Report PDF pages (median / max) | 5 / 7 |
| Report PDF size, KB (median / max) | 9 / 19 |
| DuckDB build from the raw CSVs (make data, without verify) | 8.3 s |
| DuckDB build peak memory (whole process; DuckDB capped at 3 GB) | 2.77 GB |
| DuckDB file after the build | 548 MB |
| DuckDB file with risk features and scores (after make train) | 959 MB |
| Fresh build has the same data_version as the live database | yes |
