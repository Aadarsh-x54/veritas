"""Classifier loading. Prefers the fine-tuned transformer when present, else the TF-IDF baseline."""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Protocol, Sequence

DEFAULT_MODEL_DIR = Path(os.environ.get("VERITAS_MODEL_DIR", Path(__file__).resolve().parents[2] / "model"))


class Classifier(Protocol):
    name: str

    def predict_proba(self, texts: Sequence[str]) -> list[float]: ...


class BaselineClassifier:
    """TF-IDF (word + character n-grams) + class-weighted logistic regression."""

    def __init__(self, path: Path):
        import joblib

        self.pipeline = joblib.load(path)
        self.name = "tfidf-logreg"

    def predict_proba(self, texts):
        return [float(p) for p in self.pipeline.predict_proba(list(texts))[:, 1]]


class TransformerClassifier:
    """Fine-tuned sequence classifier saved with save_pretrained()."""

    def __init__(self, path: Path, max_length: int = 256):
        import torch
        from transformers import AutoModelForSequenceClassification, AutoTokenizer

        torch.set_num_threads(max(1, os.cpu_count() or 1))
        self.torch = torch
        self.tokenizer = AutoTokenizer.from_pretrained(path)
        self.model = AutoModelForSequenceClassification.from_pretrained(path).eval()
        self.max_length = max_length
        meta = path / "veritas_meta.json"
        base = json.loads(meta.read_text()).get("base_model", "transformer") if meta.exists() else "transformer"
        self.name = f"{base}-finetuned"

    def predict_proba(self, texts, batch_size: int = 16):
        out: list[float] = []
        texts = list(texts)
        with self.torch.inference_mode():
            for i in range(0, len(texts), batch_size):
                enc = self.tokenizer(texts[i:i + batch_size], truncation=True, max_length=self.max_length,
                                     padding=True, return_tensors="pt")
                probs = self.torch.softmax(self.model(**enc).logits, dim=-1)[:, 1]
                out.extend(float(p) for p in probs)
        return out


class EnsembleClassifier:
    """Logit average of the TF-IDF baseline and a MiniLM sentence-embedding head (see training/experiments.py)."""

    def __init__(self, model_dir: Path):
        import joblib
        from sentence_transformers import SentenceTransformer

        meta = json.loads((model_dir / "ensemble" / "ensemble.json").read_text())
        self.w = float(meta["minilm_weight"])
        self.tfidf = BaselineClassifier(model_dir / "baseline.joblib")
        self.head = joblib.load(model_dir / "ensemble" / "minilm_head.joblib")
        self.encoder = SentenceTransformer(meta["minilm_model"], device="cpu")
        self.encoder.max_seq_length = 256
        self.name = "tfidf+minilm"

    def predict_proba(self, texts):
        import numpy as np

        texts = list(texts)
        pt = np.clip(np.array(self.tfidf.predict_proba(texts)), 1e-4, 1 - 1e-4)
        emb = self.encoder.encode(texts, batch_size=32, show_progress_bar=False, normalize_embeddings=True)
        pm = np.clip(self.head.predict_proba(emb)[:, 1], 1e-4, 1 - 1e-4)
        z = (1 - self.w) * np.log(pt / (1 - pt)) + self.w * np.log(pm / (1 - pm))
        return [float(x) for x in 1 / (1 + np.exp(-z))]


def load_classifier(model_dir: Path | str = DEFAULT_MODEL_DIR, prefer: str | None = None) -> Classifier:
    """Load the classifier. ``prefer`` (or $VERITAS_CLASSIFIER): 'ensemble', 'transformer' or 'baseline'."""
    model_dir = Path(model_dir)
    prefer = (prefer or os.environ.get("VERITAS_CLASSIFIER", "auto")).lower()
    if prefer in ("auto", "ensemble") and (model_dir / "ensemble" / "ensemble.json").exists():
        try:
            return EnsembleClassifier(model_dir)
        except Exception:  # noqa: BLE001 - sentence-transformers missing: fall back
            if prefer == "ensemble":
                raise
    tdir = model_dir / "transformer"
    if prefer in ("auto", "transformer") and (tdir / "config.json").exists():
        try:
            return TransformerClassifier(tdir)
        except Exception:  # noqa: BLE001 - fall back to the baseline if torch is unavailable
            if prefer == "transformer":
                raise
    bpath = model_dir / "baseline.joblib"
    if not bpath.exists():
        raise FileNotFoundError(f"No classifier found in {model_dir}. Run `make train` first.")
    return BaselineClassifier(bpath)
