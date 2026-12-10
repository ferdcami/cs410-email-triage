# Software Usage Tutorial

**Video:** _add the Illinois Media Space link here after uploading_

Target length: 8–10 minutes. Record a screen capture (Zoom local recording, OBS, or the Media Space / Kaltura CaptureSpace recorder) showing a terminal and a browser, with narration.

---

## Script

### 1. Problem (0:00–0:45)
**Screen:** README on GitHub.

> "I'm Ferdinand Cami, and this is my CS 410 project: an email risk and sentiment triage system. In legal, compliance and operations work, inboxes and email collections are too big to read in order. Escalations, complaints, deadlines and legal risk get buried in routine traffic. This tool ranks a collection so the emails that need attention come first, and it shows exactly why each one ranked where it did."

### 2. Install (0:45–1:45)
**Screen:** terminal.

```bash
git clone https://github.com/<account>/cs410-email-triage.git
cd cs410-email-triage
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt && pip install -e .
pytest -q
```

> "It's plain Python with two dependencies, VADER and Flask. The test suite has 20 tests covering parsing, BM25, the signals, ranking, the evaluation metrics, the CLI and the web app."

### 3. Ingest (1:45–2:45)
```bash
python scripts/make_sample.py && triage ingest data/sample
triage ingest data/jeb_bush        # the real collection, not in the repo
triage stats
```

> "Ingestion reads a Relativity export directly: the .dat load file plus extracted text. It also reads .eml, mbox and the Enron maildir format. For each email it parses sender, recipients, subject, date and body. Then it does something that matters for email: it strips quoted replies, so a short 'thanks, done' reply isn't scored as angry because of the thread underneath it. It builds the BM25 index and scores every email once, so queries later are instant."

> "The repo ships a synthetic sample. The real Jeb Bush records aren't in GitHub because the public release contains citizens' personal information."

### 4. Priority queue from the CLI (2:45–3:45)
```bash
triage rank --top 10
triage rank --top 3 --explain
```

> "With no query, priority is 0.4 times negativity plus 0.6 times urgency. Negativity comes from VADER. Urgency comes from 27 weighted cues in categories like deadline, escalation, legal and press risk, plus emphasis like repeated exclamation points. With --explain you see each signal's contribution and the exact phrases that fired."

### 5. Search (3:45–4:45)
```bash
triage search "complaint about benefits still not paid" --top 5 --explain
triage search '"public records request"' --sentiment negative
```

> "Search uses an inverted index with Okapi BM25 that I wrote from scratch. It accepts keywords, natural-language questions and quoted phrases. When you search, relevance becomes a third signal, so the results are relevant and also ordered by urgency. The explanation shows the BM25 score for each query term."

### 6. Web UI (4:45–7:00)
```bash
triage serve
```
**Screen:** browser at http://127.0.0.1:5000.

1. **Inbox:** "Ranked queue. The bar is the score split: orange is sentiment, blue is urgency, green is relevance. The tags on the right say why at a glance."
2. Pick **Negative** in the filter, then sort by **newest** and back to **priority**: "Here's the difference between date order and triage order."
3. Type a search and press Go.
4. **Open an email:** "Cue phrases are highlighted in the text. The panel shows each signal's raw value and weighted contribution, and they add up exactly to the priority. Every cue is listed with its points. Quoted earlier messages are collapsed and not scored."

### 7. Evaluation (7:00–8:30)
**Screen:** `/label`, then terminal.

> "For evaluation I labeled 200 emails as high or low priority. The pool is half random and half from each system's top results, TREC-style. The labeling screen hides the scores so I couldn't be biased by them. H and L to label."

```bash
triage evaluate
```

> "Every system ranks the same judged set. In the top 10, the triage score puts 8 emails that need attention, against 1 for newest-first order. nDCG@10 goes from 0.07 to 0.85, with a bootstrap confidence interval well above zero. Newest-first was actually worse than random, because recency says nothing about importance."

> "The ablation was the interesting part. Urgency and risk cues carry almost all the signal: 45 of the 48 high-priority emails triggered at least one. Sentiment alone was close to random, because 17 of the 48 important emails were *polite*: people courteously asking for help with a child's case or a benefits claim. So negativity is a tiebreaker, not the main signal. I kept the default weights instead of tuning them on the test labels, because the tuning curve was flat anyway."

> "Most false positives are forwarded news articles full of legal and crime vocabulary. The misses were an adoption case and a prison assault report, which the cue lexicon has no words for. Those are the next two things I'd fix."

### 8. Wrap-up (8:30–9:15)
> "To recap: it reads Relativity exports and standard email formats, searches with BM25, and ranks by an explainable mix of sentiment, urgency and relevance, with an evaluation workflow built in. Next steps would be thread-level reasoning and a learned ranker trained from reviewer decisions, the same active-learning loop TAR uses. The code and documentation are on GitHub. Thanks."

---

## Recording checklist
- [ ] Terminal font at 16 pt or larger. Browser zoom at 110–125%.
- [ ] Run `triage ingest` before recording, so you aren't waiting on screen. Show the command, but cut the wait.
- [ ] Avoid opening Jeb Bush emails on camera that show personal details (SSNs, home addresses, medical or benefits information). The synthetic sample is fine for the close-ups.
- [ ] Upload to https://mediaspace.illinois.edu, set it to unlisted or the course channel, and copy the link into this file and into TextData.
