Judged emails: 54  (high priority: 24)

| System | P@10 | P@20 | Recall@10 | Recall@50 | nDCG@10 | nDCG@50 | AP |
|---|---|---|---|---|---|---|---|
| date_baseline | 0.500 | 0.550 | 0.208 | 0.917 | 0.458 | 0.717 | 0.492 |
| random | 0.418 | 0.439 | 0.174 | 0.922 | 0.399 | 0.705 | 0.470 |
| sentiment_only | 1.000 | 0.950 | 0.417 | 0.958 | 1.000 | 0.959 | 0.919 |
| urgency_only | 1.000 | 1.000 | 0.417 | 0.958 | 1.000 | 0.961 | 0.927 |
| triage_combined | 1.000 | 1.000 | 0.417 | 1.000 | 1.000 | 0.994 | 0.970 |

nDCG@10 gain of triage over date baseline: +0.544 (95% bootstrap CI +0.208 to +0.863)
