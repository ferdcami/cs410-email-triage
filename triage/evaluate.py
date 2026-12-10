"""Evaluation: relevance labels, pooling, ranking metrics and baselines.

Protocol
--------
1. Build a judgment pool (`make_pool`): half drawn at random from the corpus,
   half from the union of the top-ranked emails of each system under test
   (TREC-style pooling). Random draws keep the estimate honest; pooled draws
   make sure enough high-priority emails are judged for P@10 to be meaningful.
2. A human labels each pooled email as high (1) or low (0) priority, blind
   to the system's score (the labeling UI never shows scores).
3. Every system ranks the same labeled pool ("condensed list" evaluation),
   so systems are compared on identical judgments.

Systems compared: date-ordered (newest first; the default inbox order),
random, sentiment-only, urgency-only, and the combined triage score.

Metrics: P@k, Recall@k, nDCG@k (binary gains, log2 discount), Average
Precision, plus a paired bootstrap 95% CI on the nDCG@10 gain over the date
baseline.
"""
from __future__ import annotations

import csv
import math
import random
from pathlib import Path

from .corpus import Corpus

# -- metrics -------------------------------------------------------------------


def precision_at(rels: list[int], k: int) -> float:
    k = min(k, len(rels))
    return sum(rels[:k]) / k if k else 0.0


def recall_at(rels: list[int], k: int) -> float:
    total = sum(rels)
    return sum(rels[:k]) / total if total else 0.0


def dcg_at(rels: list[int], k: int) -> float:
    return sum(r / math.log2(i + 2) for i, r in enumerate(rels[:k]))


def ndcg_at(rels: list[int], k: int) -> float:
    ideal = dcg_at(sorted(rels, reverse=True), k)
    return dcg_at(rels, k) / ideal if ideal else 0.0


def average_precision(rels: list[int]) -> float:
    hits, total = 0, 0.0
    for i, r in enumerate(rels):
        if r:
            hits += 1
            total += hits / (i + 1)
    return total / hits if hits else 0.0


def all_metrics(rels: list[int]) -> dict[str, float]:
    return {"P@10": precision_at(rels, 10), "P@20": precision_at(rels, 20),
            "Recall@10": recall_at(rels, 10), "Recall@50": recall_at(rels, 50),
            "nDCG@10": ndcg_at(rels, 10), "nDCG@50": ndcg_at(rels, 50), "AP": average_precision(rels)}

# -- labels --------------------------------------------------------------------


def read_labels(path: str | Path) -> dict[str, int]:
    labels = {}
    with open(path, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            if row.get("label", "").strip() in ("0", "1"):
                labels[row["doc_id"]] = int(row["label"])
    return labels


def write_labels(path: str | Path, labels: dict[str, int], pool: list[str] | None = None) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    order = pool or list(labels)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["doc_id", "label"])
        for d in order:
            w.writerow([d, labels.get(d, "")])

# -- systems -------------------------------------------------------------------

SYSTEMS = {
    "date_baseline": None,
    "random": None,
    "sentiment_only": {"sentiment": 1.0, "urgency": 0.0},
    "urgency_only": {"sentiment": 0.0, "urgency": 1.0},
    "triage_combined": None,   # filled with the corpus' weights
}


def rank_ids(corpus: Corpus, system: str, restrict: set[str] | None = None, seed: int = 0) -> list[str]:
    if system == "date_baseline":
        ranked = corpus.rank(order="date")
    elif system == "random":
        ids = [e.doc_id for e in corpus.emails if not restrict or e.doc_id in restrict]
        random.Random(seed).shuffle(ids)
        return ids
    else:
        w = SYSTEMS[system] or corpus.weights
        ranked = corpus.rank(weights=w)
    ids = [corpus.emails[r.doc_index].doc_id for r in ranked]
    return [d for d in ids if not restrict or d in restrict]


def make_pool(corpus: Corpus, size: int = 200, seed: int = 42, depth: int = 60) -> list[str]:
    rng = random.Random(seed)
    pooled: list[str] = []
    for sys in ("triage_combined", "sentiment_only", "urgency_only"):
        for d in rank_ids(corpus, sys)[:depth]:
            if d not in pooled:
                pooled.append(d)
    n_top = min(size // 2, len(pooled))
    chosen = set(rng.sample(pooled, n_top))
    rest = [e.doc_id for e in corpus.emails if e.doc_id not in chosen]
    chosen.update(rng.sample(rest, min(size - len(chosen), len(rest))))
    out = sorted(chosen)
    rng.shuffle(out)   # labeling order must not leak system rank
    return out


def evaluate(corpus: Corpus, labels: dict[str, int], n_random: int = 50, n_boot: int = 1000,
             seed: int = 7) -> dict:
    judged = {d for d in labels if corpus.by_id(d) is not None}
    if not judged:
        raise ValueError("None of the labeled doc_ids are in this corpus.")
    results: dict[str, dict] = {}
    rel_lists: dict[str, list[int]] = {}
    for sys in SYSTEMS:
        if sys == "random":   # average over many shuffles
            agg: dict[str, float] = {}
            for s in range(n_random):
                m = all_metrics([labels[d] for d in rank_ids(corpus, "random", judged, seed=s)])
                for k, v in m.items():
                    agg[k] = agg.get(k, 0.0) + v / n_random
            results[sys] = agg
            continue
        rels = [labels[d] for d in rank_ids(corpus, sys, judged)]
        rel_lists[sys] = rels
        results[sys] = all_metrics(rels)

    # Paired bootstrap on nDCG@10: resample judged docs, re-rank, compare.
    rng = random.Random(seed)
    combined_order = rank_ids(corpus, "triage_combined", judged)
    date_order = rank_ids(corpus, "date_baseline", judged)
    ids = sorted(judged)   # sorted: set order varies per process (hash seed), which made the CI non-reproducible
    diffs = []
    for _ in range(n_boot):
        sample = [rng.choice(ids) for _ in ids]
        counts: dict[str, int] = {}
        for d in sample:
            counts[d] = counts.get(d, 0) + 1
        expand = lambda order: [labels[d] for d in order for _ in range(counts.get(d, 0))]
        diffs.append(ndcg_at(expand(combined_order), 10) - ndcg_at(expand(date_order), 10))
    diffs.sort()
    ci = (diffs[int(0.025 * n_boot)], diffs[int(0.975 * n_boot) - 1])
    return {"n_judged": len(judged), "n_high": sum(labels[d] for d in judged),
            "weights": corpus.weights, "systems": results,
            "ndcg10_gain_vs_date": {"mean": sum(diffs) / n_boot, "ci95": ci}}


def tune_weights(corpus: Corpus, labels: dict[str, int], metric: str = "nDCG@10", step: float = 0.1) -> dict:
    """Grid search over the sentiment/urgency split. Report it, but beware overfitting
    on a 200-email pool: use it to sanity-check the defaults, not to chase decimals."""
    judged = {d for d in labels if corpus.by_id(d) is not None}
    best, grid = None, []
    n = int(round(1 / step))
    for i in range(n + 1):
        w = {"sentiment": i * step, "urgency": 1 - i * step}
        ids = [corpus.emails[r.doc_index].doc_id for r in corpus.rank(weights=w)]
        rels = [labels[d] for d in ids if d in judged]
        m = all_metrics(rels)[metric]
        grid.append((round(w["sentiment"], 2), round(m, 4)))
        if best is None or m > best[1]:
            best = (w, m)
    return {"metric": metric, "best_weights": best[0], "best_score": best[1], "grid": grid}


def format_report(res: dict) -> str:
    cols = ["P@10", "P@20", "Recall@10", "Recall@50", "nDCG@10", "nDCG@50", "AP"]
    lines = [f"Judged emails: {res['n_judged']}  (high priority: {res['n_high']})", "",
             "| System | " + " | ".join(cols) + " |", "|---" * (len(cols) + 1) + "|"]
    for sys, m in res["systems"].items():
        lines.append(f"| {sys} | " + " | ".join(f"{m[c]:.3f}" for c in cols) + " |")
    g = res["ndcg10_gain_vs_date"]
    lines += ["", f"nDCG@10 gain of triage over date baseline: {g['mean']:+.3f} "
                  f"(95% bootstrap CI {g['ci95'][0]:+.3f} to {g['ci95'][1]:+.3f})"]
    return "\n".join(lines)
