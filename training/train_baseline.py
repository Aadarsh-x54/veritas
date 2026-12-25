"""Train the TF-IDF + logistic regression classifier (class-weighted for imbalance, India rows weighted 3x).

Usage: python training/train_baseline.py
"""
from __future__ import annotations

import joblib
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score
from sklearn.pipeline import FeatureUnion, Pipeline

import numpy as np

from common import MODEL, load_split

INDIA_WEIGHT = 3.0  # India-specific rows (template, LLM-written, real) count 3x against EMSCAD


def build() -> Pipeline:
    feats = FeatureUnion([
        ("word", TfidfVectorizer(ngram_range=(1, 2), min_df=2, max_features=150_000, sublinear_tf=True,
                                 strip_accents="unicode", lowercase=True)),
        ("char", TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), min_df=3, max_features=150_000,
                                 sublinear_tf=True, lowercase=True)),
    ])
    # C=16 and India-specific rows weighted 3x won on validation (reports/experiments.md)
    from sklearn.preprocessing import FunctionTransformer
    from veritas.rules import mask_denials_batch
    clf = LogisticRegression(C=16.0, class_weight="balanced", max_iter=3000, solver="liblinear")
    # "denials" first: denied fee/document requests become one marker token (see rules.mask_denials)
    return Pipeline([("denials", FunctionTransformer(mask_denials_batch)), ("features", feats), ("clf", clf)])


def main():
    train, val = load_split("train"), load_split("val")
    india_weight = np.where((train.source != "emscad").values, INDIA_WEIGHT, 1.0)
    pipe = build().fit(train.text.tolist(), train.label.values, clf__sample_weight=india_weight)
    p = pipe.predict_proba(val.text.tolist())[:, 1]
    print(f"validation average precision: {average_precision_score(val.label, p):.3f}")
    MODEL.mkdir(exist_ok=True)
    joblib.dump(pipe, MODEL / "baseline.joblib", compress=3)
    print("saved", MODEL / "baseline.joblib")


if __name__ == "__main__":
    main()
