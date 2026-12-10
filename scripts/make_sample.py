"""Generate a small, fully synthetic email collection for tests and the demo.

Every name, address and event is fictional (example.org domains). The sample is
written twice: as a Relativity-style export (.dat load file + TEXT folder) and
as .eml files, so both loaders are exercised. A ground-truth label file is
written alongside so the evaluation pipeline can be demonstrated end to end
without the real collection.

    python scripts/make_sample.py            # writes data/sample/
"""
from __future__ import annotations

import csv
import random
from datetime import datetime, timedelta
from email.message import EmailMessage
from email.utils import format_datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "data" / "sample"
rng = random.Random(410)

STAFF = ["dana.whitfield", "marcus.ortega", "priya.raman", "tom.kessler", "lena.brooks", "omar.haddad"]
PUBLIC = ["j.carver", "mlopez1958", "ruth.ann.miles", "bwilkins", "k.nguyen", "harold.t", "sgreene", "pat.oneil"]
DOM_GOV, DOM_PUB = "office.example.org", "mail.example.org"

HIGH = [
    ("URGENT: response needed on records request by Friday",
     "I submitted a public records request three weeks ago and I am still waiting for a response. "
     "The statutory deadline has passed. If I do not hear back by Friday I will be contacting my attorney "
     "and the newspaper. This is unacceptable."),
    ("Escalation - unsafe conditions at county facility",
     "I need to escalate this immediately. Staff reported unsafe conditions and a threat against an employee "
     "yesterday. Nobody has followed up. Please call me today, this cannot wait."),
    ("Subpoena received - action required",
     "We were served with a subpoena this morning for all correspondence on the permit matter. "
     "Legal needs the custodian list no later than Wednesday at noon. Please confirm you have preserved your files."),
    ("Second request: still no reply about my benefits",
     "This is my second request. My benefits were cut off with no explanation and I have no money for rent. "
     "I have called four times and no one has responded. Please help me, I am desperate."),
    ("Re: audit findings - deadline Thursday",
     "The inspector general's audit flagged violations in the grant reporting. We have to submit the corrective "
     "plan by Thursday 5pm or the funding is at risk. I need your sign-off ASAP."),
    ("Reporter asking about the contract",
     "A reporter from the Herald called asking about the no-bid contract and wants a comment within 24 hours. "
     "They mentioned possible misconduct. We need a decision on the response tonight."),
    ("Complaint about caseworker - very upset",
     "I want to file a formal complaint. The caseworker was rude, lost my documents twice, and now my case is "
     "closed. I am fed up with this agency. I expect a response immediately."),
    ("Critical: system outage affecting license renewals",
     "Critical issue - the renewal system has been down since 6am and licenses expire at midnight for about "
     "2,000 people. We need an emergency extension decision within the next few hours."),
    ("Lawsuit threatened over road closure",
     "Business owners on Main Street say they will sue over the closure. Their lawyer sent a letter demanding "
     "a meeting by end of the week. Please advise how to respond."),
    ("FW: possible fraud in vendor invoices",
     "Finance found duplicate invoices from the same vendor totaling over $80,000. This looks like fraud. "
     "Do not forward. We need to decide today whether to refer this to investigators."),
]

LOW = [
    ("Thank you for visiting our school",
     "Thank you so much for visiting our fourth grade class last week. The students loved your talk and wrote "
     "letters to say thanks. Have a wonderful holiday season!"),
    ("Lunch Thursday?", "Are you free for lunch Thursday? The new place on 5th has great sandwiches."),
    ("Newsletter - March edition", "Attached is the March newsletter with updates on the library renovation, "
     "the spring volunteer fair, and the new park trail. Enjoy!"),
    ("Great job on the event", "Just wanted to say the community event was a huge success. Great work by everyone "
     "involved, the feedback has been really positive."),
    ("Meeting notes from Tuesday", "Here are the notes from Tuesday's staff meeting. Topics: parking assignments, "
     "the holiday schedule, and the updated phone directory. No action items."),
    ("Support for the literacy program", "I am writing to say how much I appreciate the literacy program. "
     "My grandson has improved so much this year. Keep up the good work."),
    ("Office closed Monday", "Reminder that the office will be closed Monday for the holiday. Enjoy the long weekend."),
    ("Photos from the ribbon cutting", "Here are some photos from the ribbon cutting. The weather cooperated and "
     "the turnout was great."),
    ("Suggestion for the park", "It would be nice to have more benches near the pond in Riverside Park. "
     "Just a suggestion for whenever the budget allows."),
    ("Re: conference agenda", "Looks good to me. I'll plan to attend the morning sessions. Thanks for putting "
     "this together."),
    ("Congratulations on the award", "Congratulations on the award! Well deserved after all the work on the "
     "transportation plan."),
    ("Updated phone list", "Attached is the updated phone list for the department. Please let me know if your "
     "extension is wrong."),
]

# Hard negatives: urgency words without real urgency, and positive emails that mention deadlines.
TRICKY = [
    ("Not urgent - whenever you have time", "No rush at all on this, but when you get a chance could you send me "
     "the slides from last month? Thanks!", 0),
    ("Re: holiday party deadline", "Happy to help! The deadline to RSVP for the holiday party is Friday. "
     "Looking forward to seeing everyone there.", 0),
    ("Quick question on the form", "Hi, I am filling out the application and wanted to check which box to use "
     "for a home business. Thanks for your help.", 0),
    ("Concern about water bill", "My water bill doubled this month and I think there may be a leak or a meter "
     "error. Could someone take a look when possible? I'd appreciate it.", 1),
    ("Constituent request - wheelchair ramp", "Mrs. Alvarez called again. The ramp at the clinic is still broken "
     "and she cannot get to her appointments. She has asked three times.", 1),
]

QUOTE = ("\n\n-----Original Message-----\nFrom: {sender}\nSent: {date}\nTo: {to}\nSubject: {subj}\n\n"
         "Thanks, I'll look into it and get back to you. Great to hear from you!\n")


def make():
    emails = []
    base = datetime(2004, 1, 5, 8, 0)
    items = [(s, b, 1) for s, b in HIGH] + [(s, b, 0) for s, b in LOW] + TRICKY
    # two variants of each template so retrieval has something to rank
    for rep in range(2):
        for subj, body, label in items:
            emails.append((subj if rep == 0 else subj.replace("URGENT: ", ""), body, label))
    rng.shuffle(emails)
    rows, labels = [], []
    (ROOT / "TEXT").mkdir(parents=True, exist_ok=True)
    (ROOT / "eml").mkdir(parents=True, exist_ok=True)
    for i, (subj, body, label) in enumerate(emails, 1):
        doc_id = f"SAMPLE{i:05d}"
        public = rng.random() < 0.55
        sender = f"{rng.choice(PUBLIC if public else STAFF)}@{DOM_PUB if public else DOM_GOV}"
        to = f"{rng.choice(STAFF)}@{DOM_GOV}"
        date = base + timedelta(days=rng.randint(0, 700), minutes=rng.randint(0, 600))
        text = body
        if rng.random() < 0.3:  # add a quoted earlier message that must not be scored
            text += QUOTE.format(sender=to, date=date.strftime("%m/%d/%Y %I:%M %p"), to=sender, subj=subj)
        (ROOT / "TEXT" / f"{doc_id}.txt").write_text(text, encoding="utf-8")
        rows.append([doc_id, sender, to, "", subj, date.strftime("%m/%d/%Y %I:%M %p"), f"TEXT\\{doc_id}.txt"])
        m = EmailMessage()
        m["Message-ID"] = f"<{doc_id}@example.org>"
        m["From"], m["To"], m["Subject"], m["Date"] = sender, to, subj, format_datetime(date)
        m.set_content(text)
        (ROOT / "eml" / f"{doc_id}.eml").write_bytes(bytes(m))
        labels.append((doc_id, label))

    q, sep = "þ", "\u0014"
    header = ["Control Number", "Email From", "Email To", "Email CC", "Email Subject", "Sent Date", "Extracted Text"]
    lines = [q + (q + sep + q).join(r) + q for r in [header] + rows]
    (ROOT / "export.dat").write_text("\n".join(lines) + "\n", encoding="utf-8")
    with open(ROOT / "labels_ground_truth.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["doc_id", "label"])
        w.writerows(labels)
    print(f"wrote {len(rows)} synthetic emails to {ROOT}")


if __name__ == "__main__":
    make()
