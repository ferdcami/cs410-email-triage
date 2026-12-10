# Software Usage Tutorial

**Video:** _add the Illinois Media Space link here after uploading_

About 8–10 minutes: a screen recording of a terminal and a browser, with narration.

---

## Script

### 1. The problem (0:00–0:45)
**Screen:** the README on GitHub.

> "I'm Ferdinand Cami, and this is my CS 410 project: an email risk and sentiment triage system.
>
> I've spent about twenty years in eDiscovery and hosted review, and one problem never goes away. Email collections are too big to read in order. The messages that matter, like escalations, complaints, deadlines and legal exposure, get buried in routine traffic. So I built a tool that ranks a collection so those come first, and shows exactly why each one ranked where it did. If reviewers can't see the reason, they won't trust the ranking."

### 2. Install (0:45–1:30)
**Screen:** terminal.

```bash
git clone https://github.com/ferdcami/cs410-email-triage.git
cd cs410-email-triage
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt && pip install -e .
pytest -q
```

> "It's plain Python with two dependencies, VADER and Flask. There are 22 tests covering parsing, BM25, the scoring signals, the metrics, the CLI and the web app."

### 3. Ingest (1:30–2:45)
```bash
python scripts/make_sample.py && triage ingest data/sample
triage ingest data/jeb_bush
triage stats
```

> "For the real test I used the Jeb Bush public email records, exported straight out of Relativity: the .dat load file and the extracted text. The tool reads that natively, along with .eml, mbox and the Enron format.
>
> Two things matter at ingest. First, it strips quoted replies, so a short 'thanks, done' isn't scored on the angry thread underneath it. Second, it strips disclaimers. Every email from the governor's office ends with Florida's public-records notice, which mentions 'public records' and 'media'. Left in, that flagged almost every outgoing email as a press risk. You only catch that kind of thing by looking at real data.
>
> The real emails aren't in GitHub. The public release includes citizens' personal information, so the repo ships a synthetic sample instead."

### 4. Priority queue (2:45–3:45)
```bash
triage rank --top 10
triage rank --top 3 --explain
```

> "With no query, priority is 0.4 times negativity plus 0.6 times urgency. Negativity comes from VADER. Urgency comes from weighted cues: deadlines, escalation language, legal, regulatory and press risk, and emphasis like repeated exclamation points. Think of it as a transparent search-term list, the kind reviewers already know how to audit. With --explain you see each signal's contribution and the exact phrases that fired."

### 5. Search (3:45–4:45)
```bash
triage search "complaint about benefits still not paid" --top 5 --explain
triage search '"public records request"' --sentiment negative
```

> "Search runs on an inverted index with BM25 that I built from scratch. It takes keywords, plain-English questions or exact phrases. When you search, relevance becomes a third signal, so you get results that match the query and still come back in priority order."

### 6. Web UI (4:45–6:45)
```bash
triage serve
```
**Screen:** browser at http://127.0.0.1:5000.

1. **Inbox:** "This is the ranked queue. The bar shows the score breakdown: orange is sentiment, blue is urgency, green is relevance. The tags tell you why at a glance."
2. Filter to **Negative**, then sort by **newest** and back to **priority**: "This is the difference between working the queue by date and working it by risk."
3. Run a search.
4. **Open an email:** "The phrases that fired are highlighted in the text. The panel shows each signal's raw value and weighted contribution, and they add up exactly to the score. Earlier messages in the thread are collapsed and not scored."

### 7. Results (6:45–8:30)
**Screen:** `/label`, then the terminal.

> "To test it, I labeled 200 emails as high or low priority, with the scores hidden so I couldn't be swayed by them. Half were random and half came from the top of each ranking, which is standard TREC pooling."

```bash
triage evaluate
```

> "Every system ranks the same 200 emails. Triage puts 8 important emails in the top 10. Newest-first, which is how most queues actually get worked, puts 1. nDCG@10 goes from 0.07 to 0.85, and the confidence interval is well above zero. Newest-first was actually worse than random, because recency says nothing about importance."

> "The more useful finding was in the breakdown. The urgency and risk cues carry almost all the signal: 45 of the 48 important emails fired at least one. Sentiment on its own was close to random, because 17 of the 48 important emails were *polite*: people courteously asking for help with a benefits claim or a family member's case. Anyone who has run an escalation queue knows the quiet ones can be the serious ones. So tone is a tiebreaker, not the main signal. And I kept the default weights rather than tuning them on my test labels, because the curve was flat anyway."

> "Where it misses: most false positives are forwarded news articles full of legal and crime vocabulary. The real misses were an adoption case and a prison assault report, which the cue list simply has no words for. Those are the first two fixes I'd make."

### 8. Wrap-up (8:30–9:15)
> "To sum up: it reads Relativity exports and standard email formats, searches with BM25, and ranks on an explainable mix of urgency, sentiment and relevance, with an evaluation workflow built in. The next step is the same active-learning loop TAR uses: take reviewer decisions and train a ranker from them, while keeping it explainable. The code and docs are on GitHub. Thanks."

---

## Recording checklist
- [ ] Terminal font at 16 pt or larger. Browser zoom at 110–125%.
- [ ] Run `triage ingest` before you hit record. Show the command, cut the wait.
- [ ] Don't open Bush emails on camera that show personal details. Use the synthetic sample for close-ups.
- [ ] Upload to https://mediaspace.illinois.edu, set it to unlisted or the course channel, and paste the link here and into TextData.
