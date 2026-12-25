# Real offers: collection and labelling guide

Real, labelled offers are the most valuable data Veritas can get. Today every India-specific example is synthetic,
and on text in an unfamiliar style the system catches only about 3 in 5 scams. A few hundred real messages
would give an honest real-world accuracy figure, and better training data.

## 1. Collect

Good sources:
- Your own inbox, WhatsApp and Telegram, and those of friends and classmates (ask first)
- Comments and DMs from people who saw the project
- Public advisories: cybercrime.gov.in, state police cyber cells, CERT-In, news reports quoting messages
- Company "beware of fraud" pages that show example scam messages

Aim for a mix, ideally about as many genuine offers as scams. Genuine offers (interview invites, offer letters,
recruiter messages) matter just as much: without them we cannot measure false alarms.

## 2. Remove personal details BEFORE saving

`training/import_real_offers.py` also redacts automatically (see step 4), but do this by hand first:
- Replace the **recipient's** name with "Candidate". Keep the company name as written, because a fake company or a
  look-alike name is evidence.
- Keep the sender's email **domain** and UPI **suffix**, such as `@gmail.com` or `@ybl`. The script hides the part before the @.
- Remove Aadhaar, PAN and bank numbers, OTPs and home addresses.

Only include a message if the person who received it agrees (`consent` = yes).

## 3. Label

Copy `offers_template.csv` to a new file in this folder, for example `batch1.csv`, delete the example row, and add one row
per message:

| Column | What to put |
|---|---|
| `id` | anything unique, such as `aadarsh-001` |
| `text` | the full message text (for a screenshot, type it out or paste OCR text) |
| `label` | `scam`, `genuine`, or `unsure` (unsure rows are kept out of training and testing) |
| `channel` | email, whatsapp, telegram, sms, letter, job_portal, linkedin, other |
| `source` | where it came from: self, friend, advisory, news, report |
| `date_received` | YYYY-MM-DD if known |
| `evidence` | why you chose the label: "asked for a fee", "confirmed with HR on the official site", "company denied sending it" |
| `consent` | `yes` (rows without yes are skipped) |
| `notes` | anything else |

**When is a label certain?** Mark it `scam` when the message asked for money, or the company confirmed it was not
theirs, or it matches a published advisory. Mark it `genuine` when the candidate went through a real interview
or joined, or HR confirmed it through an official channel. Otherwise use `unsure`. A smaller set with certain
labels beats a large set with guesses.

## 4. Import

```bash
python training/import_real_offers.py data/real/*.csv
```

This validates the rows, redacts emails, phone numbers, UPI IDs and ID numbers, removes duplicates, and splits the
rest 50 / 50 by label (seed 7) into `data/real/processed/test.jsonl` and `train.jsonl`. Then:

```bash
make data train          # the real training half joins the training data
python training/evaluate.py   # adds a "Real offers (test half)" row to reports/metrics.md
```

Keep the CSVs private if they contain anything sensitive: `data/real/*.csv` is git-ignored except this template.
