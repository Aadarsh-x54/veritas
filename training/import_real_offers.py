"""Import hand-labelled real offers (see data/real/README.md) into train/test JSONL files.

Steps: read CSVs -> keep rows with consent=yes and a scam/genuine label -> redact personal data while
keeping the signals the rules rely on (email *domain*, UPI *suffix*) -> remove duplicates -> split
50/50 by label into data/real/processed/{test,train}.jsonl.

Usage: python training/import_real_offers.py data/real/batch1.csv [more.csv ...] [--test-share 0.5]
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import random
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/real/processed"
LABELS = {"scam": 1, "fake": 1, "fraud": 1, "genuine": 0, "real": 0, "legit": 0}

EMAIL = re.compile(r"\b[A-Za-z0-9._%+-]+@((?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,})\b")
UPI = re.compile(r"\b[\w.\-]{2,}@(ok\w+|ybl|ibl|axl|apl|paytm|upi|axisbank|sbi|icici|hdfcbank|kotak|yesbank|fbl|"
                 r"jupiteraxis|freecharge|wa\w+|pt\w+)\b", re.I)
PHONE = re.compile(r"(?:(?:\+|00)91[\s-]?)?\b[6-9]\d{4}[\s-]?\d{5}\b")
AADHAAR = re.compile(r"\b\d{4}[\s-]?\d{4}[\s-]?\d{4}\b")
PAN = re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b")
ACCOUNT = re.compile(r"(?i)\b(?:a/?c|account)\s*(?:no\.?|number)?\s*[:#]?\s*\d{9,18}\b")
OTP = re.compile(r"(?i)\b(?:otp|one[- ]time password)\s*(?:is|:)?\s*\d{4,8}\b")


def redact(text: str) -> str:
    text = UPI.sub(lambda m: f"upi.redacted@{m.group(1)}", text)
    text = EMAIL.sub(lambda m: m.group(0) if m.group(0).startswith("upi.redacted@") else f"redacted@{m.group(1)}", text)
    text = ACCOUNT.sub("account number [redacted]", text)
    text = OTP.sub("OTP [redacted]", text)
    text = AADHAAR.sub("[aadhaar]", text)
    text = PAN.sub("[pan]", text)
    text = PHONE.sub("[phone]", text)
    return text


def load(paths: list[Path]) -> tuple[list[dict], dict]:
    rows, skipped = [], {"no_consent": 0, "unsure_or_bad_label": 0, "empty": 0, "example_row": 0, "duplicate": 0}
    seen = set()
    for p in paths:
        with p.open(encoding="utf-8-sig", newline="") as f:
            for r in csv.DictReader(f):
                text = (r.get("text") or "").strip()
                if not text:
                    skipped["empty"] += 1
                    continue
                if text.upper().startswith("EXAMPLE ROW"):
                    skipped["example_row"] += 1
                    continue
                if (r.get("consent") or "").strip().lower() not in ("yes", "y", "true", "1"):
                    skipped["no_consent"] += 1
                    continue
                label = LABELS.get((r.get("label") or "").strip().lower())
                if label is None:
                    skipped["unsure_or_bad_label"] += 1
                    continue
                clean = redact(text)
                key = hashlib.sha1(re.sub(r"[^a-z0-9]+", " ", clean.lower()).encode()).hexdigest()
                if key in seen:
                    skipped["duplicate"] += 1
                    continue
                seen.add(key)
                rows.append({"text": clean, "label": label, "source": "real", "family": "real",
                             "group": f"real#{(r.get('source') or 'unknown').strip().lower()}",
                             "channel": (r.get("channel") or "other").strip().lower(),
                             "id": (r.get("id") or "").strip(), "evidence": (r.get("evidence") or "").strip()})
    return rows, skipped


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("csv", nargs="+")
    ap.add_argument("--test-share", type=float, default=0.5)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--out", default=str(OUT))
    a = ap.parse_args(argv)
    paths = [Path(p) for p in a.csv if not p.endswith("offers_template.csv")]
    if not paths:
        sys.exit("Give one or more labelled CSV files (not the template).")
    rows, skipped = load(paths)
    rng = random.Random(a.seed)
    test, train = [], []
    for label in (0, 1):
        group = [r for r in rows if r["label"] == label]
        rng.shuffle(group)
        k = round(len(group) * a.test_share)
        test += group[:k]
        train += group[k:]
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    for name, part in (("test", test), ("train", train)):
        with (out / f"{name}.jsonl").open("w", encoding="utf-8") as f:
            for r in part:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
    n_scam = sum(r["label"] for r in rows)
    print(f"imported {len(rows)} offers ({n_scam} scam, {len(rows) - n_scam} genuine): "
          f"{len(test)} test, {len(train)} train -> {out}")
    print("skipped:", {k: v for k, v in skipped.items() if v})
    if rows and min(n_scam, len(rows) - n_scam) < 20:
        print("note: fewer than 20 offers of one label, so treat the real-offer metrics as very rough.")
    return len(rows)


if __name__ == "__main__":
    main()
