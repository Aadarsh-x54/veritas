"""Fit the calibrated blend of classifier probability and rule hits on the validation split.

Model:  z = a * logit(p_clf) + sum_r w_r * hit_r + b,  score = 100 * sigmoid(z)
Fit:    weighted logistic loss + L2, with bounds a >= 0, w_r >= 0 (L-BFGS-B).
Weights: each (source, label) cell gets equal total weight, so the score reads as balanced
         odds and the small India-style synthetic set counts as much as EMSCAD.
Threshold: T_suspicious = highest integer in [15, 60] giving validation scam recall >= 0.90
           on every source slice. Rule weights are bounded below by 0.25.

Usage: python training/fit_blend.py                     # baseline classifier (the default)
       VERITAS_CLASSIFIER=transformer python training/fit_blend.py
"""
from __future__ import annotations

import json

import numpy as np
from scipy.optimize import minimize

from common import MODEL, load_split
from veritas.classifier import load_classifier
from veritas.rules import RULE_IDS, rule_vector, run_rules
from veritas.scoring import Blend

L2 = 0.05
RECALL_TARGET = 0.90
MIN_RULE_WEIGHT = 0.25  # every rule shown to the user must raise the score a little


def features(texts, clf):
    p = np.clip(np.array(clf.predict_proba(texts)), 1e-4, 1 - 1e-4)
    lp = np.log(p / (1 - p))
    R = np.array([rule_vector(run_rules(t)) for t in texts], dtype=float)
    return lp, R


def main():
    val = load_split("val")
    import os
    default = "ensemble" if (MODEL / "ensemble" / "ensemble.json").exists() else "baseline"
    clf = load_classifier(MODEL, prefer=os.environ.get("VERITAS_CLASSIFIER", default))
    print("classifier:", clf.name)
    lp, R = features(val.text.tolist(), clf)
    y = val.label.values.astype(float)
    cell = val.source.astype(str) + "_" + val.label.astype(str)
    sw = cell.map(1.0 / cell.value_counts()).values
    sw = sw / sw.sum() * len(sw)

    X = np.column_stack([lp, R])

    def loss(theta):
        w, b = theta[:-1], theta[-1]
        z = X @ w + b
        ll = sw * (np.logaddexp(0, z) - y * z)
        grad_z = sw * (1 / (1 + np.exp(-z)) - y)
        reg = L2 * np.sum(w[1:] ** 2)
        g = np.concatenate([X.T @ grad_z + np.r_[0, 2 * L2 * w[1:]], [grad_z.sum()]])
        return ll.sum() + reg, g

    theta0 = np.r_[1.0, np.ones(len(RULE_IDS)) * 0.5, 0.0]
    bounds = [(0, None)] + [(MIN_RULE_WEIGHT, None)] * len(RULE_IDS) + [(None, None)]
    res = minimize(loss, theta0, jac=True, bounds=bounds, method="L-BFGS-B")
    a, w, b = float(res.x[0]), res.x[1:-1], float(res.x[-1])
    blend = Blend(a=round(a, 4), b=round(b, 4), weights={r: round(float(v), 4) for r, v in zip(RULE_IDS, w)},
                  classifier=clf.name)

    scores = np.array([round(100 / (1 + np.exp(-(a * l + r @ w + b)))) for l, r in zip(lp, R)])
    # recall must hold on every source slice (EMSCAD and synthetic India), not just on average
    slices = [val.source.values == s for s in val.source.unique()]
    t_susp = 15
    for t in range(60, 14, -1):
        if all((scores[m & (y == 1)] >= t).mean() >= RECALL_TARGET for m in slices):
            t_susp = t
            break
    blend.t_suspicious, blend.t_scam = int(t_susp), 70
    (MODEL / "blend.json").write_text(json.dumps(blend.to_dict(), indent=2))
    print(json.dumps(blend.to_dict(), indent=2))
    print(f"validation recall at T_suspicious={t_susp}: {(scores[y == 1] >= t_susp).mean():.3f}; "
          f"false-positive rate: {(scores[y == 0] >= t_susp).mean():.3f}")


if __name__ == "__main__":
    main()
