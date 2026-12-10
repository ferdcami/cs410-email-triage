# Implementation

This doc covers how the system works and why I made each design call. Two principles drove most of the decisions:

1. **Explainability beats a small accuracy gain.** In review work, a score nobody can explain doesn't get trusted, and a score that isn't trusted doesn't get used. Every number this tool produces traces back to a named signal and the text that triggered it.
2. **Build for the data you actually get.** Real collections arrive as Relativity load files, with disclaimers, reply chains, Exchange addresses and inconsistent dates. Most of the work went into handling that properly.

## Architecture

```
            ┌────────────┐   ┌────────────┐   ┌──────────────────────────────┐
 .dat/.eml ─▶  loaders   ├──▶│   Email    ├──▶│ Corpus.build (once, offline) │
 .mbox/... │ parse+dedupe│   │ (clean_body│   │  ├─ BM25Index.add            │
            └────────────┘   │  no quotes)│   │  ├─ VADER sentiment          │
                             └────────────┘   │  └─ urgency.detect           │
                                              └──────────────┬───────────────┘
                                                             │ gzip JSON
                                                   .triage/corpus.json.gz
                                                             │
                             ┌──────────────────────────────▼──────────────┐
          query, filters ───▶│ Corpus.rank: BM25 search → scorer.score_doc  │──▶ CLI / Flask UI
                             │  priority = Σ w·signal, plus explanation     │
                             └──────────────────────────────────────────────┘
```

I do all the expensive work (parsing, tokenizing, sentiment, cue detection) once, at ingest. At query time it's just a BM25 lookup and a weighted sum. On a laptop, 20,000 emails index in about 5 seconds and rank in under 200 ms, and the 4,046-email Bush collection takes about 7 seconds end to end.

## 1. Ingestion (`loaders.py`)

| Input | Detection | Notes |
|---|---|---|
| Relativity / Concordance `.dat` | extension | Splits on `þ\x14þ`, turns `®` back into newlines, tries UTF-8, UTF-16, then cp1252. Matches columns against aliases (`Email Subject`, `Subject`, ...). `--field-map` overrides. Resolves extracted-text paths relative to the load file, including `TEXT\0001\X.txt` volume paths. |
| `.eml` | extension | Uses `email.policy.default`. Prefers `text/plain` parts and falls back to HTML with tags stripped. |
| `.mbox` | extension | Python's `mailbox` module. |
| Enron maildir | no extension, RFC 822 headers in the first 2 KB | |
| `.txt` with header block | extension | Reads `From/To/Sent/Subject` from the top of the file, including folded headers. Also used when a `.dat` has text but no metadata. |

**Dates.** I try explicit `strptime` formats **before** RFC 2822 parsing. The tests caught a nasty one: Python's `parsedate_to_datetime("10/23/2004 05:01 PM")` quietly returns 05:01 with no error. In a load file, every PM email would have been 12 hours off, and the newest-first baseline I compare against would have been wrong without anyone noticing. Bad dates in productions are a classic source of downstream problems, so this gets a regression test.

**Deduplication.** Exact duplicates (same sender, subject, date and first 500 characters of clean body) are removed. Colliding IDs get a suffix.

**Quoted-reply stripping (`text.strip_quoted`).** Reply chains repeat earlier messages. Without stripping them, a one-line "Fixed, thanks" reply to a long angry thread scores as angry and urgent. That's the same reason email threading exists in review platforms: you want to judge each message on what it adds. The stripper keeps lines up to the first `-----Original Message-----`, `On ... wrote:`, `>` quote, embedded `From:` header (after line 3), or signature marker (`--`, "Sent from my BlackBerry"). If nothing useful is left (a bare forward), it keeps the full body. Organization disclaimers are removed too: Florida's standard public-records notice, which is appended to every gubernatorial email and contains "public records", "media" and "request", and any paragraph with three or more legal-disclaimer phrases ("confidential", "intended recipient", "received this in error", ...). Before I added this filter, the disclaimer alone set off the media/press risk cue on most of the governor's outgoing mail. I wouldn't have predicted that from a spec. It showed up the first time I looked at real cue counts. Retrieval uses the full body so search can still find text in quoted content. Sentiment and urgency use only the stripped body.

## 2. Retrieval (`index.py`)

An inverted index written from scratch: `term → {doc_index: tf}`, plus document lengths.

```
score(D,Q) = Σ_t IDF(t) · tf·(k1+1) / (tf + k1·(1 − b + b·|D|/avgdl))
IDF(t)     = ln(1 + (N − df + 0.5)/(df + 0.5))     k1 = 1.2, b = 0.75
```

- **Why BM25 instead of TF-IDF cosine:** term frequency saturates (k1) and length is normalized (b). Both matter for email, where body length ranges from one line to a 30-page forward.
- **Lucene-style IDF** stays positive. With classic Robertson IDF, terms that appear in more than half the documents (common in a single-custodian collection) would get negative weight.
- **Subject weighting:** the subject is indexed twice. That is a cheap field boost without building a separate BM25F index.
- **Natural-language queries** go through the same tokenizer (stopwords and a light stemmer), so "who complained about the missed deadline" becomes `{complain, miss, deadline}`.
- **Phrases:** `"public records request"` is required as a substring and adds a ×1.5 boost per matched phrase.
- **Light stemmer instead of Porter:** it only strips plurals, -ed and -ing. Porter merges terms that mean different things (for example `general` / `generate` → `gener`). In review, a false match costs more than a missed variant, because it puts the wrong document in front of a reviewer, so I chose the conservative option.

## 3. Sentiment (`sentiment.py`)

**VADER** is the baseline. It is a lexicon of about 7,500 human-rated terms plus rules for negation ("not helpful"), intensifiers ("extremely"), contrast ("but"), CAPS emphasis and `!` punctuation. Those are the same features that show up in escalation emails. It needs no training data, runs on CPU in well under a millisecond per email, and every result can be traced to specific words. The explanation lists the words whose lexicon valence is ≤ −1.5.

- `compound ≤ −0.05` → negative, `≥ 0.05` → positive (the VADER authors' thresholds).
- Only **negativity** (`max(0, −compound)`) goes into priority. Positive tone never lowers priority, because a polite subpoena still needs action. The evaluation proved this mattered more than I expected: 17 of the 48 high-priority emails scored as positive.

**Transformer option** (`--sentiment transformer`): `distilbert-base-uncased-finetuned-sst-2-english`. SST-2 is binary (movie reviews), so outputs with confidence below 0.6 are mapped to neutral. It is optional because it means a download of about 500 MB and is much slower on CPU. It is there to compare against VADER, not to replace it.

## 4. Urgency and risk cues (`urgency.py`)

There are 27 regex cues plus 2 emphasis patterns. Each cue is a compiled regex with a weight and a category:

| Category | Examples | Weight range |
|---|---|---|
| deadline | `deadline`, `due by`, `no later than`, `by Friday / EOD / 5pm`, `time-sensitive` | 0.8–1.5 |
| escalation | `urgent`, `ASAP`, `escalate`, `still waiting`, `second request`, `unacceptable`, `emergency` | 1.4–2.0 |
| time | `today`, `tonight`, `within 24 hours`, `tomorrow` | 0.4–1.0 |
| request | `please respond/advise`, `action required`, `requires your approval` | 0.5–1.5 |
| risk | `lawsuit`, `attorney`, `subpoena`, `public records request`, `FOIA`, `audit`, `reporter`, `threat`, `fraud` | 0.8–2.2 |
| emphasis | `!!`, two or more ALL-CAPS words (with a whitelist for acronyms) | capped at 1.5 |

```
contribution = weight · (1 + 0.25·min(count−1, 4)) · (1.5 if the cue is in the subject)
urgency      = 1 − exp(−Σ contribution / 4)
```

Before matching, URLs and email addresses are removed, and texts longer than 300 words have their cue total divided by √(words/300). That is the same idea as BM25's length normalization: a forwarded 2,000-word news article hits "lawsuit", "crisis" and "today" by chance, and shouldn't outrank a three-line "I need this by Friday". The ALL CAPS cue fires only when at least 30% of words are capitalized (real shouting), so acronyms like FCAT or FDOT don't trigger it.

Repeated mentions add a diminishing bonus. A cue in the subject line counts 1.5× because the sender chose to flag it. The exponential squash keeps urgency in 0..1: one strong cue, like a subpoena, gives about 0.4, and five cues give about 0.9. That way a long email that hits ten weak cues can't outrank a short email with one serious cue.

**Why rules instead of a classifier:** with 200 labels, a supervised urgency model would overfit, and I couldn't explain its output to a reviewer. The cue list works like a search-term report: transparent, auditable, and something legal teams already know how to negotiate and defend. The evaluation backed the call: these cues carry almost all of the ranking signal. A learned model is the right next step once there are enough labels (see future work).

## 5. Priority score (`scorer.py`)

```
no query:  priority = 0.4·negativity + 0.6·urgency
query:     priority = (0.4·negativity + 0.6·urgency + 0.35·relevance) / 1.35
relevance  = BM25 / max BM25 in the result set
```

Weights are renormalized, so the score always falls in 0..1 and the contributions sum exactly to the priority. A unit test checks this, and the stacked bar in the UI depends on it. I gave urgency more weight than sentiment because plenty of high-priority email is neutral or polite in tone (legal notices, deadline reminders, courteous requests for help), and plenty of negative email is just venting. I set the weights before labeling. `triage tune` later confirmed the result isn't sensitive to the exact split: nDCG@10 stays between 0.84 and 0.86 for any sentiment weight from 0 to 0.7.

## 6. Evaluation (`evaluate.py`)

See [EVALUATION.md](EVALUATION.md). In short: pooled blind judgments, condensed-list evaluation (each system ranks only judged documents), P@k, Recall@k, nDCG@k with binary gain, AP, a date baseline, a random baseline averaged over 50 shuffles, ablations, and a paired bootstrap CI on the nDCG@10 gain.

## 7. Interfaces

- **CLI** (`cli.py`): argparse subcommands. The corpus path defaults to `.triage/corpus.json.gz` and can be overridden with `--corpus` or the `TRIAGE_CORPUS` environment variable.
- **Web** (`web/app.py`): Flask with server-side Jinja templates and no JavaScript framework. Pages are the ranked inbox (search, sentiment filter, sort, paging), an email view (cue and query highlighting, score breakdown, quoted text collapsed), blind labeling with keyboard shortcuts that writes `labels/labels.csv` after every click, and live evaluation. Highlighting escapes the email text before inserting `<mark>` tags, so markup inside an email can't inject HTML.

## 8. Persistence

The corpus is a single gzip JSON file holding emails, postings, signals and weights. It is human-inspectable, has no database dependency, and is about 1 MB per 20k short emails. For collections in the millions, the posting lists would move to SQLite FTS5 or Tantivy. The `BM25Index` interface stays the same.

## Design iteration on the real collection

Once the Bush export was loaded, I looked at cue frequencies and the top 30 results **before labeling anything**, and fixed what was obviously wrong. Doing it before labeling kept the evaluation clean:

| Observation | Change |
|---|---|
| Media/press cue fired on most of the governor's replies | Strip the Florida public-records disclaimer |
| "confidential"/"privileged" hits were mostly corporate footers | Paragraph-level disclaimer filter. The cue now requires "do not forward" or "strictly confidential" |
| 710 emails flagged ALL CAPS, mostly acronyms (FCAT, FDOT) | Fire only at ≥30% capitalized words |
| Long forwarded articles crowded the top 10 | √ length normalization above 300 words |
| Senders exported as `Name [addr]` and Exchange DNs | Parse bracket addresses. Show the display name for X.500 DNs |

## Limitations and future work

These are the issues I'd tackle next, roughly in priority order.

- **Forwarded news and op-eds** still rank high when they are strongly negative and full of legal and crime terms. A "forwarded article" detector (long text, low share of first-person words, a byline or URL) would let the system down-weight them.
- **VADER compound saturates on long texts** (it approaches −1 as negative words add up), which is the sentiment version of the length issue above.
- **Cue lexicon is English and tuned for government and corporate email.** Other domains need their own cues. Moving the cues to a YAML file would let users edit them without changing code.
- **VADER misses sarcasm and domain negatives** ("the motion was denied" scores neutral). The transformer option partly addresses this. A model fine-tuned on labeled escalations would do better.
- **No thread-level reasoning.** An escalation that gets resolved later in the thread still ranks high. Grouping by normalized subject and `In-Reply-To` and down-weighting threads with a later reply from staff would fix that.
- **Coverage gaps in the cue list.** The evaluation's misses were an adoption case and a prison assault report: child welfare and sexual assault vocabulary simply isn't in the list. Easy to add, and I'd validate the additions on a fresh labeled sample.
- **Learning to rank.** With 1,000 or more labels, I'd replace the hand-set weights with logistic regression over per-category cue scores, sentiment, sender type (internal or external) and recency. Its coefficients keep it explainable. Feeding reviewer decisions back into the ranker is the same active-learning loop TAR runs in Relativity, and that's where this should end up.
