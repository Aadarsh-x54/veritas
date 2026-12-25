"""The full pipeline: rules + classifier + calibrated blend + grounded explanation."""
from __future__ import annotations

import threading
from pathlib import Path

from .classifier import DEFAULT_MODEL_DIR, load_classifier
from .explain import explain
from .rules import normalize, run_rules
from .scoring import Blend

MAX_CHARS = 20_000


class Analyzer:
    def __init__(self, model_dir: Path | str = DEFAULT_MODEL_DIR):
        self.model_dir = Path(model_dir)
        blend_path = self.model_dir / "blend.json"
        self.blend = Blend.load(blend_path) if blend_path.exists() else Blend()
        # Load the classifier the blend was fitted for, so its weights and thresholds stay valid.
        # $VERITAS_CLASSIFIER still overrides this.
        fitted_for = {"tfidf-logreg": "baseline", "tfidf+minilm": "ensemble"}.get(self.blend.classifier) or (
            "transformer" if self.blend.classifier.endswith("-finetuned") else None)
        self.classifier = load_classifier(self.model_dir, prefer=None if not fitted_for else
                                          __import__("os").environ.get("VERITAS_CLASSIFIER", fitted_for))

    def analyze(self, text: str, llm=None) -> dict:
        text = normalize((text or "").replace("\r\n", "\n")).strip()[:MAX_CHARS]
        flags = run_rules(text)
        p = self.classifier.predict_proba([text])[0]
        score = self.blend.score(p, flags)
        verdict = self.blend.verdict(score)
        explanation = explain(text, verdict, score, flags, llm=llm)
        return {
            "score": score,
            "verdict": verdict,
            "verdict_key": verdict.lower().replace(" ", "_"),
            "classifier_probability": round(p, 4),
            "flags": [f.to_dict() for f in flags],
            "explanation": explanation,
            "text": text,
            "model": {"classifier": self.classifier.name,
                      "thresholds": {"suspicious": self.blend.t_suspicious, "scam": self.blend.t_scam}},
        }


_lock = threading.Lock()
_instance: Analyzer | None = None


def get_analyzer() -> Analyzer:
    global _instance
    with _lock:
        if _instance is None:
            _instance = Analyzer()
        return _instance
