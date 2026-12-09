**E4 Laundering by payment format (training days 1–6 Sep): the ACH artefact**

- 2,696,535 non-self transactions, 2,524 laundering
- Most laundering is ACH because of how the simulator generates it; a real bank would not see this. That is why B (no payment format) is deployed and A is only a comparison
- Synthetic data (IBM AML HI-Small, AMLworld); results do not transfer directly to real bank data.
- Data version fa774011aab4…

| payment_format | transactions | laundering | share_of_all_laundering | laundering_rate |
|---|---|---|---|---|
| ACH | 320,976 | 2,098 | 0.8312 | 0.0065 |
| Bitcoin | 71,918 | 34 | 0.0135 | 0.0005 |
| Cash | 294,913 | 64 | 0.0254 | 0.0002 |
| Cheque | 1,116,568 | 205 | 0.0812 | 0.0002 |
| Credit Card | 787,751 | 123 | 0.0487 | 0.0002 |
| Reinvestment | 0 | 0 | 0.0000 | – |
| Wire | 104,409 | 0 | 0.0000 | 0.0000 |
