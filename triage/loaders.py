"""Load emails from common collection formats into `Email` objects.

Supported inputs (auto-detected by `load_path`):
  * Relativity / Concordance export: a `.dat` load file (þ quote, \\x14 field
    separator) with an extracted-text path column or an inline text column.
  * A folder of `.eml` files (RFC 822), recursively.
  * An `.mbox` file.
  * Enron-style maildir folders (files with no extension containing RFC 822).
  * Plain `.txt` files that start with an email header block (common in
    extracted-text productions).
"""
from __future__ import annotations

import csv
import email
import email.policy
import hashlib
import io
import mailbox
import re
from datetime import datetime
from email.utils import getaddresses, parsedate_to_datetime
from pathlib import Path
from typing import Iterable, Iterator, Optional

from .models import Email
from .text import strip_quoted

# --- helpers ----------------------------------------------------------------

DATE_FORMATS = [
    "%m/%d/%Y %I:%M %p", "%m/%d/%Y %I:%M:%S %p", "%m/%d/%Y %H:%M", "%m/%d/%Y %H:%M:%S",
    "%m/%d/%Y", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d", "%Y%m%d",
    "%A, %B %d, %Y %I:%M %p", "%a %m/%d/%Y %I:%M %p", "%B %d, %Y %I:%M %p",
]


def parse_date(value: str | None) -> Optional[datetime]:
    if not value:
        return None
    value = value.strip()
    if not value:
        return None
    # Explicit formats first: RFC 2822 parsing silently drops AM/PM on
    # load-file dates like "10/23/2004 05:01 PM".
    cleaned = re.sub(r"\s+\(?(?!AM\b|PM\b)[A-Z]{2,4}\)?$", "", value)  # trailing tz like "EST"
    for candidate in dict.fromkeys((value, cleaned)):
        for fmt in DATE_FORMATS:
            try:
                return datetime.strptime(candidate, fmt)
            except ValueError:
                continue
    try:
        dt = parsedate_to_datetime(value)
        if dt is not None:
            return dt.replace(tzinfo=None)
    except (TypeError, ValueError, IndexError):
        pass
    return None


_BRACKET_ADDR = re.compile(r"\s*\[([^\]]*)\]")


def _clean_party(name: str, addr: str) -> str:
    name, addr = name.strip().strip("'\""), addr.strip().strip("'\"")
    if addr.upper().startswith("/O="):        # Exchange X.500 DN: show the person's name
        addr = ""
    if name and addr and name.lower() != addr.lower():
        return f"{name} <{addr}>"
    return name or addr


def split_addresses(value: str | None) -> list[str]:
    """Split a recipient field into parties.

    Handles RFC 822 ("Jane <j@x.org>, b@y.org"), Relativity/Outlook export style
    ("Jane Doe [j@x.org]; Bob [/O=ORG/CN=BOB]") and ';' separators.
    """
    if not value:
        return []
    value = _BRACKET_ADDR.sub(lambda m: f" <{m.group(1)}>", value)
    parts = re.split(r";|,(?![^<]*>)(?=(?:[^\"]*\"[^\"]*\")*[^\"]*$)", value)
    out = []
    for part in parts:
        part = part.strip()
        if not part:
            continue
        m = re.match(r"^(.*?)<([^>]*)>\s*$", part)
        token = _clean_party(m.group(1), m.group(2)) if m else _clean_party(*getaddresses([part])[0]) or part
        if token:
            out.append(token)
    return out


def _read_text(path: Path) -> str:
    raw = path.read_bytes()
    for enc in ("utf-8-sig", "utf-16", "cp1252", "latin-1"):
        try:
            text = raw.decode(enc)
            if enc == "utf-16" and not raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
                continue
            return text
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def _stable_id(*parts: str) -> str:
    return hashlib.sha1("||".join(parts).encode("utf-8", "replace")).hexdigest()[:12]


def _finalize(e: Email) -> Email:
    e.body = (e.body or "").replace("\r\n", "\n").replace("\r", "\n")
    e.clean_body = strip_quoted(e.body)
    return e


# --- RFC 822 (.eml, mbox, maildir) ------------------------------------------

def _body_from_message(msg: email.message.Message) -> str:
    if msg.is_multipart():
        parts = []
        for part in msg.walk():
            if part.get_content_type() == "text/plain" and not part.get_filename():
                try:
                    parts.append(part.get_content())
                except Exception:
                    payload = part.get_payload(decode=True) or b""
                    parts.append(payload.decode("utf-8", errors="replace"))
        if parts:
            return "\n".join(parts)
        for part in msg.walk():  # fall back to HTML stripped of tags
            if part.get_content_type() == "text/html":
                html = part.get_payload(decode=True) or b""
                return re.sub(r"<[^>]+>", " ", html.decode("utf-8", errors="replace"))
        return ""
    try:
        content = msg.get_content()
    except Exception:
        payload = msg.get_payload(decode=True) or b""
        content = payload.decode("utf-8", errors="replace")
    if msg.get_content_type() == "text/html":
        content = re.sub(r"<[^>]+>", " ", content)
    return content


def email_from_message(msg: email.message.Message, source: str) -> Email:
    mid = (msg.get("Message-ID") or "").strip("<> ")
    subject = str(msg.get("Subject") or "")
    sender = ", ".join(split_addresses(str(msg.get("From") or ""))) or str(msg.get("From") or "")
    e = Email(
        doc_id=mid or _stable_id(source, subject),
        sender=sender,
        recipients=split_addresses(str(msg.get("To") or "")),
        cc=split_addresses(str(msg.get("Cc") or "")),
        subject=subject,
        body=_body_from_message(msg),
        date=parse_date(str(msg.get("Date") or "")),
        source=source,
    )
    return _finalize(e)


def load_eml(path: Path) -> Email:
    with open(path, "rb") as fh:
        msg = email.message_from_binary_file(fh, policy=email.policy.default)
    e = email_from_message(msg, str(path))
    if not e.doc_id or "@" in e.doc_id:  # prefer readable ids
        e.doc_id = path.stem
    return e


def load_mbox(path: Path) -> Iterator[Email]:
    for i, msg in enumerate(mailbox.mbox(str(path), factory=None)):
        m = email.message_from_bytes(msg.as_bytes(), policy=email.policy.default)
        e = email_from_message(m, f"{path}#{i}")
        e.doc_id = f"{path.stem}-{i:06d}"
        yield e


# --- Header-block text files (extracted text productions) -------------------

_HDR_RE = re.compile(r"^(From|To|Cc|CC|Sent|Date|Subject|Bcc|BCC)\s*:\s*(.*)$")


def parse_header_text(text: str, doc_id: str, source: str) -> Email:
    """Parse text that begins with 'From: / To: / Sent: / Subject:' lines."""
    headers: dict[str, str] = {}
    lines = text.replace("\r\n", "\n").split("\n")
    body_start = 0
    last_key = None
    for i, line in enumerate(lines[:40]):
        m = _HDR_RE.match(line.strip())
        if m:
            last_key = m.group(1).lower()
            headers.setdefault(last_key, m.group(2).strip())
            body_start = i + 1
        elif line.strip() == "" and headers:
            body_start = i + 1
            break
        elif last_key and headers and line.startswith((" ", "\t")):
            headers[last_key] += " " + line.strip()   # folded header
            body_start = i + 1
        elif headers:
            break
    e = Email(
        doc_id=doc_id,
        sender=", ".join(split_addresses(headers.get("from"))) or headers.get("from", ""),
        recipients=split_addresses(headers.get("to")),
        cc=split_addresses(headers.get("cc")),
        subject=headers.get("subject", ""),
        body="\n".join(lines[body_start:]) if headers else text,
        date=parse_date(headers.get("sent") or headers.get("date")),
        source=source,
    )
    return _finalize(e)


# --- Relativity / Concordance .dat ------------------------------------------

DAT_QUOTE = "þ"     # þ
DAT_SEP = "\u0014"       # DC4 (displays as ¶ in many viewers)
DAT_NEWLINE = "®"   # ® used for embedded newlines

# Candidate column names (lower-cased, spaces/underscores removed) per field.
FIELD_ALIASES = {
    "doc_id": ["controlnumber", "begbates", "batesbegin", "docid", "documentid", "begdoc", "prodbegbates", "artifactid"],
    "sender": ["from", "emailfrom", "author", "sender"],
    "recipients": ["to", "emailto", "recipients", "recipient"],
    "cc": ["cc", "emailcc"],
    "subject": ["subject", "emailsubject", "title"],
    "date": ["sentdate", "datesent", "emailsentdate", "date", "sentdatetime", "datetimesent", "datereceived", "receiveddate"],
    "text_path": ["extractedtext", "textpath", "textlink", "extractedtextpath", "text", "fulltext", "ocrtextpath"],
    "body": ["body", "emailbody", "extractedtextinline"],
}


def _norm(col: str) -> str:
    return re.sub(r"[^a-z0-9]", "", col.lower())


def _resolve_columns(header: list[str], overrides: dict[str, str] | None) -> dict[str, int]:
    norm = [_norm(h) for h in header]
    mapping: dict[str, int] = {}
    for fld, aliases in FIELD_ALIASES.items():
        if overrides and fld in overrides:
            target = _norm(overrides[fld])
            if target in norm:
                mapping[fld] = norm.index(target)
            continue
        for a in aliases:
            if a in norm:
                mapping[fld] = norm.index(a)
                break
    # Some exports put both date and time columns in separate fields.
    if "date" in mapping and "senttime" in norm:
        mapping["time"] = norm.index("senttime")
    return mapping


def read_dat_rows(path: Path) -> tuple[list[str], list[list[str]]]:
    text = _read_text(path)
    if DAT_SEP in text and DAT_QUOTE in text:
        rows: list[list[str]] = []
        for raw_line in text.splitlines():
            if not raw_line.strip():
                continue
            fields = raw_line.split(DAT_QUOTE + DAT_SEP + DAT_QUOTE)
            fields[0] = fields[0].lstrip(DAT_QUOTE)
            fields[-1] = fields[-1].rstrip(DAT_QUOTE)
            rows.append([f.replace(DAT_NEWLINE, "\n") for f in fields])
    else:  # CSV fallback (some exports are delivered as CSV)
        rows = list(csv.reader(io.StringIO(text)))
    if not rows:
        return [], []
    return rows[0], rows[1:]


def _resolve_text_path(value: str, dat_dir: Path) -> Optional[Path]:
    if not value:
        return None
    v = value.strip().lstrip(".\\/").replace("\\", "/")
    candidates = [dat_dir / v, dat_dir.parent / v, Path(value.replace("\\", "/"))]
    # Exports often reference "TEXT/0001/ABC.txt" relative to the volume root.
    parts = Path(v).parts
    for i in range(1, len(parts)):
        candidates.append(dat_dir / Path(*parts[i:]))
    for c in candidates:
        if c.is_file():
            return c
    return None


def load_dat(path: Path, overrides: dict[str, str] | None = None) -> Iterator[Email]:
    header, rows = read_dat_rows(path)
    cols = _resolve_columns(header, overrides)
    if "doc_id" not in cols:
        raise ValueError(f"Could not find a document id column in {path.name}. Columns: {header}. "
                         "Pass --field-map doc_id=<column>.")
    get = lambda r, k: r[cols[k]].strip() if k in cols and cols[k] < len(r) else ""
    missing_text = 0
    for r in rows:
        doc_id = get(r, "doc_id")
        body = get(r, "body")
        tp = get(r, "text_path")
        if tp and not body:
            p = _resolve_text_path(tp, path.parent)
            if p:
                body = _read_text(p)
            elif len(tp) > 200 or "\n" in tp:  # inline text in the "text" column
                body = tp
            else:
                missing_text += 1
        sender, subject = get(r, "sender"), get(r, "subject")
        sender = ", ".join(split_addresses(sender)) or sender
        date_s = " ".join(x for x in (get(r, "date"), get(r, "time")) if x)
        if not (sender or subject) and body:
            # Metadata not exported: recover it from the header block in the text.
            yield parse_header_text(body, doc_id, f"{path.name}:{doc_id}")
            continue
        e = Email(
            doc_id=doc_id, sender=sender, recipients=split_addresses(get(r, "recipients")),
            cc=split_addresses(get(r, "cc")), subject=subject, body=body,
            date=parse_date(date_s), source=f"{path.name}:{doc_id}",
        )
        # If the extracted text repeats the header block, drop it from the body.
        if body and _HDR_RE.match(body.lstrip().split("\n", 1)[0]):
            parsed = parse_header_text(body, doc_id, e.source)
            e.body = parsed.body
            e.date = e.date or parsed.date
        yield _finalize(e)
    if missing_text:
        import sys
        print(f"[warn] {missing_text} rows referenced text files that were not found next to {path.name}",
              file=sys.stderr)


# --- dispatcher -------------------------------------------------------------

def _looks_like_rfc822(path: Path) -> bool:
    try:
        head = path.open("rb").read(2048).decode("utf-8", errors="ignore")
    except OSError:
        return False
    return bool(re.search(r"^(Message-ID|From|Date|Subject):", head, re.M)) and "\n\n" in head.replace("\r\n", "\n")


def load_path(path: str | Path, field_map: dict[str, str] | None = None, limit: int | None = None) -> list[Email]:
    """Load every email under `path` (file or directory)."""
    path = Path(path)
    out: list[Email] = []

    def add(items: Iterable[Email]):
        for e in items:
            if limit and len(out) >= limit:
                return
            out.append(e)

    if path.is_file():
        files = [path]
    else:
        dats = sorted(path.rglob("*.dat"))
        if dats:  # a load file defines the collection; don't also ingest its TEXT folder
            for d in dats:
                add(load_dat(d, field_map))
            return _dedupe(out)
        files = sorted(p for p in path.rglob("*") if p.is_file())

    for f in files:
        if limit and len(out) >= limit:
            break
        suf = f.suffix.lower()
        try:
            if suf == ".dat":
                add(load_dat(f, field_map))
            elif suf == ".eml":
                add([load_eml(f)])
            elif suf == ".mbox":
                add(load_mbox(f))
            elif suf == ".txt":
                text = _read_text(f)
                add([parse_header_text(text, f.stem, str(f))])
            elif suf in ("", ".") and _looks_like_rfc822(f):   # Enron maildir
                e = load_eml(f)
                e.doc_id = _stable_id(str(f.relative_to(path) if path.is_dir() else f))
                add([e])
        except Exception as exc:  # one bad file should not kill ingestion
            import sys
            print(f"[warn] skipped {f}: {exc}", file=sys.stderr)
    return _dedupe(out)


def _dedupe(emails: list[Email]) -> list[Email]:
    """Drop exact duplicates (same sender, subject, date, body) and fix id collisions."""
    seen_content, seen_ids, out = set(), set(), []
    for e in emails:
        key = (e.sender.lower(), e.subject.lower(), e.date, e.clean_body[:500])
        if key in seen_content:
            continue
        seen_content.add(key)
        base, n = e.doc_id, 1
        while e.doc_id in seen_ids:
            n += 1
            e.doc_id = f"{base}-{n}"
        seen_ids.add(e.doc_id)
        out.append(e)
    return out
