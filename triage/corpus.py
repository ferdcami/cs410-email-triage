"""The Corpus ties emails, the BM25 index and precomputed signals together.

Signals are computed once at ingest time and persisted, so ranking and search
at query time are pure arithmetic (milliseconds even for 100k emails).
"""
from __future__ import annotations

import gzip
import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

from . import urgency as urgency_mod
from .index import BM25Index
from .models import Email
from .scorer import DEFAULT_WEIGHTS, Scored, score_doc
from .sentiment import get_model

FORMAT_VERSION = 1


@dataclass
class Corpus:
    emails: list[Email]
    index: BM25Index
    sentiment: list[dict]
    urgency: list[dict]
    meta: dict = field(default_factory=dict)
    weights: dict = field(default_factory=lambda: dict(DEFAULT_WEIGHTS))

    # -- construction --------------------------------------------------------
    @classmethod
    def build(cls, emails: list[Email], sentiment_model: str = "vader",
              progress: Optional[Callable[[int, int], None]] = None) -> "Corpus":
        t0 = time.time()
        model = get_model(sentiment_model)
        index, sent, urg = BM25Index(), [], []
        for i, e in enumerate(emails):
            index.add(e.text_for_index)
            sent.append(model.score(e.text_for_signals).to_dict())
            urg.append(urgency_mod.detect(e.subject, e.clean_body or e.body).to_dict())
            if progress and (i % 250 == 0 or i == len(emails) - 1):
                progress(i + 1, len(emails))
        index.finalize()
        meta = {"format": FORMAT_VERSION, "sentiment_model": model.name, "n_docs": len(emails),
                "n_terms": len(index.postings), "build_seconds": round(time.time() - t0, 2)}
        return cls(emails, index, sent, urg, meta)

    # -- persistence ---------------------------------------------------------
    def save(self, path: str | Path) -> None:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"meta": self.meta, "weights": self.weights, "emails": [e.to_dict() for e in self.emails],
                   "index": self.index.to_dict(), "sentiment": self.sentiment, "urgency": self.urgency}
        with gzip.open(path, "wt", encoding="utf-8") as fh:
            json.dump(payload, fh)

    @classmethod
    def load(cls, path: str | Path) -> "Corpus":
        with gzip.open(path, "rt", encoding="utf-8") as fh:
            d = json.load(fh)
        return cls([Email.from_dict(e) for e in d["emails"]], BM25Index.from_dict(d["index"]),
                   d["sentiment"], d["urgency"], d["meta"], d.get("weights", dict(DEFAULT_WEIGHTS)))

    # -- ranking -------------------------------------------------------------
    def rank(self, query: str | None = None, sentiment: str | None = None, top_k: int | None = None,
             weights: dict | None = None, order: str = "priority") -> list[Scored]:
        """Rank emails.

        query     : free text / keywords; restricts to matching emails and adds relevance.
        sentiment : 'negative' | 'neutral' | 'positive' filter.
        order     : 'priority' (default), 'date' (newest first), 'relevance'.
        """
        w = weights or self.weights
        results: list[Scored] = []
        if query and query.strip():
            hits = self.index.search(query)
            max_s = hits[0].score if hits else 1.0
            for h in hits:
                results.append(score_doc(h.doc_index, self.sentiment[h.doc_index], self.urgency[h.doc_index], w,
                                         relevance=h.score / max_s, bm25_terms=h.term_contributions))
        else:
            for i in range(len(self.emails)):
                results.append(score_doc(i, self.sentiment[i], self.urgency[i], w))
        if sentiment:
            results = [r for r in results if self.sentiment[r.doc_index]["label"] == sentiment]
        if order == "date":
            results.sort(key=lambda r: (self.emails[r.doc_index].date is not None,
                                        self.emails[r.doc_index].date or 0), reverse=True)
        elif order == "relevance" and query:
            results.sort(key=lambda r: r.raw.get("relevance", 0), reverse=True)
        else:
            results.sort(key=lambda r: r.priority, reverse=True)
        return results[:top_k] if top_k else results

    def by_id(self, doc_id: str) -> Optional[int]:
        if getattr(self, "_ids", None) is None or len(self._ids) != len(self.emails):
            self._ids = {e.doc_id: i for i, e in enumerate(self.emails)}
        return self._ids.get(doc_id)

    def stats(self) -> dict:
        labels = [s["label"] for s in self.sentiment]
        dates = [e.date for e in self.emails if e.date]
        return {**self.meta,
                "sentiment": {l: labels.count(l) for l in ("negative", "neutral", "positive")},
                "with_urgency_cues": sum(1 for u in self.urgency if u["cues"]),
                "date_range": [min(dates).isoformat(), max(dates).isoformat()] if dates else None}
