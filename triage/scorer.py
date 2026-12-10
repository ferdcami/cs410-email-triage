"""Combine sentiment, urgency and query relevance into one explainable priority score.

    priority = w_sent * negativity + w_urg * urgency [+ w_rel * relevance]

  negativity = max(0, -VADER compound)          in 0..1
  urgency    = squashed weighted cue score      in 0..1
  relevance  = BM25 / max BM25 in result set    in 0..1  (only when a query is issued)

Weights are renormalized to sum to 1 so scores are comparable across modes.
A linear model was chosen deliberately: every point of the score can be traced
to a named signal, which is what makes the explanation trustworthy to a
reviewer. Weights can be tuned on labeled data with `triage tune`.
"""
from __future__ import annotations

from dataclasses import dataclass, field

DEFAULT_WEIGHTS = {"sentiment": 0.4, "urgency": 0.6, "relevance": 0.35}


@dataclass
class Scored:
    doc_index: int
    priority: float
    components: dict[str, float]          # signal -> weighted contribution
    raw: dict[str, float]                 # signal -> unweighted value
    explanation: dict = field(default_factory=dict)


def normalized_weights(weights: dict[str, float], with_query: bool) -> dict[str, float]:
    keys = ["sentiment", "urgency"] + (["relevance"] if with_query else [])
    total = sum(weights.get(k, 0.0) for k in keys) or 1.0
    return {k: weights.get(k, 0.0) / total for k in keys}


def score_doc(doc_index: int, sentiment: dict, urgency: dict, weights: dict[str, float],
              relevance: float | None = None, bm25_terms: dict[str, float] | None = None) -> Scored:
    with_query = relevance is not None
    w = normalized_weights(weights, with_query)
    raw = {"sentiment": max(0.0, -sentiment["compound"]), "urgency": urgency["score"]}
    if with_query:
        raw["relevance"] = relevance
    comps = {k: w[k] * raw[k] for k in w}
    priority = sum(comps.values())
    explanation = {
        "sentiment": {"compound": sentiment["compound"], "label": sentiment["label"],
                      "negative_terms": sentiment.get("top_negative_terms", [])},
        "urgency": {"score": urgency["score"],
                    "cues": [{"name": c["name"], "category": c["category"], "matches": c["matches"],
                              "contribution": c["contribution"]} for c in urgency["cues"][:8]]},
    }
    if with_query:
        explanation["relevance"] = {"score": relevance,
                                    "terms": {t: round(s, 3) for t, s in sorted((bm25_terms or {}).items(),
                                                                                 key=lambda x: -x[1])}}
    return Scored(doc_index, round(priority, 4), {k: round(v, 4) for k, v in comps.items()},
                  {k: round(v, 4) for k, v in raw.items()}, explanation)


def explain_text(s: Scored) -> str:
    """Plain-English explanation for CLI output."""
    lines = [f"priority {s.priority:.3f} = " + " + ".join(f"{k} {v:.3f}" for k, v in s.components.items())]
    se = s.explanation["sentiment"]
    neg = f"; negative words: {', '.join(se['negative_terms'])}" if se["negative_terms"] else ""
    lines.append(f"  sentiment: {se['label']} (compound {se['compound']:+.3f}){neg}")
    cues = s.explanation["urgency"]["cues"]
    if cues:
        lines.append(f"  urgency {s.explanation['urgency']['score']:.3f}: " +
                     "; ".join(f"{c['category']}:{c['name']} {c['matches'][:2]}" for c in cues[:5]))
    else:
        lines.append("  urgency 0.000: no cues")
    if "relevance" in s.explanation:
        r = s.explanation["relevance"]
        lines.append(f"  relevance {r['score']:.3f}: " + ", ".join(f"{t} {v}" for t, v in list(r["terms"].items())[:5]))
    return "\n".join(lines)
