# Usage

## Install

```bash
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt
pip install -e .                                      # provides the `triage` command
# optional transformer sentiment:
pip install -r requirements-transformer.txt
```

Every command takes `--corpus PATH` before the subcommand (default `.triage/corpus.json.gz`, or set `TRIAGE_CORPUS`).

## Commands

### `triage ingest PATH`
Parse, index and score a collection. PATH can be a single file or a folder. If a folder contains a `.dat`, the load file defines the collection.

| Option | Meaning |
|---|---|
| `--sentiment vader\|transformer` | sentiment model (default `vader`) |
| `--limit N` | ingest only the first N emails, for quick trials |
| `--field-map FIELD=COLUMN ...` | override `.dat` column mapping. Fields: `doc_id sender recipients cc subject date text_path body` |

```bash
triage ingest data/sample
triage ingest data/jeb_bush --field-map doc_id=BegBates date="Date Sent"
triage --corpus .triage/transformer.json.gz ingest data/jeb_bush --sentiment transformer
```

### `triage stats`
Document count, vocabulary size, sentiment distribution, number of emails with urgency cues, and date range.

### `triage rank`
The priority queue, without a query.

| Option | Meaning |
|---|---|
| `--top N` | number of results (default 20) |
| `--sentiment negative\|neutral\|positive` | filter |
| `--order priority\|date` | sort |
| `--explain` | print the score breakdown under each email |

### `triage search "QUERY"`
Same options as `rank`, plus `--order relevance`. The query can be keywords, a natural-language question, or contain `"exact phrases"`. Only matching emails are returned, and query relevance becomes the third signal.

```bash
triage search "hurricane damage claims still not paid" --top 10 --explain
triage search '"public records request"' --sentiment negative
```

### `triage explain DOC_ID`
Shows the email (headers and clean body) and the full score breakdown.

### `triage pool --size 200 [--seed 42] [--out labels/labels.csv]`
Creates the judgment pool: half from the union of the top 60 of each system (combined, sentiment-only, urgency-only), half random, shuffled. Running it again keeps any labels already in the file.

### `triage evaluate [--labels labels/labels.csv] [--out results]`
Metrics table for all systems. Writes `evaluation.md` and `evaluation.json`.

### `triage tune [--metric nDCG@10] [--apply]`
Grid-searches the sentiment weight from 0 to 1 (urgency = 1 − w). `--apply` saves the best weights into the corpus.

### `triage serve [--port 5000] [--host 127.0.0.1] [--labels labels/labels.csv]`
Starts the web UI.

## Web UI

| Page | What you can do |
|---|---|
| **Inbox** `/` | Search box (keywords, questions, "phrases"), sentiment filter, sort by priority, newest or relevance. Each row shows a stacked bar (orange = sentiment, blue = urgency, green = relevance), the VADER compound score, the urgency score, and the top reasons as tags. |
| **Email** `/email/<id>` | Cue matches highlighted in blue and query terms in green. The side panel shows each signal's raw value and weighted contribution, sentiment detail, every cue that fired with its matched text and points, and BM25 per query term. Quoted earlier messages are collapsed and marked as not scored. |
| **Label** `/label` | Blind labeling: no scores shown. Press **H** for high, **L** for low, **U** to undo. Saves after every click, so you can stop and resume. |
| **Evaluate** `/evaluate` | Live metrics table once at least 20 emails are labeled, including at least one high. |

![Email detail](img/email.png)

## Labeling guideline

Label an email **high priority** if a legal, compliance or operations reviewer would need to act on it or route it soon. That covers:
- a complaint or escalation that expects a response
- a request with a deadline or explicit time pressure
- legal or regulatory exposure (litigation, subpoena, audit, public records request, potential violation)
- media or reputational risk
- safety concerns or threats
- a constituent or customer in hardship asking for help

Everything else is **low**: newsletters, thank-yous, scheduling, FYIs, general opinions with no ask.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `Could not find a document id column` | Run `--field-map doc_id=<your control number column>` |
| `[warn] N rows referenced text files that were not found` | Keep the `.dat` and its `TEXT/` folder in the same relative layout as the export |
| All dates missing | Map the date column, e.g. `--field-map date="Date Sent"`. Date and time in separate columns are joined automatically if the time column is named `Sent Time` |
| Odd characters (Ã©) | The export was not UTF-8. The loader falls back to cp1252, so re-export as UTF-8 if it still looks wrong |
| Port in use | `triage serve --port 5050` |
