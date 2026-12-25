"""Compare classifier variants on the VALIDATION split only, and save the winner.

Variants
  tfidf-C{1,4,16}        TF-IDF (word 1-2 + char 3-5) + class-weighted logistic regression
  tfidf-C*-india-x3      same, with India-specific rows (synthetic + LLM-written + real) weighted 3x
  minilm                 sentence embeddings (all-MiniLM-L6-v2) + class-weighted logistic regression
  ens-w                  logit average of the best TF-IDF variant and minilm, w = MiniLM weight

Selection score = mean of validation average precision on (a) all rows and (b) India-specific rows, so
neither the large EMSCAD set nor the small India set can dominate. The test split and the external
held-out set are not touched here.

Usage: python training/experiments.py            # writes reports/experiments.md and saves the winner
"""
from __future__ import annotations

import json
import time

import joblib
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score

from common import MODEL, REPORTS, load_split
from train_baseline import build

MINILM = "sentence-transformers/all-MiniLM-L6-v2"


def logit(p):
    p = np.clip(p, 1e-4, 1 - 1e-4)
    return np.log(p / (1 - p))


def scores(y, p, india):
    ap_all = average_precision_score(y, p)
    ap_in = average_precision_score(y[india], p[india])
    return {"ap_all": round(float(ap_all), 4), "ap_india": round(float(ap_in), 4),
            "select": round(float((ap_all + ap_in) / 2), 4)}


def embed(model, texts, batch=64):
    return model.encode(texts, batch_size=batch, show_progress_bar=False, normalize_embeddings=True,
                        convert_to_numpy=True)


def main():
    t0 = time.time()
    train, val = load_split("train"), load_split("val")
    ytr, yva = train.label.values, val.label.values
    india_tr = (train.source != "emscad").values
    india_va = (val.source != "emscad").values
    results, preds = {}, {}

    pipe = build()
    feats = pipe.named_steps["features"]
    from veritas.rules import mask_denials_batch
    Xtr = feats.fit_transform(mask_denials_batch(train.text.tolist()))
    Xva = feats.transform(mask_denials_batch(val.text.tolist()))
    print(f"features ready ({Xtr.shape[1]:,} columns) in {time.time() - t0:.0f}s", flush=True)

    for C in (1.0, 4.0, 16.0):
        for weight in (1.0, 3.0):
            name = f"tfidf-C{C:g}" + ("-india-x3" if weight > 1 else "")
            sw = np.where(india_tr, weight, 1.0)
            clf = LogisticRegression(C=C, class_weight="balanced", max_iter=3000, solver="liblinear")
            clf.fit(Xtr, ytr, sample_weight=sw)
            p = clf.predict_proba(Xva)[:, 1]
            results[name], preds[name] = scores(yva, p, india_va), (p, clf, C, weight)
            print(name, results[name], flush=True)

    best_tfidf = max((k for k in results if k.startswith("tfidf")), key=lambda k: results[k]["select"])

    from sentence_transformers import SentenceTransformer
    st = SentenceTransformer(MINILM, device="cpu")
    st.max_seq_length = 256
    Etr, Eva = embed(st, train.text.tolist()), embed(st, val.text.tolist())
    print(f"embeddings ready in {time.time() - t0:.0f}s", flush=True)
    head = LogisticRegression(C=4.0, class_weight="balanced", max_iter=5000)
    head.fit(Etr, ytr, sample_weight=np.where(india_tr, preds[best_tfidf][3], 1.0))
    pm = head.predict_proba(Eva)[:, 1]
    results["minilm"] = scores(yva, pm, india_va)
    print("minilm", results["minilm"], flush=True)

    pt = preds[best_tfidf][0]
    for w in (0.2, 0.35, 0.5):
        pe = 1 / (1 + np.exp(-((1 - w) * logit(pt) + w * logit(pm))))
        results[f"ens-{w:g}"] = scores(yva, pe, india_va)
        print(f"ens-{w:g}", results[f"ens-{w:g}"], flush=True)

    winner = max(results, key=lambda k: results[k]["select"])
    print("winner:", winner, flush=True)

    # ---- save the winner -------------------------------------------------------------------
    _, clf, C, weight = preds[best_tfidf]
    # refit a proper pipeline with the winning settings (a hand-assembled one fails sklearn's fitted check)
    final = build()
    final.named_steps["clf"].set_params(C=C)
    final.fit(train.text.tolist(), ytr, clf__sample_weight=np.where(india_tr, weight, 1.0))
    joblib.dump(final, MODEL / "baseline.joblib", compress=3)  # best TF-IDF variant is always saved
    meta = {"tfidf_variant": best_tfidf, "C": C, "india_weight": weight, "winner": winner}
    ens = MODEL / "ensemble"
    if winner.startswith("ens-"):
        ens.mkdir(exist_ok=True)
        joblib.dump(head, ens / "minilm_head.joblib", compress=3)
        meta["minilm_weight"] = float(winner.split("-")[1])
        meta["minilm_model"] = MINILM
        (ens / "ensemble.json").write_text(json.dumps(meta, indent=2))
    elif ens.exists():
        (ens / "ensemble.json").unlink(missing_ok=True)

    lines = ["# Classifier experiments (validation split only)", "",
             f"Train rows: {len(train):,} ({int(india_tr.sum()):,} India-specific); validation rows: {len(val):,} "
             f"({int(india_va.sum()):,} India-specific). Selection score = mean of the two average precisions.", "",
             "| Variant | AP all | AP India-specific | Selection score |", "|---|---|---|---|"]
    for k, v in sorted(results.items(), key=lambda kv: -kv[1]["select"]):
        mark = " **(chosen)**" if k == winner else ""
        lines.append(f"| `{k}`{mark} | {v['ap_all']:.4f} | {v['ap_india']:.4f} | {v['select']:.4f} |")
    lines += ["", f"Best TF-IDF variant: `{best_tfidf}` (saved as `model/baseline.joblib`).",
              "Ensembles average the logits of that variant and the MiniLM head; w is the MiniLM weight.", ""]
    (REPORTS / "experiments.md").write_text("\n".join(lines))
    print("\n".join(lines))
    print(f"done in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
