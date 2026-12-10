# Email Risk and Sentiment Triage

**CS 410 Text Information Systems, Fall 2026: course project**
Ferdinand Cami (fcami2), individual project (approved)

**Tutorial video:** https://mediaspace.illinois.edu/media/t/1_gf5l6iqx

I've spent most of my career running eDiscovery and hosted review operations. The same problem shows up in every large email collection: the messages that matter (escalations, complaints, deadlines, legal exposure) are buried in routine traffic, and nobody has time to read everything in order. Reviewers end up working the queue by date or by custodian, and the urgent items surface late.

This project is a lightweight triage engine for that problem. It ingests an email collection, ranks it so the messages most likely to need action come first, and shows the reason for every ranking. Explainability was a hard requirement. If a reviewer or a client can't see why something was flagged, they won't trust the ranking, and an untrusted ranking doesn't get used.

![Ranked inbox](docs/img/inbox.png)

## What it does

| Capability | How |
|---|---|
| **Ingest** | Reads Relativity/Concordance `.dat` exports directly, plus `.eml`, `.mbox`, Enron maildir and header-block `.txt`. Strips quoted replies and organization disclaimers so only what the sender actually wrote gets scored. |
| **Search** | Inverted index with Okapi BM25, built from scratch. Handles keywords, plain-English questions and `"exact phrases"`. |
| **Sentiment** | VADER as the baseline. Optional DistilBERT transformer for comparison. |
| **Urgency and risk** | 27 weighted cues plus 2 emphasis patterns across deadline, escalation, time, request, legal/regulatory/press risk and emphasis. Think of it as a transparent search-term list, the kind reviewers already know how to audit. |
| **Priority** | `0.4 × negativity + 0.6 × urgency`, with query relevance added when you search. A linear model on purpose: every point of the score traces back to a named signal. |
| **Explanations** | Per-signal contributions, the exact phrases that fired (highlighted in the email), the negative words, and BM25 per query term. |
| **Evaluation** | Blind labeling UI, pooled judgments, P@k / Recall@k / nDCG@k / AP against newest-first and random baselines, ablations, and a bootstrap confidence interval. |
| **Interfaces** | `triage` CLI and a Flask web app. |

## Results

I tested it on the Jeb Bush public email records (4,046 emails from early 2003, exported from Relativity). I labeled 200 emails blind, with scores hidden; 48 were high priority. Full analysis is in [`docs/EVALUATION.md`](docs/EVALUATION.md).

| System | P@10 | P@20 | nDCG@10 | AP |
|---|---|---|---|---|
| Newest first (inbox order) | 0.100 | 0.200 | 0.066 | 0.260 |
| Random | 0.254 | 0.237 | 0.249 | 0.259 |
| Sentiment only | 0.400 | 0.400 | 0.285 | 0.371 |
| Urgency only | 0.800 | 0.700 | 0.842 | 0.595 |
| **Triage (combined)** | **0.800** | **0.600** | **0.848** | **0.559** |

**The short version:**
- **Triage works.** 8 of the top 10 need attention, against 1 in inbox order. The nDCG@10 gain is +0.692 (95% CI +0.321 to +0.936).
- **Inbox order is worse than random.** Recency tells you nothing about importance, which is the whole case for triage.
- **The urgency and risk cues do the heavy lifting.** 45 of the 48 important emails fired at least one cue.
- **Sentiment alone is close to useless, and the reason matters.** 17 of the 48 important emails were *polite*: people courteously asking for help with a benefits claim or a family member's case. Anyone who has run a support or escalation queue knows the quiet ones can be the most serious. Sentiment is a tiebreaker, not the main signal.

## Quick start

Requires Python 3.10+.

```bash
git clone https://github.com/ferdcami/cs410-email-triage.git
cd cs410-email-triage
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt && pip install -e .

python scripts/make_sample.py      # builds a synthetic demo collection in data/sample/
triage ingest data/sample
triage rank --top 10               # highest-priority emails
triage serve                       # web UI at http://127.0.0.1:5000
pytest -q                          # 22 tests
```

`python -m triage ...` works too if you'd rather not install the package.

## Running it on a real collection

```bash
triage ingest data/jeb_bush                     # folder with a Relativity .dat + TEXT/
triage stats                                    # counts, sentiment mix, date range
triage rank --top 20 --explain                  # priority queue with reasons
triage search "complaint about unemployment benefits" --sentiment negative
triage search '"public records request"' --order date
triage explain <DOC_ID>                         # one email, full score breakdown
triage serve                                    # browse, search, label, evaluate
```

[`data/README.md`](data/README.md) covers the Relativity export settings and column mapping.

### Evaluating on your own labels

```bash
triage pool --size 200     # 100 random + 100 pooled from each system's top results
triage serve               # /label: H = high, L = low, scores hidden
triage evaluate            # metrics table, saved to results/
triage tune                # optional: check the sentiment/urgency weight split
```

## Documentation

- [`docs/USAGE.md`](docs/USAGE.md): every command, the web UI, the labeling guideline, troubleshooting
- [`docs/IMPLEMENTATION.md`](docs/IMPLEMENTATION.md): architecture, algorithms, and the reasoning behind each design call
- [`docs/EVALUATION.md`](docs/EVALUATION.md): protocol, results, error analysis
- [`docs/PRESENTATION.md`](docs/PRESENTATION.md): tutorial video ([watch on Media Space](https://mediaspace.illinois.edu/media/t/1_gf5l6iqx)) and script

## Repository layout

```
triage/
  loaders.py      .dat / .eml / .mbox / maildir / .txt → Email objects
  text.py         tokenizer, stopwords, light stemmer, quote and disclaimer stripping
  index.py        inverted index + BM25
  sentiment.py    VADER baseline, optional transformer
  urgency.py      weighted urgency and risk cues
  scorer.py       priority formula + explanations
  corpus.py       build / save / load / rank
  evaluate.py     pooling, metrics, baselines, bootstrap, weight tuning
  cli.py          `triage` command
  web/            Flask app, templates, CSS
tests/            unit and end-to-end tests
scripts/          synthetic sample generator
data/             real collections go here (gitignored); data/sample/ is generated
results/          evaluation output and the 200 judgments (IDs and labels only)
docs/             documentation and screenshots
```

## Data and privacy

The Bush emails are not in this repo, and they shouldn't be. The public release is known to include private citizens' personal information. Everything under `data/` is gitignored, and the demo runs on a synthetic collection generated locally. The only thing committed from the real collection is the label file: document IDs and 0/1 judgments, with no content.

## License

MIT
