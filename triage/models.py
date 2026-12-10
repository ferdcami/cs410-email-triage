"""Core data model for a parsed email."""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from datetime import datetime
from typing import Optional


@dataclass
class Email:
    doc_id: str
    sender: str = ""
    recipients: list[str] = field(default_factory=list)
    cc: list[str] = field(default_factory=list)
    subject: str = ""
    body: str = ""            # full body as ingested
    clean_body: str = ""      # body with quoted replies / signatures removed
    date: Optional[datetime] = None
    source: str = ""          # file path or load-file row the email came from

    @property
    def text_for_index(self) -> str:
        """Text used for retrieval: subject is weighted by repeating it."""
        return f"{self.subject}\n{self.subject}\n{self.clean_body or self.body}"

    @property
    def text_for_signals(self) -> str:
        """Text used for sentiment/urgency: only what the author actually wrote."""
        return f"{self.subject}\n{self.clean_body or self.body}"

    def to_dict(self) -> dict:
        d = asdict(self)
        d["date"] = self.date.isoformat() if self.date else None
        return d

    @classmethod
    def from_dict(cls, d: dict) -> "Email":
        d = dict(d)
        if d.get("date"):
            d["date"] = datetime.fromisoformat(d["date"])
        return cls(**d)
