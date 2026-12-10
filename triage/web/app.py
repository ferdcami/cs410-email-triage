"""Flask web UI: search, ranked inbox, score explanations, blind labeling, evaluation."""
from __future__ import annotations

import re
from pathlib import Path

from flask import Flask, abort, redirect, render_template, request, url_for
from markupsafe import Markup, escape

from ..corpus import Corpus
from ..evaluate import evaluate, make_pool, read_labels, write_labels
from ..scorer import score_doc
from ..text import tokenize

PAGE = 50


def highlight(text: str, cue_terms: list[str], query_terms: list[str]) -> Markup:
    """Escape text, then wrap urgency cues and query terms in <mark>."""
    out = str(escape(text))
    spans = []
    for term in sorted(set(cue_terms), key=len, reverse=True):
        if term.strip():
            spans.append((re.escape(str(escape(term))), "cue"))
    for term in sorted(set(query_terms), key=len, reverse=True):
        spans.append((r"\b" + re.escape(term) + r"\w*", "q"))
    for pattern, cls in spans:
        out = re.sub(f"(?i)(?<![\\w>])({pattern})(?![^<]*</mark>)",
                     lambda m: f'<mark class="{cls}">{m.group(1)}</mark>', out)
    return Markup(out)


def create_app(corpus_path: str, labels_path: str = "labels/labels.csv") -> Flask:
    app = Flask(__name__)
    corpus = Corpus.load(corpus_path)
    labels_file = Path(labels_path)
    stats = corpus.stats()

    @app.context_processor
    def inject():
        return {"stats": stats}

    @app.route("/")
    def home():
        q = request.args.get("q", "").strip()
        sentiment = request.args.get("sentiment") or None
        order = request.args.get("order", "priority")
        page = max(1, int(request.args.get("page", 1)))
        results = corpus.rank(query=q or None, sentiment=sentiment, order=order)
        total = len(results)
        rows = []
        for r in results[(page - 1) * PAGE: page * PAGE]:
            e = corpus.emails[r.doc_index]
            rows.append({"r": r, "e": e, "s": corpus.sentiment[r.doc_index], "u": corpus.urgency[r.doc_index]})
        return render_template("index.html", rows=rows, q=q, sentiment=sentiment, order=order, page=page,
                               total=total, pages=(total + PAGE - 1) // PAGE, offset=(page - 1) * PAGE)

    @app.route("/email/<path:doc_id>")
    def email_view(doc_id):
        i = corpus.by_id(doc_id)
        if i is None:
            abort(404)
        q = request.args.get("q", "")
        relevance, terms = None, None
        if q:
            hits = corpus.index.search(q)
            mx = hits[0].score if hits else 1
            for h in hits:
                if h.doc_index == i:
                    relevance, terms = h.score / mx, h.term_contributions
        s = score_doc(i, corpus.sentiment[i], corpus.urgency[i], corpus.weights, relevance, terms)
        e = corpus.emails[i]
        cue_terms = [m for c in corpus.urgency[i]["cues"] for m in c["matches"] if m != "!!"]
        cue_terms += corpus.sentiment[i].get("top_negative_terms", [])
        qterms = [t for t in re.findall(r"[a-z0-9]+", q.lower()) if t in set(tokenize(q, stem=False))]
        body = highlight(e.clean_body, cue_terms, qterms)
        quoted = e.body[len(e.clean_body):].strip() if e.body.startswith(e.clean_body) else ""
        return render_template("email.html", e=e, s=s, body=body, quoted=quoted, q=q,
                               sent=corpus.sentiment[i], urg=corpus.urgency[i])

    # -- blind labeling --------------------------------------------------------
    def _labels():
        if not labels_file.exists():
            pool = make_pool(corpus, 200)
            write_labels(labels_file, {}, pool)
        import csv
        with open(labels_file, newline="", encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh))
        return [r["doc_id"] for r in rows], {r["doc_id"]: int(r["label"]) for r in rows if r["label"] in ("0", "1")}

    @app.route("/label", methods=["GET", "POST"])
    def label():
        pool, done = _labels()
        if request.method == "POST":
            d, v = request.form["doc_id"], request.form["label"]
            if v == "undo":
                done.pop(request.form.get("prev", ""), None)
            elif v in ("0", "1"):
                done[d] = int(v)
            write_labels(labels_file, done, pool)
            return redirect(url_for("label", prev=d if v in ("0", "1") else ""))
        todo = [d for d in pool if d not in done and corpus.by_id(d) is not None]
        if not todo:
            return render_template("label.html", e=None, n_done=len(done), n_total=len(pool))
        e = corpus.emails[corpus.by_id(todo[0])]
        return render_template("label.html", e=e, n_done=len(done), n_total=len(pool),
                               prev=request.args.get("prev", ""), n_high=sum(done.values()))

    @app.route("/evaluate")
    def evaluate_view():
        if not labels_file.exists():
            return render_template("evaluate.html", res=None, msg="No labels yet. Start at Label.")
        labels = read_labels(labels_file)
        if len(labels) < 20 or sum(labels.values()) == 0:
            return render_template("evaluate.html", res=None,
                                   msg=f"{len(labels)} emails labeled ({sum(labels.values())} high). "
                                       "Label at least 20, including some high-priority ones.")
        return render_template("evaluate.html", res=evaluate(corpus, labels, n_boot=1000), msg=None)

    return app
