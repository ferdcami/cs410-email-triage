# Evaluation

## The question

Does triage put the emails that need attention at the top, and does it beat the way people actually work a queue, which is newest first?

## How I tested it

1. **Collection.** The Jeb Bush public email records, exported from Relativity: 4,103 emails from January to March 2003, and 4,046 after removing exact duplicates. VADER rates 380 of them negative, 265 neutral and 3,399 positive. 1,436 fire at least one urgency cue. Indexing and scoring the whole set takes about 7 seconds on a laptop.
2. **Pool.** `triage pool --size 200` draws 100 emails at random and 100 from the top 60 of each system being tested, then shuffles them. This is TREC-style pooling. The random half keeps the sample honest. The pooled half makes sure there are enough important emails in the set for P@10 to mean anything. A purely random sample from a mostly routine inbox would give you a handful of positives and a lot of noise.
3. **Labels.** I labeled all 200 in the `/label` screen, which hides every score. The test I applied: *if I were a legal, compliance or operations reviewer working this inbox, would I need to act on this or route it soon?* The full guideline is in [USAGE.md](USAGE.md#labeling-guideline). **48 of the 200 (24%) were high priority.** The judgments are in [`results/jeb_bush/labels.csv`](../results/jeb_bush/labels.csv) (IDs and labels only).
4. **Scoring.** Every system ranks the same 200 judged emails. Unjudged emails are left out rather than assumed to be low priority.

| System | What it is |
|---|---|
| `date_baseline` | Newest first: the default inbox order |
| `random` | Average of 50 random orderings |
| `sentiment_only` | VADER negativity only |
| `urgency_only` | Urgency and risk cues only |
| `triage_combined` | 0.4 × negativity + 0.6 × urgency (the defaults, set before labeling) |

Metrics: P@10, P@20, Recall@10, Recall@50, nDCG@10, nDCG@50 and Average Precision. The headline is the **nDCG@10 gain over newest-first**, with a 95% paired bootstrap confidence interval (1,000 resamples).

## Results

| System | P@10 | P@20 | Recall@10 | Recall@50 | nDCG@10 | nDCG@50 | AP |
|---|---|---|---|---|---|---|---|
| date_baseline (newest first) | 0.100 | 0.200 | 0.021 | 0.292 | 0.066 | 0.249 | 0.260 |
| random (mean of 50) | 0.254 | 0.237 | 0.053 | 0.253 | 0.249 | 0.250 | 0.259 |
| sentiment_only | 0.400 | 0.400 | 0.083 | 0.458 | 0.285 | 0.403 | 0.371 |
| urgency_only | **0.800** | **0.700** | 0.167 | **0.542** | 0.842 | **0.612** | **0.595** |
| **triage_combined** | **0.800** | 0.600 | 0.167 | 0.521 | **0.848** | 0.584 | 0.559 |

**nDCG@10 gain over newest-first: +0.692 (95% bootstrap CI +0.321 to +0.936).**

## What I take from it

**1. Triage does the job.** 8 of the top 10 need attention, against 1 when you work the queue newest first. The confidence interval stays well clear of zero, so this isn't a lucky draw.

**2. Newest-first is worse than random.** That surprised me less than it might surprise others. Recency is how most queues get worked, and it carries no information about importance. In this export the newest emails happened to be routine. That is exactly the failure mode triage is meant to fix.

**3. The urgency and risk cues carry almost all the signal.** 45 of the 48 important emails fired at least one cue. Urgency alone matches the combined score at the top and is slightly better further down (AP 0.595 vs 0.559). If I were shipping this, I'd lead with the cues and treat everything else as refinement.

**4. Sentiment on its own is weak, and the reason is the most useful finding here.** Important emails are more negative on average (mean VADER compound −0.26, against +0.25 for routine ones). But **17 of the 48 important emails score as positive.** These are people politely asking for help: a benefits claim, a family member's case, a facility problem. Anyone who has run an escalation queue knows the courteous email can be the serious one. Ranking on tone alone misses them. Sentiment earns its place as a tiebreaker, not as a primary signal.

**5. I kept the default weights.** `triage tune` gives nDCG@10 between 0.84 and 0.86 for any sentiment weight from 0.0 to 0.7, and it only falls off when sentiment dominates (0.79 at 0.8, 0.28 at 1.0). The best grid point (0.7 / 0.3, 0.855) is within noise of the default (0.848). Choosing weights on the same 200 labels I'm reporting on would overstate the result, so I didn't.

## Where it gets it wrong

**False positives.** 5 of the 8 non-urgent emails in the top 20 are the same pattern: forwarded news stories and opinion pieces, such as a citrus-canker editorial, a malpractice news story, and prison-reform and insurance-fraud commentary. They're full of legal and crime vocabulary and need no action from the office. Length normalization helped but didn't solve it. The fix is a forwarded-article detector, covered in [IMPLEMENTATION.md](IMPLEMENTATION.md#limitations-and-future-work).

**Misses.** 3 of the 48 important emails fired no cues: an adoption case, a report of sexual assault in a prison, and one email with no subject. The cue list has no child-welfare or sexual-assault vocabulary. Those are the obvious next additions. I deliberately did **not** add them after seeing these labels; that would be grading my own homework.

**Cue reliability.** Share of judged emails labeled high when each category fired: deadline 8/14 (57%), request 20/47 (43%), risk 38/92 (41%), emphasis 7/18 (39%), escalation 22/64 (34%), time 14/50 (28%). Explicit deadlines are the most trustworthy cue. Vague time words like "today" and "this week" are the least. That ordering is consistent with how I'd weight these by hand in a review protocol.

## Caveats

- **One annotator, and it's me.** Scores were hidden while I labeled, but there's no second reviewer and no agreement measurement. In a production setting I'd want a QC sample labeled by someone else.
- **The pool overstates prevalence.** Half the pool came from the top of the rankings, so absolute precision is optimistic. The comparison between systems is still fair, because they all rank the same set.
- **200 labels is a small sample.** A few points of difference in P@10 is noise. That's why the confidence interval is there.

## Synthetic sample (pipeline check only)

54 generated emails with built-in labels. The signals are obvious by design, so these numbers only confirm the pipeline runs end to end.

| System | P@10 | P@20 | Recall@10 | Recall@50 | nDCG@10 | nDCG@50 | AP |
|---|---|---|---|---|---|---|---|
| date_baseline | 0.500 | 0.550 | 0.208 | 0.917 | 0.458 | 0.717 | 0.492 |
| random | 0.418 | 0.439 | 0.174 | 0.922 | 0.399 | 0.705 | 0.470 |
| sentiment_only | 1.000 | 0.950 | 0.417 | 0.958 | 1.000 | 0.959 | 0.919 |
| urgency_only | 1.000 | 1.000 | 0.417 | 0.958 | 1.000 | 0.961 | 0.927 |
| triage_combined | 1.000 | 1.000 | 0.417 | 1.000 | 1.000 | 0.994 | 0.970 |
