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

200 emails judged by the author in the blind labeling UI; **48 labeled high priority (24%)**. Judgments are in [`results/jeb_bush/labels.csv`](../results/jeb_bush/labels.csv) (document IDs and labels only; no email content).

| System | P@10 | P@20 | Recall@10 | Recall@50 | nDCG@10 | nDCG@50 | AP |
|---|---|---|---|---|---|---|---|
| date_baseline (newest first) | 0.100 | 0.200 | 0.021 | 0.292 | 0.066 | 0.249 | 0.260 |
| random (mean of 50) | 0.254 | 0.237 | 0.053 | 0.253 | 0.249 | 0.250 | 0.259 |
| sentiment_only | 0.400 | 0.400 | 0.083 | 0.458 | 0.285 | 0.403 | 0.371 |
| urgency_only | **0.800** | **0.700** | 0.167 | **0.542** | 0.842 | **0.612** | **0.595** |
| **triage_combined** (0.4 / 0.6) | **0.800** | 0.600 | 0.167 | 0.521 | **0.848** | 0.584 | 0.559 |

**nDCG@10 gain of triage over the date baseline: +0.684 (95% bootstrap CI +0.321 to +1.000).**

### What the numbers say

1. **Triage beats inbox order by a wide margin.** In the top 10, 8 emails need attention, against 1 in newest-first order. The confidence interval on the nDCG@10 gain stays well clear of zero.
2. **Newest-first is worse than random here.** Recency carries no information about importance in this collection: the newest emails in the export happened to be routine. That is the problem the project set out to fix.
3. **The urgency and risk cues carry the signal.** 45 of the 48 high-priority emails fire at least one cue. Urgency alone is as good as the combined score at the top of the list and slightly better deeper down (AP 0.595 vs 0.559).
4. **Sentiment alone is weak (nDCG@10 0.285, close to random), for an informative reason.** High-priority emails are more negative on average (mean VADER compound −0.26, against +0.25 for low), but **17 of the 48 high-priority emails score positive.** These are polite requests for help ("I would be so grateful if someone could look into my son's case"). Negativity catches angry escalations and misses courteous ones, so it works as a tiebreaker, not as a primary signal.
5. **The weight split is robust.** `triage tune` gives nDCG@10 between 0.84 and 0.86 for any sentiment weight from 0.0 to 0.7, and it drops only when sentiment dominates (0.79 at 0.8, 0.28 at 1.0). The best grid point (0.7 / 0.3, 0.855) is within noise of the default (0.848), so **the default weights are kept.** Picking weights on the same 200 labels used for testing would overstate the result.

### Error analysis

**False positives in the top 20** (5 of 8 are the same pattern): long forwarded news articles and opinion pieces, such as a citrus-canker editorial, a malpractice news story, prison-reform and insurance-fraud commentary. They are full of legal, crime and safety vocabulary but need no action from the office. This is the "forwarded article" limitation noted in [IMPLEMENTATION.md](IMPLEMENTATION.md#limitations-and-future-work). Length normalization reduced it but didn't remove it.

**Misses** (high priority, no cues fired, 3 of 48): an adoption case, a report of sexual assault in a prison, and one email with no subject. The cue lexicon has no child-welfare or sexual-assault vocabulary. Adding those terms is the obvious next step, but they were **not** added after seeing these labels, so the reported numbers stay honest.

**Cue category precision** among judged emails (high / emails where the category fired): deadline 8/14 (57%), request 20/47 (43%), risk 38/92 (41%), emphasis 7/18 (39%), escalation 22/64 (34%), time 14/50 (28%). Explicit deadlines are the most reliable cue; vague time words ("today", "this week") are the least.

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
