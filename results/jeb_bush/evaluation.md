Judged emails: 200  (high priority: 48)

| System | P@10 | P@20 | Recall@10 | Recall@50 | nDCG@10 | nDCG@50 | AP |
|---|---|---|---|---|---|---|---|
| date_baseline | 0.100 | 0.200 | 0.021 | 0.292 | 0.066 | 0.249 | 0.260 |
| random | 0.254 | 0.237 | 0.053 | 0.253 | 0.249 | 0.250 | 0.259 |
| sentiment_only | 0.400 | 0.400 | 0.083 | 0.458 | 0.285 | 0.403 | 0.371 |
| urgency_only | 0.800 | 0.700 | 0.167 | 0.542 | 0.842 | 0.612 | 0.595 |
| triage_combined | 0.800 | 0.600 | 0.167 | 0.521 | 0.848 | 0.584 | 0.559 |

nDCG@10 gain of triage over date baseline: +0.684 (95% bootstrap CI +0.321 to +1.000)
