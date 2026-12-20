"""Train the TF-IDF + logistic regression baseline (class-weighted for imbalance).

Usage: python training/train_baseline.py
"""
from __future__ import annotations

import joblib
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score
from sklearn.pipeline import FeatureUnion, Pipeline

from common import MODEL, load_split


def build() -> Pipeline:
    feats = FeatureUnion([
        ("word", TfidfVectorizer(ngram_range=(1, 2), min_df=2, max_features=150_000, sublinear_tf=True,
                                 strip_accents="unicode", lowercase=True)),
        ("char", TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), min_df=3, max_features=150_000,
                                 sublinear_tf=True, lowercase=True)),
    ])
    clf = LogisticRegression(C=4.0, class_weight="balanced", max_iter=3000, solver="liblinear")
    return Pipeline([("features", feats), ("clf", clf)])


def main():
    train, val = load_split("train"), load_split("val")
    pipe = build().fit(train.text.tolist(), train.label.values)
    p = pipe.predict_proba(val.text.tolist())[:, 1]
    print(f"validation average precision: {average_precision_score(val.label, p):.3f}")
    MODEL.mkdir(exist_ok=True)
    joblib.dump(pipe, MODEL / "baseline.joblib", compress=3)
    print("saved", MODEL / "baseline.joblib")


if __name__ == "__main__":
    main()
