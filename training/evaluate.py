"""Evaluate classifier and final blended score on the held-out test split.

Writes reports/metrics.md, reports/metrics.json and reports/confusion_matrix.png.
Usage: python training/evaluate.py
"""
from __future__ import annotations

import json
from datetime import date

import matplotlib
import numpy as np
from sklearn.metrics import confusion_matrix, precision_recall_fscore_support, roc_auc_score

from common import MODEL, REPORTS, load_split
from veritas.classifier import load_classifier
from veritas.rules import RULE_IDS, RULE_INFO, rule_vector, run_rules
from veritas.scoring import Blend

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402


def prf(y, pred):
    p, r, f, _ = precision_recall_fscore_support(y, pred, average="binary", zero_division=0)
    tn, fp, fn, tp = confusion_matrix(y, pred, labels=[0, 1]).ravel()
    return {"precision": round(float(p), 3), "recall": round(float(r), 3), "f1": round(float(f), 3),
            "tp": int(tp), "fp": int(fp), "fn": int(fn), "tn": int(tn), "n": int(len(y))}


def plot_cm(cm, title, path):
    fig, ax = plt.subplots(figsize=(4.2, 3.8), dpi=160)
    fig.patch.set_facecolor("#F7F5F0")
    ax.imshow(cm, cmap=matplotlib.colors.LinearSegmentedColormap.from_list("v", ["#F7F5F0", "#1F3D2B"]))
    labels = ["Genuine", "Scam"]
    ax.set_xticks([0, 1], labels), ax.set_yticks([0, 1], labels)
    ax.set_xlabel("Predicted"), ax.set_ylabel("Actual")
    for i in range(2):
        for j in range(2):
            ax.text(j, i, f"{cm[i, j]:,}", ha="center", va="center",
                    color="#F7F5F0" if cm[i, j] > cm.max() / 2 else "#141414", fontsize=12)
    ax.set_title(title, fontsize=10, color="#141414")
    for s in ax.spines.values():
        s.set_color("#E4E0D8")
    fig.tight_layout()
    fig.savefig(path, facecolor=fig.get_facecolor())
    plt.close(fig)


def main():
    test = load_split("test")
    blend = Blend.load(MODEL / "blend.json")
    clf = load_classifier(MODEL, prefer={"tfidf-logreg": "baseline", "tfidf+minilm": "ensemble"}.get(
        blend.classifier, "transformer"))
    texts = test.text.tolist()
    p = np.array(clf.predict_proba(texts))
    flags = [run_rules(t) for t in texts]
    scores = np.array([blend.score(pi, f) for pi, f in zip(p, flags)])
    R = np.array([rule_vector(f) for f in flags])
    y = test.label.values

    results = {"date": str(date.today()), "classifier": clf.name, "blend": blend.to_dict(), "slices": {}}
    slices = {"All test data": np.ones(len(y), bool),
              "EMSCAD test (public postings)": (test.source == "emscad").values,
              "Synthetic India held-out (unseen templates)": (test.source != "emscad").values}
    for name, m in slices.items():
        results["slices"][name] = {
            "classifier_only_p>=0.5": prf(y[m], p[m] >= 0.5),
            f"final_score>={blend.t_suspicious}_(Suspicious_or_worse)": prf(y[m], scores[m] >= blend.t_suspicious),
            f"final_score>={blend.t_scam}_(Likely_scam)": prf(y[m], scores[m] >= blend.t_scam),
            "rules_only_any_high_severity": prf(y[m], np.array([any(f.severity == "high" for f in fl)
                                                                for fl, keep in zip(flags, m) if keep])),
            "roc_auc_final": round(float(roc_auc_score(y[m], scores[m])), 3),
        }
    rule_rates = {r: {"scam_hit_rate": round(float(R[y == 1, i].mean()), 3),
                      "genuine_hit_rate": round(float(R[y == 0, i].mean()), 3)}
                  for i, r in enumerate(RULE_IDS)}
    syn = (test.source != "emscad").values
    rule_rates_syn = {r: {"scam_hit_rate": round(float(R[syn & (y == 1), i].mean()), 3),
                          "genuine_hit_rate": round(float(R[syn & (y == 0), i].mean()), 3)}
                      for i, r in enumerate(RULE_IDS)}
    results["rule_hit_rates_all"], results["rule_hit_rates_synthetic"] = rule_rates, rule_rates_syn

    # external test set: offers written by an LLM (different generator, never used for training or tuning)
    ext_path = MODEL.parent / "data/synthetic/synthetic_offers_llm.jsonl"
    if ext_path.exists():
        import pandas as pd
        ext_all = pd.read_json(ext_path, lines=True)
        if "ext_split" not in ext_all:
            ext_all["ext_split"] = "holdout"
        names = {"holdout": "LLM-written offers, held-out half (external, never trained on or studied)",
                 "dev": "LLM-written offers, dev half (studied to fix rules; not a fair test)"}
        for part in ("holdout", "dev"):
            ext = ext_all[ext_all.ext_split == part]
            if ext.empty:
                continue
            ep = np.array(clf.predict_proba(ext.text.tolist()))
            efl = [run_rules(t) for t in ext.text]
            es = np.array([blend.score(pi, f) for pi, f in zip(ep, efl)])
            ey = ext.label.values
            results["slices"][names[part]] = {
                "classifier_only_p>=0.5": prf(ey, ep >= 0.5),
                f"final_score>={blend.t_suspicious}_(Suspicious_or_worse)": prf(ey, es >= blend.t_suspicious),
                f"final_score>={blend.t_scam}_(Likely_scam)": prf(ey, es >= blend.t_scam),
                "rules_only_any_high_severity": prf(ey, np.array([any(f.severity == "high" for f in fl) for fl in efl])),
                "roc_auc_final": round(float(roc_auc_score(ey, es)), 3),
            }
        results["external_generator"] = sorted(ext_all.generator.unique()) if "generator" in ext_all else ["unknown"]

    real_path = MODEL.parent / "data/real/processed/test.jsonl"
    if real_path.exists():
        import pandas as pd
        real = pd.read_json(real_path, lines=True)
        if len(real) and real.label.nunique() == 2:
            rp = np.array(clf.predict_proba(real.text.tolist()))
            rfl = [run_rules(t) for t in real.text]
            rs = np.array([blend.score(pi, f) for pi, f in zip(rp, rfl)])
            ry = real.label.values
            results["slices"]["Real offers, test half (hand-labelled)"] = {
                "classifier_only_p>=0.5": prf(ry, rp >= 0.5),
                f"final_score>={blend.t_suspicious}_(Suspicious_or_worse)": prf(ry, rs >= blend.t_suspicious),
                f"final_score>={blend.t_scam}_(Likely_scam)": prf(ry, rs >= blend.t_scam),
                "rules_only_any_high_severity": prf(ry, np.array([any(f.severity == "high" for f in fl) for fl in rfl])),
                "roc_auc_final": round(float(roc_auc_score(ry, rs)), 3),
            }

    REPORTS.mkdir(exist_ok=True)
    (REPORTS / "metrics.json").write_text(json.dumps(results, indent=2))
    cm = confusion_matrix(y, scores >= blend.t_suspicious, labels=[0, 1])
    plot_cm(cm, f"Final score >= {blend.t_suspicious}, all test data", REPORTS / "confusion_matrix.png")
    cm_syn = confusion_matrix(y[syn], scores[syn] >= blend.t_suspicious, labels=[0, 1])
    plot_cm(cm_syn, "Synthetic India held-out", REPORTS / "confusion_matrix_synthetic.png")

    # ---------------- markdown -----------------
    key = f"final_score>={blend.t_suspicious}_(Suspicious_or_worse)"
    lines = [
        "# Veritas evaluation", "",
        f"Generated {results['date']} by `training/evaluate.py`. Classifier: **{clf.name}**.", "",
        "The **operating point** is the final blended score at or above "
        f"**{blend.t_suspicious}** (verdict *Suspicious* or *Likely scam*). That threshold was chosen on the "
        "validation split for scam recall of at least 0.90 on every source slice; nothing in this report was used for training or tuning.", "",
        "## Headline", "",
        "| Slice | Precision | Recall (scam) | F1 | ROC AUC | n |", "|---|---|---|---|---|---|",
    ]
    for name, s in results["slices"].items():
        m = s[key]
        lines.append(f"| {name} | {m['precision']:.3f} | **{m['recall']:.3f}** | {m['f1']:.3f} | "
                     f"{s['roc_auc_final']:.3f} | {m['n']:,} |")
    lines += ["", "## Confusion matrix (operating point, all test data)", "",
              "| | Predicted genuine | Predicted scam |", "|---|---|---|",
              f"| **Actual genuine** | {cm[0, 0]:,} | {cm[0, 1]:,} |",
              f"| **Actual scam** | {cm[1, 0]:,} | {cm[1, 1]:,} |", "",
              "![Confusion matrix](confusion_matrix.png) ![Synthetic held-out](confusion_matrix_synthetic.png)", "",
              "## Every operating point, every slice", "",
              "| Slice | Method | Precision | Recall | F1 | TP | FP | FN | TN |", "|---|---|---|---|---|---|---|---|---|"]
    for name, s in results["slices"].items():
        for method, m in s.items():
            if method == "roc_auc_final":
                continue
            lines.append(f"| {name} | `{method}` | {m['precision']:.3f} | {m['recall']:.3f} | {m['f1']:.3f} | "
                         f"{m['tp']} | {m['fp']} | {m['fn']} | {m['tn']} |")
    lines += ["", "## Rule hit rates on the synthetic India held-out set", "",
              "| Rule | Hits on scams | Hits on genuine offers |", "|---|---|---|"]
    for r, v in rule_rates_syn.items():
        lines.append(f"| {RULE_INFO[r]['title']} (`{r}`) | {v['scam_hit_rate']:.1%} | {v['genuine_hit_rate']:.1%} |")
    lines += ["", "## Blend parameters", "", "```", blend.to_dict()["formula"],
              f"a = {blend.a}, b = {blend.b}"] + [f"w[{r}] = {w}" for r, w in blend.weights.items()] + [
              f"thresholds: suspicious >= {blend.t_suspicious}, scam >= {blend.t_scam}", "```", "",
              "## Reading these numbers honestly", "",
              "* The synthetic held-out set uses phrasing skeletons that were never seen in training, but it was "
              "made by the same generator, so it is easier than real-world messages. Treat it as a sanity check "
              "for India-specific patterns, not as a field accuracy figure.",
              "* EMSCAD postings are mostly US job ads from 2012-2014; its scams rarely look like Indian "
              "WhatsApp or Telegram scams. Its numbers show how the model handles long-form postings.",
              "* After the first evaluation round, a held-out genuine interview-invite skeleton was flagged by the "
              "baseline, which exposed too few short genuine emails in the generator. Four short-email genuine "
              "skeletons and two short scam hooks were added and the data was re-split. The test set was therefore "
              "looked at once during development.",
              "* **The LLM-written offers are the most honest number here.** 120 offers were written by Qwen2.5-1.5B "
              "from short briefs (`training/generate_synthetic_ollama.py`), labels fixed by the brief, and split 60/60. "
              "The *dev* half was studied once to find rule gaps (two phrasings were added); the *held-out* half was "
              "never looked at and is the external figure to quote. The style differs from the training data "
              "(placeholders such as [Company Name], emoji, generic corporate tone), and the 1.5B model does not "
              "always follow its brief: in the dev half about 4 of 30 'scam' messages contain no scam signal at all, "
              "so recall there is understated somewhat.",
              "* No real Indian scam messages with verified labels were available. Collecting and labelling a few "
              "hundred (e.g. from cybercrime.gov.in reports) is the most valuable next step.", ""]
    (REPORTS / "metrics.md").write_text("\n".join(lines))
    print("\n".join(lines[:16]))


if __name__ == "__main__":
    main()
