import json
from pathlib import Path

import pytest

from conftest import ROOT, SAMPLES
from veritas.classifier import BaselineClassifier, load_classifier
from veritas.scoring import Blend, sigmoid

MODEL = ROOT / "model"


def test_classifier_loads_and_predicts():
    clf = load_classifier(MODEL)
    probs = clf.predict_proba(["Pay registration fee of Rs 999 on UPI now", "Your interview is on Monday."])
    assert len(probs) == 2 and all(0 <= p <= 1 for p in probs)


def test_baseline_can_be_forced():
    clf = load_classifier(MODEL, prefer="baseline")
    assert isinstance(clf, BaselineClassifier)


def test_missing_model_dir_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_classifier(tmp_path, prefer="baseline")


def test_blend_file_is_valid_and_monotonic():
    d = json.loads((MODEL / "blend.json").read_text())
    blend = Blend.load(MODEL / "blend.json")
    assert d["a"] >= 0 and all(w >= 0 for w in d["weights"].values())
    assert 0 < blend.t_suspicious < blend.t_scam <= 100
    # more rules never lowers the score
    assert blend.z(0.3, {"fee_request"}) >= blend.z(0.3, set())


def test_verdict_bands():
    b = Blend(t_suspicious=30, t_scam=70)
    assert b.verdict(10) == "Likely genuine" and b.verdict(30) == "Suspicious" and b.verdict(70) == "Likely scam"
    assert abs(sigmoid(0) - 0.5) < 1e-9


def test_samples_end_to_end():
    from veritas.analyzer import Analyzer
    a = Analyzer(MODEL)
    for f in sorted(SAMPLES.glob("*.txt")):
        r = a.analyze(f.read_text())
        if f.name.startswith("scam_"):
            assert r["verdict"] == "Likely scam", (f.name, r["score"])
        else:
            assert r["verdict"] == "Likely genuine", (f.name, r["score"])
