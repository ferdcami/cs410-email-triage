"""Text normalization: tokenization, stopwords, light stemming, quote stripping."""
from __future__ import annotations

import re

TOKEN_RE = re.compile(r"[a-z0-9]+(?:'[a-z]+)?")

STOPWORDS = frozenset("""
a about above after again against all am an and any are aren't as at be because been
before being below between both but by can can't cannot could couldn't did didn't do
does doesn't doing don't down during each few for from further had hadn't has hasn't
have haven't having he he'd he'll he's her here here's hers herself him himself his how
how's i i'd i'll i'm i've if in into is isn't it it's its itself let's me more most
mustn't my myself no nor not of off on once only or other ought our ours ourselves out
over own same shan't she she'd she'll she's should shouldn't so some such than that
that's the their theirs them themselves then there there's these they they'd they'll
they're they've this those through to too under until up very was wasn't we we'd we'll
we're we've were weren't what what's when when's where where's which while who who's
whom why why's with won't would wouldn't you you'd you'll you're you've your yours
yourself yourselves re fw fwd cc bcc subject sent com org net www http https
""".split())


def light_stem(token: str) -> str:
    """Conservative suffix stripping (S-stemmer plus a few common suffixes).

    Deliberately weaker than Porter so query terms like "deadline" and
    "deadlines" match without over-conflating ("university" vs "universe").
    """
    if len(token) <= 3 or token.isdigit():
        return token
    for suf, rep in (("ies", "y"), ("sses", "ss"), ("ing", ""), ("edly", ""), ("ed", ""), ("es", "e"), ("s", "")):
        if token.endswith(suf) and len(token) - len(suf) >= 3:
            if suf == "s" and token.endswith(("ss", "us", "is")):
                return token
            stem = token[: -len(suf)] + rep
            # undouble final consonant: "stopped" -> "stopp" -> "stop"
            if suf in ("ing", "ed") and len(stem) > 3 and stem[-1] == stem[-2] and stem[-1] not in "lsz":
                stem = stem[:-1]
            return stem
    return token


def tokenize(text: str, stem: bool = True, remove_stopwords: bool = True) -> list[str]:
    tokens = TOKEN_RE.findall(text.lower())
    if remove_stopwords:
        tokens = [t for t in tokens if t not in STOPWORDS and len(t) > 1]
    if stem:
        tokens = [light_stem(t) for t in tokens]
    return tokens


# --- Quoted reply / forward / signature stripping ---------------------------

_REPLY_MARKERS = [
    re.compile(r"^-{2,}\s*original message\s*-{2,}", re.I),
    re.compile(r"^-{2,}\s*forwarded (message|by)", re.I),
    re.compile(r"^_{5,}\s*$"),
    re.compile(r"^on .{5,120} wrote:\s*$", re.I),
    re.compile(r"^>"),
]
_QUOTED_FROM = re.compile(r"^from:\s.+$", re.I)   # embedded header block of a quoted message
_SIG_MARKERS = [
    re.compile(r"^--\s*$"),
    re.compile(r"^\*{10,}\s*$"),                 # asterisk rule that precedes legal disclaimers
    re.compile(r"^sent from my (iphone|blackberry|ipad|android|wireless)", re.I),
    re.compile(r"^sent via blackberry", re.I),
]


# Standing disclaimers appended to every message by an organization. They carry
# no signal about the email but contain risk words ("public records", "media").
BOILERPLATE = [
    re.compile(r"please note:\s*florida has a very broad public records law.*?public disclosure\.?", re.I | re.S),
    re.compile(r"this (e-?mail|message|communication)( and any attachments)? (is|are|may be) "
               r"(confidential|intended only|privileged).*?(\n\s*\n|$)", re.I | re.S),
]


_DISCLAIMER_TERMS = re.compile(
    r"confidential|privileged|proprietary|intended (only )?(for|recipient)|received this (e-?mail|message|"
    r"communication|transmission) in error|unauthori[sz]ed|prohibited|copyright|all rights reserved|"
    r"notify the sender|trade ?secret", re.I)


def strip_boilerplate(text: str) -> str:
    """Remove organization disclaimers: known Florida notice plus any paragraph
    containing three or more legal-disclaimer phrases."""
    for pat in BOILERPLATE:
        text = pat.sub(" ", text)
    paras = re.split(r"\n\s*\n", text)
    kept = [p for p in paras if len(_DISCLAIMER_TERMS.findall(p)) < 3]
    return "\n\n".join(kept)


def strip_quoted(body: str) -> str:
    """Return only the newest message in a thread (what this author wrote).

    Email threads repeat earlier messages; counting their words again would
    inflate sentiment and urgency for long threads. This keeps lines up to the
    first reply/forward marker or signature delimiter. If stripping would leave
    nothing (e.g. a pure forward), the original body is returned.
    """
    body = strip_boilerplate(body)
    lines = body.splitlines()
    kept: list[str] = []
    for i, line in enumerate(lines):
        s = line.strip()
        if any(p.match(s) for p in _REPLY_MARKERS):
            break
        # A "From:" line at the very top is the message's own header, not a quote.
        if i > 2 and _QUOTED_FROM.match(s):
            break
        if any(p.match(s) for p in _SIG_MARKERS):
            break
        kept.append(line)
    result = "\n".join(kept).strip()
    return result if len(result) >= 15 else body.strip()
