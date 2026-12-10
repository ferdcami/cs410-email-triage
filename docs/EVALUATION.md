# Evaluation

## Question

Does the triage score put emails that need attention closer to the top than the default inbox order (newest first)?

## Protocol

1. **Collection:** a subset of the Jeb Bush public email records, exported from Relativity and ingested with `triage ingest`.
2. **Pool (`triage pool --size 200`):** 100 emails drawn from the union of the top 60 of each system under test (combined, sentiment-only, urgency-only), plus 100 drawn uniformly at random, then shuffled. This is TREC-style pooling. The random half keeps the sample representative, and the pooled half makes sure enough high-priority emails get judged for P@10 and nDCG@10 to mean something.
3. **Judgments:** each email was labeled high (1) or low (0) in the `/label` UI, which hides all scores, using the guideline in [USAGE.md](USAGE.md#labeling-guideline).
4. **Scoring:** each system ranks the **same** judged set (condensed-list evaluation). Unjudged emails are left out rather than assumed low.

### Systems

| System | Description |
|---|---|
| `date_baseline` | Newest first: the default inbox order |
| `random` | Mean of 50 random orderings |
| `sentiment_only` | VADER negativity only |
| `urgency_only` | Urgency/risk cues only |
| `triage_combined` | 0.4·negativity + 0.6·urgency (default weights) |

### Metrics
P@10, P@20, Recall@10, Recall@50, nDCG@10, nDCG@50 (binary gain, log₂ discount), and Average Precision. The headline number is the **nDCG@10 gain over the date baseline**, with a 95% paired bootstrap confidence interval (1,000 resamples of the judged set).

## Results

### Jeb Bush public records (200 judged emails)

Collection: 4,103 exported emails, January to March 2003, with 4,046 left after removing exact duplicates. VADER labels 380 negative, 265 neutral and 3,399 positive. 1,436 emails have at least one urgency cue. Indexing and scoring take about 7 seconds on a laptop.

> Run `triage evaluate` after labeling and paste `results/evaluation.md` here.

_Pending: label the pool and run the evaluation._

### Synthetic sample (pipeline check)

54 emails. Labels come from the generator, so this is a correctness check, not evidence that the approach works on real email.

| System | P@10 | P@20 | Recall@10 | Recall@50 | nDCG@10 | nDCG@50 | AP |
|---|---|---|---|---|---|---|---|
| date_baseline | 0.500 | 0.550 | 0.208 | 0.917 | 0.458 | 0.717 | 0.492 |
| random | 0.418 | 0.439 | 0.174 | 0.922 | 0.399 | 0.705 | 0.470 |
| sentiment_only | 1.000 | 0.950 | 0.417 | 0.958 | 1.000 | 0.959 | 0.919 |
| urgency_only | 1.000 | 1.000 | 0.417 | 0.958 | 1.000 | 0.961 | 0.927 |
| triage_combined | 1.000 | 1.000 | 0.417 | 1.000 | 1.000 | 0.994 | 0.970 |

nDCG@10 gain over date baseline: +0.544 (95% bootstrap CI +0.208 to +0.863).

The sample also exercises the hard cases: "Not urgent, whenever you have time", a cheerful note about a holiday-party RSVP deadline, and quiet requests for help with no urgent wording.

## Threats to validity

- **One annotator,** who also built the system. Scores were hidden while labeling to reduce bias, but there is no inter-annotator agreement measurement.
- **Pool composition:** half the pool comes from system top ranks, so the share of high-priority emails in the pool is higher than in the collection. Absolute precision is optimistic, but the **comparison between systems is fair**, because every system ranks the same judged set.
- **Small sample:** with 200 judgments, differences of a few points in P@10 are noise. The bootstrap CI is reported for that reason.
- **Weights not fit on the test labels:** the default weights were set before labeling. `triage tune` results are reported for reference only and are not the headline number.
