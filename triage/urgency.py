"""Rule-based urgency and risk cue detection.

Each cue is a regular expression with a weight and a category. The raw score
is the weighted sum of matches (each distinct cue counted once, with a small
bonus for repeats), then squashed to 0..1 with 1 - exp(-raw / SCALE) so a
single strong cue matters but ten weak ones cannot dominate.

Categories mirror how a reviewer triages a queue:
  deadline    - explicit due dates and time pressure ("by Friday", "deadline")
  escalation  - requests to elevate or complaints about prior handling
  time        - near-term time expressions ("today", "tonight", "within 24 hours")
  request     - direct asks for action or response
  risk        - legal / compliance / reputational exposure
  emphasis    - punctuation and formatting patterns (!!!, ALL CAPS, URGENT in subject)
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

SCALE = 4.0
LENGTH_PIVOT = 300   # words; longer texts get cue totals damped by sqrt(len / pivot)


@dataclass(frozen=True)
class Cue:
    name: str
    category: str
    weight: float
    pattern: re.Pattern


def _c(name, category, weight, regex):
    return Cue(name, category, weight, re.compile(regex, re.I))


CUES: list[Cue] = [
    # deadline
    _c("deadline", "deadline", 1.5, r"\bdead ?lines?\b"),
    _c("due by/date", "deadline", 1.2, r"\bdue (by|on|date|no later)\b|\bno later than\b"),
    _c("by <day/time>", "deadline", 1.0,
       r"\bby (monday|tuesday|wednesday|thursday|friday|saturday|sunday|tomorrow|tonight|today|noon|"
       r"close of business|cob|eod|end of (the )?(day|week)|\d{1,2}(:\d\d)?\s?(am|pm)|\d{1,2}/\d{1,2})\b"),
    _c("time-sensitive", "deadline", 1.5, r"\btime[- ]sensitive\b|\btime is (running out|short|of the essence)\b"),
    _c("expires", "deadline", 0.8, r"\bexpir(es|ing|ation)\b"),
    # escalation
    _c("urgent", "escalation", 2.0, r"\burgent(ly)?\b"),
    _c("asap", "escalation", 1.8, r"\basap\b|\bas soon as possible\b|\bimmediate(ly)?\b|\bright away\b"),
    _c("escalate", "escalation", 1.8, r"\bescalat(e|ed|ing|ion)\b"),
    _c("still waiting / no response", "escalation", 1.6,
       r"\bstill (waiting|have(n't| not) (heard|received))\b|\bno (one has )?(response|reply)\b|"
       r"\bhave(n't| not) heard back\b|\bfollow(ing)?[- ]up again\b|\b(second|third|final) (request|notice|time)\b"),
    _c("complaint", "escalation", 1.4, r"\bcomplain(t|ts|ed|ing)?\b|\bunacceptable\b|\boutrage(d|ous)?\b|\bfed up\b"),
    _c("critical/emergency", "escalation", 1.8, r"\bcritical\b|\bemergenc(y|ies)\b|\bcrisis\b"),
    _c("high priority", "escalation", 1.5, r"\bhigh(est)? priority\b|\btop priority\b|\bpriority one\b"),
    # time
    _c("today/tonight", "time", 0.8, r"\b(today|tonight|this (morning|afternoon|evening))\b"),
    _c("tomorrow", "time", 0.6, r"\btomorrow\b"),
    _c("within N hours/days", "time", 1.0, r"\bwithin (the next )?(\d+|twenty[- ]four|forty[- ]eight|a few) (hours?|days?)\b|\b24 hours\b|\b48 hours\b"),
    _c("this week", "time", 0.4, r"\b(this|next) week\b"),
    # request
    _c("please respond/call", "request", 0.8,
       r"\bplease (respond|reply|call|advise|confirm|contact|help|review|let me know)\b|\bneed (your|a) (response|answer|decision|help)\b"),
    _c("need/must", "request", 0.5, r"\b(we|i) (need|must|have to)\b"),
    _c("action required", "request", 1.5, r"\baction (is )?(required|needed|item)\b|\brequires? (your )?(attention|approval|signature)\b"),
    # risk
    _c("legal action", "risk", 2.0, r"\blaw ?suits?\b|\bsu(e|ing)\b|\blitigation\b|\battorneys?\b|\blawyers?\b|\blegal action\b"),
    _c("subpoena/court", "risk", 2.0, r"\bsubpoena(s|ed)?\b|\bcourt order\b|\binjunction\b|\bdeposition\b"),
    _c("public records/foia", "risk", 1.4, r"\bpublic records? request\b|\bfoia\b|\bsunshine law\b|\bchapter 119\b"),
    _c("investigation/audit", "risk", 1.5, r"\binvestigat(e|ion|ing)\b|\baudit(or)?s?\b|\binspector general\b|\bcompliance\b"),
    _c("media/press", "risk", 1.3, r"\breporters?\b|\bthe press\b|\bmedia\b|\bnewspaper\b|\bgo public\b|\bon the record\b|\binterview request\b"),
    _c("safety/threat", "risk", 2.2, r"\bthreat(en|ened|s)?\b|\bdanger(ous)?\b|\bunsafe\b|\babuse(d)?\b|\bviolence\b|\bharm\b"),
    _c("confidential", "risk", 0.8, r"\bdo not (forward|distribute|share)\b|\bstrictly confidential\b"),
    _c("fraud/violation", "risk", 1.8, r"\bfraud\b|\bviolat(e|ed|ion|ions)\b|\billegal\b|\bmisconduct\b|\bcorrupt(ion)?\b"),
]

EXCLAIM_RE = re.compile(r"!{2,}")
CAPS_WORD_RE = re.compile(r"\b[A-Z]{3,}\b")
WORD_RE = re.compile(r"\b[A-Za-z]{3,}\b")
NOISE_RE = re.compile(r"https?://\S+|www\.\S+|<[^>]*>|\S+@\S+")   # URLs and addresses carry no urgency


@dataclass
class UrgencyResult:
    score: float                                      # 0..1
    raw: float
    cues: list[dict] = field(default_factory=list)    # [{name, category, weight, matches}]

    def by_category(self) -> dict[str, float]:
        out: dict[str, float] = {}
        for c in self.cues:
            out[c["category"]] = out.get(c["category"], 0.0) + c["contribution"]
        return out

    def to_dict(self) -> dict:
        return {"score": self.score, "raw": self.raw, "cues": self.cues}


def detect(subject: str, body: str) -> UrgencyResult:
    text = NOISE_RE.sub(" ", f"{subject}\n{body}")
    cues: list[dict] = []
    raw = 0.0
    for cue in CUES:
        found = cue.pattern.findall(text)
        if not found:
            continue
        # matched surface strings for highlighting
        surfaces = sorted({m.group(0) for m in cue.pattern.finditer(text)}, key=str.lower)[:5]
        count = len(found)
        contribution = cue.weight * (1 + 0.25 * min(count - 1, 4))
        if cue.pattern.search(subject or ""):
            contribution *= 1.5   # cues in the subject line are deliberate signals
        raw += contribution
        cues.append({"name": cue.name, "category": cue.category, "weight": cue.weight,
                     "count": count, "contribution": round(contribution, 3), "matches": surfaces})
    # emphasis patterns
    ex = len(EXCLAIM_RE.findall(text))
    if ex:
        c = min(1.5, 0.5 * ex)
        raw += c
        cues.append({"name": "repeated !!", "category": "emphasis", "weight": 0.5, "count": ex,
                     "contribution": round(c, 3), "matches": ["!!"]})
    # Shouting = a large share of words in caps, so acronyms (FCAT, FDOT) don't count.
    caps = CAPS_WORD_RE.findall(text)
    n_words = len(WORD_RE.findall(text)) or 1
    if len(caps) >= 3 and len(caps) / n_words >= 0.3:
        c = min(1.5, 0.5 + len(caps) / n_words)
        raw += c
        cues.append({"name": "ALL CAPS (shouting)", "category": "emphasis", "weight": 0.5, "count": len(caps),
                     "contribution": round(c, 3), "matches": sorted(set(caps))[:5]})
    # Length normalization (same idea as BM25's b): a 3,000-word forwarded article
    # hits many cues by chance; a 3-line "need this by Friday" should not lose to it.
    damp = max(1.0, n_words / LENGTH_PIVOT) ** 0.5
    raw = raw / damp
    score = 1 - math.exp(-raw / SCALE)
    cues.sort(key=lambda c: c["contribution"], reverse=True)
    if damp > 1:
        for c in cues:
            c["contribution"] = round(c["contribution"] / damp, 3)
    return UrgencyResult(round(score, 4), round(raw, 3), cues)
