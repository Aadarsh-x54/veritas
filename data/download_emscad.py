"""Download the EMSCAD 'Real or Fake Job Posting Prediction' dataset (CC0).

Tries the Kaggle CLI first (needs ~/.kaggle/kaggle.json), then a public GitHub mirror of the same
file. The file is checked for the expected shape (17,880 rows, 866 fraudulent).
"""
import csv
import io
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

OUT = Path(__file__).resolve().parent / "raw" / "fake_job_postings.csv"
MIRROR = "https://raw.githubusercontent.com/abbylmm/fake_job_posting/main/data/fake_job_postings.csv"


def valid(path: Path) -> bool:
    csv.field_size_limit(10**9)
    with path.open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    fraud = sum(r["fraudulent"] == "1" for r in rows)
    print(f"{len(rows)} rows, {fraud} fraudulent")
    return len(rows) == 17880 and fraud == 866


def main():
    OUT.parent.mkdir(parents=True, exist_ok=True)
    try:
        subprocess.run(["kaggle", "datasets", "download", "-d", "shivamb/real-or-fake-fake-jobposting-prediction",
                        "-p", str(OUT.parent)], check=True)
        z = OUT.parent / "real-or-fake-fake-jobposting-prediction.zip"
        with zipfile.ZipFile(z) as zf:
            OUT.write_bytes(zf.read("fake_job_postings.csv"))
        z.unlink()
    except Exception as e:  # noqa: BLE001
        print(f"Kaggle download unavailable ({e}); using the GitHub mirror")
        with urllib.request.urlopen(MIRROR, timeout=120) as r:
            OUT.write_bytes(r.read())
    if not valid(OUT):
        sys.exit("Downloaded file does not match the expected EMSCAD shape")
    print("saved", OUT)


if __name__ == "__main__":
    main()
