# Email Risk and Sentiment Triage

**CS 410 Text Information Systems, Fall 2026: course project**
Ferdinand Cami (fcami2), individual project (approved)

Legal, compliance and operations teams get more email than anyone can read in order. The messages that need action, like escalations, complaints, deadline-driven requests and legal or reputational risk, end up buried under routine traffic. This tool takes a collection of emails and puts the ones most likely to need attention at the top. It also shows **why** each one ranked where it did.

![Ranked inbox](docs/img/inbox.png)

## What it does

| Capability | How |
|---|---|
| **Ingest** a collection | Relativity/Concordance `.dat` export, `.eml` folders, `.mbox`, Enron maildir, header-block `.txt`. Parses sender, recipients, CC, subject, body and date. Removes quoted replies so earlier messages in a thread aren't scored again. |
| **Search** | Inverted index with **Okapi BM25**, written from scratch. Accepts keywords, natural-language questions and `"exact phrases"`. |
| **Sentiment** | **VADER** (lexicon and rules) as the baseline. An optional **DistilBERT SST-2** transformer is available for comparison. |
| **Urgency and risk cues** | 27 weighted regex cues plus 2 emphasis patterns, in 6 categories: deadline, escalation, time, request, risk (legal/press/audit/safety) and emphasis (`!!`, ALL CAPS). |
| **Priority score** | `w_s·negativity + w_u·urgency (+ w_r·relevance when you search)`. A linear model, so every point of the score maps to a named signal. |
| **Explanations** | For each email: the contribution of each signal, the cues that fired and the text they matched (highlighted in the email), the negative words, and the BM25 score per query term. |
| **Evaluation** | Blind labeling UI, TREC-style pooling, P@k, Recall@k, nDCG@k and AP against **date-ordered** and random baselines, plus a bootstrap CI. Ablations cover sentiment-only and urgency-only. |
| **Interfaces** | `triage` CLI and a Flask web UI. |

## Quick start (about 2 minutes)

Requires Python 3.10+.

```bash
git clone https://github.com/<your-account>/cs410-email-triage.git
cd cs410-email-triage
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt && pip install -e .

python scripts/make_sample.py      # generates the synthetic demo collection in data/sample/ (54 emails)
triage ingest data/sample
triage rank --top 10               # highest-priority emails
triage serve                       # web UI at http://127.0.0.1:5000
pytest -q                          # 20 tests
```

If you'd rather not install the package, `python -m triage ...` works the same way.

## Using it on a real collection

```bash
triage ingest data/jeb_bush                     # folder containing a Relativity .dat + TEXT/
triage stats                                    # counts, sentiment mix, date range
triage rank --top 20 --explain                  # priority queue with explanations
triage search "complaint about unemployment benefits" --sentiment negative
triage search '"public records request"' --order date
triage explain <DOC_ID>                         # one email with its full score breakdown
triage serve                                    # browse, search, filter, label, evaluate
```

See [`data/README.md`](data/README.md) for how to export from Relativity and for column mapping (`--field-map`).

### Evaluating on your own labels

```bash
triage pool --size 200          # writes labels/labels.csv: 100 random + 100 pooled from system top ranks
triage serve                    # open /label and press H (high) / L (low) for each email; scores are hidden
triage evaluate                 # prints the metrics table, saves results/evaluation.{md,json}
triage tune                     # optional: grid-search the sentiment/urgency weight split
```

## Results

**Jeb Bush public records:** 200 blind-labeled emails, 48 of them high priority. Full analysis in [`docs/EVALUATION.md`](docs/EVALUATION.md).

| System | P@10 | P@20 | nDCG@10 | AP |
|---|---|---|---|---|
| Date-ordered baseline (newest first) | 0.100 | 0.200 | 0.066 | 0.260 |
| Random | 0.254 | 0.237 | 0.249 | 0.259 |
| Sentiment only | 0.400 | 0.400 | 0.285 | 0.371 |
| Urgency only | 0.800 | 0.700 | 0.842 | 0.595 |
| **Triage (combined)** | **0.800** | **0.600** | **0.848** | **0.559** |

In the top 10, 8 emails need attention, against 1 in inbox order. The nDCG@10 gain over the date baseline is **+0.684** (95% CI +0.321 to +1.000). The urgency and risk cues do most of the work. Sentiment helps only a little because 17 of the 48 high-priority emails are *polite* requests for help.

**On the synthetic sample** (54 emails, ground-truth labels generated with the data; this only checks that the pipeline runs end to end):

| System | P@10 | nDCG@10 | AP |
|---|---|---|---|
| Date-ordered baseline | 0.500 | 0.458 | 0.492 |
| Random | 0.418 | 0.399 | 0.470 |
| Sentiment only | 1.000 | 1.000 | 0.919 |
| Urgency only | 1.000 | 1.000 | 0.927 |
| **Triage (combined)** | **1.000** | **1.000** | **0.970** |

The sample was written to have clear signals, so these numbers are expected to be high. It only checks that the pipeline works end to end.

## Documentation

- [`docs/USAGE.md`](docs/USAGE.md): every command and option, the web UI walkthrough, and troubleshooting
- [`docs/IMPLEMENTATION.md`](docs/IMPLEMENTATION.md): architecture, algorithms, design decisions and their tradeoffs
- [`docs/EVALUATION.md`](docs/EVALUATION.md): evaluation protocol, metrics and results
- [`docs/PRESENTATION.md`](docs/PRESENTATION.md): tutorial video link and script

## Repository layout

```
triage/
  loaders.py      parse .dat / .eml / .mbox / maildir / .txt into Email objects
  text.py         tokenizer, stopwords, light stemmer, quoted-reply stripping
  index.py        inverted index + BM25 (from scratch)
  sentiment.py    VADER baseline, optional transformer
  urgency.py      weighted urgency/risk cue detector
  scorer.py       priority formula + explanations
  corpus.py       build / save / load / rank
  evaluate.py     pooling, metrics, baselines, bootstrap, weight tuning
  cli.py          `triage` command
  web/            Flask app, templates, CSS
tests/            unit + end-to-end tests
scripts/          synthetic sample generator
data/             real collections go here (gitignored); data/sample/ is generated
docs/             documentation and screenshots
```

## Data and privacy

The real evaluation collection is **not** in this repository. The Jeb Bush public email release is known to contain personal information about private citizens. `.gitignore` keeps everything under `data/` out of git. The synthetic sample is generated locally by `scripts/make_sample.py`.

## License

MIT
