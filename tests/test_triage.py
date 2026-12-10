"""Unit and end-to-end tests. Run: pytest -q"""
from __future__ import annotations

import subprocess
import sys
from datetime import datetime
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "data" / "sample"
sys.path.insert(0, str(ROOT))

from triage import urgency  # noqa: E402
from triage.corpus import Corpus  # noqa: E402
from triage.evaluate import (average_precision, evaluate, make_pool, ndcg_at, precision_at,  # noqa: E402
                             read_labels, recall_at)
from triage.index import BM25Index  # noqa: E402
from triage.loaders import load_path, parse_date, parse_header_text, split_addresses  # noqa: E402
from triage.models import Email  # noqa: E402
from triage.sentiment import VaderSentiment  # noqa: E402
from triage.text import light_stem, strip_quoted, tokenize  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def sample_data():
    if not (SAMPLE / "export.dat").exists():
        subprocess.run([sys.executable, str(ROOT / "scripts" / "make_sample.py")], check=True)


@pytest.fixture(scope="session")
def corpus():
    return Corpus.build(load_path(SAMPLE))


# -- text ----------------------------------------------------------------------

def test_tokenize_and_stem():
    assert tokenize("The DEADLINES were missed!") == ["deadline", "miss"]
    assert light_stem("stopped") == "stop"
    assert light_stem("status") == "status"


def test_strip_quoted_keeps_only_newest_message():
    body = "Please call me today.\n\n-----Original Message-----\nFrom: a@b.org\nThanks, great work!"
    assert strip_quoted(body) == "Please call me today."
    assert strip_quoted("> only quoted text here and nothing else") .startswith(">")  # falls back


# -- loaders -------------------------------------------------------------------

def test_parse_date_formats():
    assert parse_date("01/05/2004 08:15 AM") == datetime(2004, 1, 5, 8, 15)
    assert parse_date("Mon, 5 Jan 2004 08:15:00 -0500") == datetime(2004, 1, 5, 8, 15)
    assert parse_date("10/23/2004 05:01 PM") == datetime(2004, 10, 23, 17, 1)   # PM must survive
    assert parse_date("10/23/2004 05:01 PM EST") == datetime(2004, 10, 23, 17, 1)
    assert parse_date("garbage") is None


def test_split_addresses_handles_semicolons():
    assert split_addresses("Jane Doe <jane@x.org>; bob@y.org") == ["Jane Doe <jane@x.org>", "bob@y.org"]
    # Relativity / Outlook export style, Exchange DNs reduced to the display name
    assert split_addresses("Ann Lee [ann@x.org]; Jeb Bush [/O=ORG/CN=JEB]") == ["Ann Lee <ann@x.org>", "Jeb Bush"]


def test_disclaimer_is_not_scored():
    body = ("Thanks, will do.\n\n*************\nPlease note: Florida has a very broad public records law.\n"
            "Most written communications ... available to the public and media upon request. Your e-mail "
            "communications may therefore be subject to public disclosure.")
    assert strip_quoted(body) == "Thanks, will do."
    assert urgency.detect("Re: hi", strip_quoted(body)).score == 0.0


def test_header_block_text():
    e = parse_header_text("From: a@x.org\nTo: b@x.org\nSent: 01/02/2003 10:00 AM\nSubject: Hi\n\nBody text here.",
                          "D1", "t")
    assert (e.sender, e.subject, e.recipients, e.date.year) == ("a@x.org", "Hi", ["b@x.org"], 2003)
    assert e.body.strip() == "Body text here."


def test_dat_and_eml_loaders_agree():
    dat = {e.doc_id: e for e in load_path(SAMPLE / "export.dat")}
    eml = {e.doc_id: e for e in load_path(SAMPLE / "eml")}
    assert len(dat) == len(eml) > 40
    for doc_id, e in dat.items():
        assert e.subject == eml[doc_id].subject
        assert e.date == eml[doc_id].date
        assert e.clean_body.strip() == eml[doc_id].clean_body.strip()


# -- index ---------------------------------------------------------------------

def test_bm25_ranks_matching_doc_first():
    idx = BM25Index()
    for t in ["the cat sat", "subpoena served for records", "lunch on friday", "records of the lunch"]:
        idx.add(t)
    idx.finalize()
    hits = idx.search("subpoena records")
    assert hits[0].doc_index == 1
    assert set(hits[0].term_contributions) == {"subpoena", "record"}
    assert idx.search('"lunch on friday"')[0].doc_index == 2
    assert idx.search("zzzz") == []


def test_bm25_idf_rare_terms_weigh_more():
    idx = BM25Index()
    for t in ["common rare", "common", "common", "common"]:
        idx.add(t)
    idx.finalize()
    assert idx.idf("rare") > idx.idf("common") > 0


def test_index_roundtrip():
    idx = BM25Index()
    idx.add("hello world")
    idx.finalize()
    again = BM25Index.from_dict(idx.to_dict())
    assert again.search("hello")[0].score == pytest.approx(idx.search("hello")[0].score)


# -- signals -------------------------------------------------------------------

def test_vader_detects_negative_escalation():
    s = VaderSentiment().score("This is unacceptable. I am furious and nobody has helped me.")
    assert s.label == "negative" and "unacceptable" in s.top_negative_terms


def test_urgency_cues_and_categories():
    r = urgency.detect("URGENT: subpoena", "Please respond by Friday. Our attorney is involved!!")
    cats = r.by_category()
    assert {"escalation", "risk", "deadline"} <= set(cats)
    assert 0.8 < r.score <= 1.0
    assert urgency.detect("Lunch", "See you at the park.").score == 0.0


def test_length_normalization_and_shouting():
    short = urgency.detect("Need decision", "We need a decision by Friday. Attorney is involved.")
    long = urgency.detect("Article", "We need a decision by Friday. Attorney is involved. " + "filler words " * 1500)
    assert long.score < short.score
    assert not any(c["category"] == "emphasis" for c in urgency.detect("x", "The FCAT and FDOT report is ready for review today").cues)
    assert any(c["category"] == "emphasis" for c in urgency.detect("x", "I AM VERY ANGRY ABOUT THIS DECISION").cues)


# -- corpus / ranking / explanation --------------------------------------------

def test_priority_ranking_puts_high_labels_on_top(corpus):
    labels = read_labels(SAMPLE / "labels_ground_truth.csv")
    top10 = [corpus.emails[r.doc_index].doc_id for r in corpus.rank(top_k=10)]
    assert sum(labels[d] for d in top10) >= 8


def test_search_adds_relevance_and_filters(corpus):
    res = corpus.rank(query="subpoena", sentiment=None)
    assert res and all("relevance" in r.components for r in res)
    assert all("subpoena" in corpus.emails[r.doc_index].text_for_index.lower() for r in res)
    neg = corpus.rank(sentiment="negative")
    assert all(corpus.sentiment[r.doc_index]["label"] == "negative" for r in neg)


def test_explanation_sums_to_priority(corpus):
    for r in corpus.rank(query="deadline")[:5]:
        assert sum(r.components.values()) == pytest.approx(r.priority, abs=1e-3)
        assert r.explanation["urgency"]["cues"]


def test_corpus_save_load(tmp_path, corpus):
    p = tmp_path / "c.json.gz"
    corpus.save(p)
    c2 = Corpus.load(p)
    assert [r.doc_index for r in c2.rank(top_k=5)] == [r.doc_index for r in corpus.rank(top_k=5)]


# -- evaluation ----------------------------------------------------------------

def test_metrics_known_values():
    rels = [1, 0, 1, 0, 0]
    assert precision_at(rels, 2) == 0.5
    assert recall_at(rels, 3) == 1.0
    assert average_precision(rels) == pytest.approx((1 + 2 / 3) / 2)
    assert ndcg_at([1, 1, 0], 3) == 1.0
    assert 0 < ndcg_at([0, 1, 1], 3) < 1


def test_evaluation_beats_date_baseline(corpus):
    res = evaluate(corpus, read_labels(SAMPLE / "labels_ground_truth.csv"), n_boot=200)
    assert res["systems"]["triage_combined"]["nDCG@10"] > res["systems"]["date_baseline"]["nDCG@10"]


def test_pool_is_deterministic_and_unique(corpus):
    p1, p2 = make_pool(corpus, 30, seed=1), make_pool(corpus, 30, seed=1)
    assert p1 == p2 and len(set(p1)) == 30


# -- CLI and web ---------------------------------------------------------------

def test_cli_end_to_end(tmp_path):
    c = str(tmp_path / "c.json.gz")
    run = lambda *a: subprocess.run([sys.executable, "-m", "triage", "--corpus", c, *a], cwd=ROOT,
                                    capture_output=True, text=True, check=True).stdout
    assert "Saved" in run("ingest", str(SAMPLE))
    assert "priority" in run("rank", "--top", "3")
    assert "relevance" in run("search", "audit deadline", "--explain", "--top", "2")
    assert "triage_combined" in run("evaluate", "--labels", str(SAMPLE / "labels_ground_truth.csv"),
                                    "--out", str(tmp_path / "res"))


def test_web_routes(tmp_path, corpus):
    from triage.web.app import create_app
    p = tmp_path / "c.json.gz"
    corpus.save(p)
    client = create_app(str(p), str(tmp_path / "labels.csv")).test_client()
    for url in ["/", "/?q=deadline&sentiment=negative&order=date", f"/email/{corpus.emails[0].doc_id}?q=deadline",
                "/label", "/evaluate"]:
        assert client.get(url).status_code == 200, url
    r = client.post("/label", data={"doc_id": corpus.emails[0].doc_id, "label": "1"})
    assert r.status_code == 302
