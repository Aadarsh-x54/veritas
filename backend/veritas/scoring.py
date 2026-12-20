"""Calibrated blend of classifier probability and rule hits.

    z     = a * logit(p_clf) + sum_r ( w_r * hit_r ) + b
    score = round(100 * sigmoid(z))

* p_clf  : classifier probability of "scam", clipped to [1e-4, 1 - 1e-4]
* hit_r  : 1 if rule r fired on the offer, else 0
* a, w_r : fitted on the validation split by L2-regularised logistic regression with the
           constraint a >= 0 and w_r >= 0.25 (a rule can only ever raise the risk)
* b      : intercept

Verdicts: score < T_suspicious -> "Likely genuine"; score < T_scam -> "Suspicious"; else "Likely scam".
T_suspicious is chosen on validation as the highest threshold with scam recall >= 0.90 on
every source slice (EMSCAD and synthetic India). Rule weights are bounded below by 0.25.
Parameters live in model/blend.json and are written by training/fit_blend.py.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path

from .rules import RULE_IDS, Flag

VERDICTS = ("Likely genuine", "Suspicious", "Likely scam")


def logit(p: float) -> float:
    p = min(max(p, 1e-4), 1 - 1e-4)
    return math.log(p / (1 - p))


def sigmoid(z: float) -> float:
    return 1 / (1 + math.exp(-z)) if z >= 0 else math.exp(z) / (1 + math.exp(z))


@dataclass
class Blend:
    a: float = 1.0
    b: float = 0.0
    weights: dict[str, float] = field(default_factory=lambda: {r: 1.0 for r in RULE_IDS})
    t_suspicious: int = 35
    t_scam: int = 70
    classifier: str = ""

    @classmethod
    def load(cls, path: Path) -> "Blend":
        d = json.loads(Path(path).read_text())
        return cls(a=d["a"], b=d["b"], weights=d["weights"], t_suspicious=d["thresholds"]["suspicious"],
                   t_scam=d["thresholds"]["scam"], classifier=d.get("classifier", ""))

    def to_dict(self) -> dict:
        return {"a": self.a, "b": self.b, "weights": self.weights, "classifier": self.classifier,
                "thresholds": {"suspicious": self.t_suspicious, "scam": self.t_scam},
                "formula": "score = round(100 * sigmoid(a * logit(p_clf) + sum(w_r * hit_r) + b))"}

    def z(self, p: float, rules_hit: set[str]) -> float:
        return self.a * logit(p) + sum(self.weights.get(r, 0.0) for r in rules_hit) + self.b

    def score(self, p: float, flags: list[Flag]) -> int:
        return int(round(100 * sigmoid(self.z(p, {f.rule for f in flags}))))

    def verdict(self, score: int) -> str:
        if score >= self.t_scam:
            return VERDICTS[2]
        if score >= self.t_suspicious:
            return VERDICTS[1]
        return VERDICTS[0]
