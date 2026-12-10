# Data

Nothing under `data/` is committed. Run `python scripts/make_sample.py` to generate `sample/`: a **fully synthetic** collection (invented people, `example.org` addresses) in both Relativity `.dat` and `.eml` form, with ground-truth labels. The tests generate it automatically.

## The real collection: Jeb Bush public email records

The project is evaluated on a subset of the Jeb Bush gubernatorial email release (Florida public records, 1999–2007), exported from a Relativity workspace.

**Those emails are not in this repository and should never be committed.** The public release is known to contain personal information about private citizens, including Social Security numbers, home addresses, and health and benefits details. The `.gitignore` keeps everything under `data/` out of git.

### Exporting from Relativity

1. Build a saved search over the email documents (Email From is set). A few thousand to 20,000 documents is a good size for the demo.
2. Run an export with:
   - Load file: Concordance `.dat`, UTF-8, default delimiters (þ quote, ASCII 020 field separator, ® newline)
   - Fields: `Control Number`, `Email From`, `Email To`, `Email CC`, `Email Subject`, `Sent Date`
   - Text: export **Extracted Text** as separate files and include the text path field
   - Natives and images: not needed
3. Copy the export folder to `data/jeb_bush/` (gitignored), keeping the `.dat` and the `TEXT/` folder side by side.
4. `triage ingest data/jeb_bush`

Column names vary between workspaces. The loader accepts common variants (`Email Subject`, `Subject`, `Sent Date`, `Date Sent`, and so on). If one isn't recognized, map it yourself:

```bash
triage ingest data/jeb_bush --field-map doc_id=BegBates date="Date Sent" text_path="Text Precedence"
```

If the export has text but no metadata columns, the loader reads `From: / To: / Sent: / Subject:` from the top of each extracted-text file.

### Enron (also supported)

Point `triage ingest` at an Enron maildir folder (for example `maildir/kaminski-v`). Files with no extension that contain RFC 822 headers are detected automatically.
