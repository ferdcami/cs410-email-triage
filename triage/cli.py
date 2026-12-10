"""Command-line interface.

    triage ingest PATH [--out .triage/corpus.json.gz] [--sentiment vader|transformer]
    triage stats
    triage rank [--top 20] [--sentiment negative] [--order priority|date]
    triage search "query" [--top 10] [--sentiment negative]
    triage explain DOC_ID
    triage pool [--size 200] [--out labels/labels.csv]
    triage evaluate --labels labels/labels.csv [--out results/]
    triage tune --labels labels/labels.csv
    triage serve [--port 5000]
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

DEFAULT_CORPUS = os.environ.get("TRIAGE_CORPUS", ".triage/corpus.json.gz")


def _load(args):
    from .corpus import Corpus
    p = Path(args.corpus)
    if not p.exists():
        sys.exit(f"No corpus at {p}. Run `triage ingest <path>` first.")
    return Corpus.load(p)


def _print_results(corpus, results, explain=False):
    from .scorer import explain_text
    if not results:
        print("No matching emails.")
        return
    print(f"{'#':>3}  {'priority':>8}  {'sent':>6}  {'urg':>5}  {'date':<10}  {'doc_id':<16}  subject")
    for i, r in enumerate(results, 1):
        e = corpus.emails[r.doc_index]
        s = corpus.sentiment[r.doc_index]["compound"]
        u = corpus.urgency[r.doc_index]["score"]
        d = e.date.strftime("%Y-%m-%d") if e.date else "-"
        print(f"{i:>3}  {r.priority:8.3f}  {s:+6.2f}  {u:5.2f}  {d:<10}  {e.doc_id[:16]:<16}  {e.subject[:70]}")
        if explain:
            print("     " + explain_text(r).replace("\n", "\n     "))


def cmd_ingest(args):
    from .corpus import Corpus
    from .loaders import load_path
    fmap = dict(kv.split("=", 1) for kv in (args.field_map or []))
    print(f"Loading emails from {args.path} ...")
    emails = load_path(args.path, fmap or None, limit=args.limit)
    if not emails:
        sys.exit("No emails found. Supported: Relativity .dat export, .eml, .mbox, maildir, header-block .txt")
    print(f"Parsed {len(emails)} emails. Indexing and scoring with {args.sentiment} ...")
    corpus = Corpus.build(emails, args.sentiment,
                          progress=lambda i, n: print(f"\r  {i}/{n}", end="", flush=True))
    print()
    corpus.save(args.corpus)
    print(json.dumps(corpus.stats(), indent=2))
    print(f"Saved to {args.corpus}")


def cmd_stats(args):
    print(json.dumps(_load(args).stats(), indent=2))


def cmd_rank(args):
    c = _load(args)
    _print_results(c, c.rank(sentiment=args.sentiment, top_k=args.top, order=args.order), args.explain)


def cmd_search(args):
    c = _load(args)
    _print_results(c, c.rank(query=args.query, sentiment=args.sentiment, top_k=args.top, order=args.order),
                   args.explain)


def cmd_explain(args):
    from .scorer import explain_text, score_doc
    c = _load(args)
    i = c.by_id(args.doc_id)
    if i is None:
        sys.exit(f"doc_id {args.doc_id} not found")
    e = c.emails[i]
    s = score_doc(i, c.sentiment[i], c.urgency[i], c.weights)
    print(f"From: {e.sender}\nTo: {', '.join(e.recipients)}\nDate: {e.date}\nSubject: {e.subject}\n")
    print(e.clean_body[:1500])
    print("\n--- score ---")
    print(explain_text(s))


def cmd_pool(args):
    from .evaluate import make_pool, read_labels, write_labels
    c = _load(args)
    out = Path(args.out)
    existing = read_labels(out) if out.exists() else {}
    pool = make_pool(c, args.size, args.seed)
    write_labels(out, existing, pool)
    print(f"Wrote {len(pool)} doc_ids to {out}. Label them in the web UI (`triage serve`, then /label) "
          f"or by filling the label column with 1 (high) / 0 (low).")


def cmd_evaluate(args):
    from .evaluate import evaluate, format_report, read_labels
    c = _load(args)
    res = evaluate(c, read_labels(args.labels))
    report = format_report(res)
    print(report)
    if args.out:
        out = Path(args.out)
        out.mkdir(parents=True, exist_ok=True)
        (out / "evaluation.json").write_text(json.dumps(res, indent=2))
        (out / "evaluation.md").write_text(report + "\n")
        print(f"\nSaved {out/'evaluation.json'} and {out/'evaluation.md'}")


def cmd_tune(args):
    from .evaluate import read_labels, tune_weights
    c = _load(args)
    res = tune_weights(c, read_labels(args.labels), args.metric)
    print(f"{args.metric} by sentiment weight (urgency = 1 - w):")
    for w, m in res["grid"]:
        print(f"  w_sent={w:.1f}  {m:.4f}  " + "#" * int(m * 40))
    print(f"best: {res['best_weights']} -> {res['best_score']:.4f}")
    if args.apply:
        c.weights.update(res["best_weights"])
        c.save(args.corpus)
        print("Applied to corpus.")


def cmd_serve(args):
    from .web.app import create_app
    app = create_app(args.corpus, args.labels)
    print(f"Open http://127.0.0.1:{args.port}")
    app.run(host=args.host, port=args.port, debug=False)


def main(argv=None):
    p = argparse.ArgumentParser(prog="triage", description="Email risk and sentiment triage")
    p.add_argument("--corpus", default=DEFAULT_CORPUS, help=f"corpus file (default {DEFAULT_CORPUS})")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("ingest", help="parse, index and score a collection")
    s.add_argument("path")
    s.add_argument("--sentiment", default="vader", choices=["vader", "transformer"])
    s.add_argument("--limit", type=int)
    s.add_argument("--field-map", nargs="*", metavar="FIELD=COLUMN",
                   help="override .dat column mapping, e.g. doc_id=BegBates date='Date Sent'")
    s.set_defaults(func=cmd_ingest)

    sub.add_parser("stats", help="corpus summary").set_defaults(func=cmd_stats)

    for name, fn in (("rank", cmd_rank), ("search", cmd_search)):
        s = sub.add_parser(name, help=f"{name} emails by priority")
        if name == "search":
            s.add_argument("query")
        s.add_argument("--top", type=int, default=20)
        s.add_argument("--sentiment", choices=["negative", "neutral", "positive"])
        s.add_argument("--order", default="priority", choices=["priority", "date", "relevance"])
        s.add_argument("--explain", action="store_true")
        s.set_defaults(func=fn)

    s = sub.add_parser("explain", help="show one email and its score breakdown")
    s.add_argument("doc_id")
    s.set_defaults(func=cmd_explain)

    s = sub.add_parser("pool", help="create a judgment pool to label")
    s.add_argument("--size", type=int, default=200)
    s.add_argument("--seed", type=int, default=42)
    s.add_argument("--out", default="labels/labels.csv")
    s.set_defaults(func=cmd_pool)

    s = sub.add_parser("evaluate", help="compare triage vs baselines on labels")
    s.add_argument("--labels", default="labels/labels.csv")
    s.add_argument("--out", default="results")
    s.set_defaults(func=cmd_evaluate)

    s = sub.add_parser("tune", help="grid-search sentiment/urgency weights")
    s.add_argument("--labels", default="labels/labels.csv")
    s.add_argument("--metric", default="nDCG@10")
    s.add_argument("--apply", action="store_true")
    s.set_defaults(func=cmd_tune)

    s = sub.add_parser("serve", help="run the web UI")
    s.add_argument("--port", type=int, default=5000)
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--labels", default="labels/labels.csv")
    s.set_defaults(func=cmd_serve)

    args = p.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
