"""Sentiment analysis: VADER baseline, optional transformer for comparison.

VADER (Hutto & Gilbert, 2014) is a lexicon + rule model tuned for short,
informal text. It handles negation ("not good"), intensifiers ("very"),
capitalization ("UNACCEPTABLE") and punctuation emphasis ("!!!"), which are
all common in escalation emails. It needs no training data and is fast enough
to score hundreds of thousands of emails on a laptop.

The transformer option (distilbert-base-uncased-finetuned-sst-2-english) is
loaded lazily and only if `transformers` + `torch` are installed.
"""
from __future__ import annotations

from dataclasses import dataclass

from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer

MAX_CHARS = 4000  # long bodies are mostly boilerplate; cap cost and noise


@dataclass
class SentimentResult:
    compound: float          # -1 (very negative) .. +1 (very positive)
    neg: float
    neu: float
    pos: float
    label: str               # negative / neutral / positive
    top_negative_terms: list[str]

    def to_dict(self) -> dict:
        return self.__dict__.copy()


def label_for(compound: float) -> str:
    # Thresholds recommended by the VADER authors.
    if compound <= -0.05:
        return "negative"
    if compound >= 0.05:
        return "positive"
    return "neutral"


class VaderSentiment:
    name = "vader"

    def __init__(self):
        self.analyzer = SentimentIntensityAnalyzer()
        self.lexicon = self.analyzer.lexicon

    def score(self, text: str) -> SentimentResult:
        text = text[:MAX_CHARS]
        s = self.analyzer.polarity_scores(text)
        # Explanation: the lexicon words that pulled the score down.
        words = {w.strip(".,!?;:\"'()").lower() for w in text.split()}
        neg_terms = sorted((w for w in words if self.lexicon.get(w, 0) <= -1.5),
                           key=lambda w: self.lexicon[w])[:6]
        return SentimentResult(s["compound"], s["neg"], s["neu"], s["pos"], label_for(s["compound"]), neg_terms)


class TransformerSentiment:
    name = "transformer"
    MODEL = "distilbert-base-uncased-finetuned-sst-2-english"

    def __init__(self):
        try:
            from transformers import pipeline
        except ImportError as exc:
            raise RuntimeError("Install the optional extras: pip install -r requirements-transformer.txt") from exc
        self.pipe = pipeline("sentiment-analysis", model=self.MODEL, truncation=True)
        self._vader = VaderSentiment()  # reused only for term-level explanations

    def score(self, text: str) -> SentimentResult:
        out = self.pipe(text[:2000])[0]
        p = float(out["score"])
        compound = p if out["label"].upper().startswith("POS") else -p
        # SST-2 is binary; treat low-confidence outputs as neutral.
        compound = 0.0 if abs(compound) < 0.6 else (abs(compound) - 0.6) / 0.4 * (1 if compound > 0 else -1)
        v = self._vader.score(text)
        return SentimentResult(round(compound, 4), max(0.0, -compound), 1 - abs(compound), max(0.0, compound),
                               label_for(compound), v.top_negative_terms)


def get_model(name: str = "vader"):
    if name == "vader":
        return VaderSentiment()
    if name == "transformer":
        return TransformerSentiment()
    raise ValueError(f"unknown sentiment model: {name}")
