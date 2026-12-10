"""Inverted index with Okapi BM25 ranking, implemented from scratch.

Postings: term -> {doc_index: term_frequency}. Document lengths and the
average length are stored for BM25 length normalization.

    score(D, Q) = sum_{t in Q} IDF(t) * tf(t,D) * (k1 + 1)
                                 / (tf(t,D) + k1 * (1 - b + b * |D| / avgdl))
    IDF(t) = ln(1 + (N - df + 0.5) / (df + 0.5))         (Lucene's non-negative form)

Natural-language queries go through the same tokenizer as documents, so
"who is upset about the missed deadline" reduces to {upset, miss, deadline}.
Quoted phrases ("public records") are matched as an additional filter and
boost on top of BM25.
"""
from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field

from .text import tokenize

PHRASE_RE = re.compile(r'"([^"]+)"')


@dataclass
class SearchHit:
    doc_index: int
    score: float
    term_contributions: dict[str, float] = field(default_factory=dict)


class BM25Index:
    def __init__(self, k1: float = 1.2, b: float = 0.75):
        self.k1, self.b = k1, b
        self.postings: dict[str, dict[int, int]] = defaultdict(dict)
        self.doc_len: list[int] = []
        self.raw_text: list[str] = []
        self.avgdl = 0.0

    # -- building ------------------------------------------------------------
    def add(self, text: str) -> int:
        idx = len(self.doc_len)
        counts = Counter(tokenize(text))
        for term, tf in counts.items():
            self.postings[term][idx] = tf
        self.doc_len.append(sum(counts.values()))
        self.raw_text.append(text.lower())
        return idx

    def finalize(self) -> None:
        self.avgdl = (sum(self.doc_len) / len(self.doc_len)) if self.doc_len else 0.0
        self.postings = dict(self.postings)

    @property
    def n_docs(self) -> int:
        return len(self.doc_len)

    def idf(self, term: str) -> float:
        df = len(self.postings.get(term, {}))
        return math.log(1 + (self.n_docs - df + 0.5) / (df + 0.5))

    # -- querying ------------------------------------------------------------
    def search(self, query: str, top_k: int | None = None) -> list[SearchHit]:
        phrases = [p.lower() for p in PHRASE_RE.findall(query)]
        terms = tokenize(PHRASE_RE.sub(" ", query) + " " + " ".join(phrases))
        if not terms:
            return []
        q_counts = Counter(terms)
        scores: dict[int, float] = defaultdict(float)
        contrib: dict[int, dict[str, float]] = defaultdict(dict)
        for term, qtf in q_counts.items():
            plist = self.postings.get(term)
            if not plist:
                continue
            idf = self.idf(term)
            for d, tf in plist.items():
                norm = self.k1 * (1 - self.b + self.b * self.doc_len[d] / (self.avgdl or 1))
                s = idf * tf * (self.k1 + 1) / (tf + norm) * qtf
                scores[d] += s
                contrib[d][term] = contrib[d].get(term, 0.0) + s
        if phrases:  # require phrase matches and give them a boost
            kept = {}
            for d, s in scores.items():
                hits = sum(1 for p in phrases if p in self.raw_text[d])
                if hits == len(phrases):
                    kept[d] = s * (1 + 0.5 * hits)
            scores = kept
        hits = [SearchHit(d, s, contrib[d]) for d, s in scores.items()]
        hits.sort(key=lambda h: h.score, reverse=True)
        return hits[:top_k] if top_k else hits

    # -- persistence ---------------------------------------------------------
    def to_dict(self) -> dict:
        return {"k1": self.k1, "b": self.b, "doc_len": self.doc_len, "avgdl": self.avgdl,
                "postings": {t: {str(d): tf for d, tf in p.items()} for t, p in self.postings.items()},
                "raw_text": self.raw_text}

    @classmethod
    def from_dict(cls, d: dict) -> "BM25Index":
        idx = cls(d["k1"], d["b"])
        idx.doc_len, idx.avgdl, idx.raw_text = d["doc_len"], d["avgdl"], d["raw_text"]
        idx.postings = {t: {int(k): v for k, v in p.items()} for t, p in d["postings"].items()}
        return idx
