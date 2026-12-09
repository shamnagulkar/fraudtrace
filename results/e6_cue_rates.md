**E6 Share of UCI test messages on which each regex cue fires**

- UCI SMS Spam Collection (Almeida & Gómez Hidalgo 2011): SPAM vs HAM, mostly UK marketing and premium-rate texts vs personal chat. NOT scam-specific and NOT Indian bank messages.
- 1,035 test messages (131 spam, 904 ham) from 5,574 rows after removing 403 exact duplicates; stratified 80/20 split, seed 2026; training 4,136 messages
- Cues were written for Indian bank scams before E6 and are shown separately from the score; on UK spam they mainly see links and prizes

| Cue | Spam | Ham |
|---|---|---|
| LINK | 0.107 | 0.000 |
| URGENCY | 0.115 | 0.004 |
| ACCOUNT_THREAT | 0.000 | 0.000 |
| CREDENTIAL_REQUEST | 0.000 | 0.000 |
| PRIZE_OR_REFUND | 0.244 | 0.004 |
| PAYMENT_REQUEST | 0.000 | 0.000 |
| ANY | 0.405 | 0.009 |
