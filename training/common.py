"""Shared helpers for training scripts."""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
DATA = ROOT / "data/processed"
MODEL = ROOT / "model"
REPORTS = ROOT / "reports"


def load_split(name: str) -> pd.DataFrame:
    path = DATA / f"{name}.jsonl"
    if not path.exists():
        raise SystemExit(f"{path} missing - run `python training/prepare_data.py` first")
    return pd.read_json(path, lines=True)
