"""The real-offer importer: consent, labels, redaction that keeps rule signals, dedupe and split."""
import csv
import json

from veritas.rules import run_rules

import importlib.util, pathlib
spec = importlib.util.spec_from_file_location(
    "import_real_offers", pathlib.Path(__file__).resolve().parents[1] / "training/import_real_offers.py")
imp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(imp)


def test_redaction_keeps_signals_but_hides_people():
    text = ("Hi Priya, I am from TCS HR, mail me at priya.hr.tcs@gmail.com or call +91 98765 43210. "
            "Pay Rs 999 to tcshr22@ybl. Aadhaar 1234 5678 9012, PAN ABCDE1234F, account no 123456789012.")
    out = imp.redact(text)
    for secret in ("priya.hr.tcs", "98765", "tcshr22", "1234 5678 9012", "ABCDE1234F", "123456789012"):
        assert secret not in out
    rules = {f.rule for f in run_rules(out)}
    assert {"free_email_company", "payment_channel"} <= rules


def test_import_filters_dedupes_and_splits(tmp_path):
    path = tmp_path / "batch.csv"
    rows = [
        ["id", "text", "label", "channel", "source", "date_received", "evidence", "consent", "notes"],
        ["e", "EXAMPLE ROW - delete me", "scam", "", "", "", "", "yes", ""],
        ["1", "Pay the registration fee of Rs 999 now to confirm joining.", "scam", "whatsapp", "friend", "", "fee", "yes", ""],
        ["2", "Pay the registration fee of Rs 999 now to confirm joining.", "scam", "whatsapp", "friend", "", "dup", "yes", ""],
        ["3", "Your interview with our team is on Monday at 10 am.", "genuine", "email", "self", "", "joined", "yes", ""],
        ["4", "Something odd about this one.", "unsure", "sms", "self", "", "", "yes", ""],
        ["5", "Send Rs 500 security deposit today.", "scam", "sms", "self", "", "fee", "no", ""],
        ["6", "Thanks for applying, we will call you for a technical round.", "genuine", "email", "self", "", "hr", "yes", ""],
        ["7", "Like YouTube videos and earn Rs 150 per task.", "scam", "telegram", "advisory", "", "task", "yes", ""],
    ]
    with path.open("w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows(rows)
    n = imp.main([str(path), "--out", str(tmp_path / "out")])
    assert n == 4  # example, duplicate, unsure and no-consent rows are dropped
    test = [json.loads(l) for l in (tmp_path / "out/test.jsonl").open()]
    train = [json.loads(l) for l in (tmp_path / "out/train.jsonl").open()]
    assert len(test) + len(train) == 4 and {r["label"] for r in test} == {0, 1}
