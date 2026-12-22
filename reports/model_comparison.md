# Classifier comparison: TF-IDF baseline vs fine-tuned DistilRoBERTa

Run on 2026-12-22. The model was chosen on the **validation** split only; the test split was used afterwards
to report numbers, not to choose.

## Setup

| | TF-IDF + logistic regression (baseline) | DistilRoBERTa fine-tune |
|---|---|---|
| Input | whole posting, word 1–2-grams + char 3–5-grams | first 192 tokens |
| Training rows | 13,376 (all) | 5,211 (all 1,211 scams + 4,000 sampled genuine) |
| Imbalance handling | class-weighted loss | downsampling + inverse-frequency weighted cross-entropy |
| Training | ~2 min on CPU | 2 epochs, ~60 min on a 2-core CPU |

## Validation (used for the decision)

Average precision (area under the precision–recall curve) of the classifier alone:

| Classifier | All | EMSCAD | Synthetic India |
|---|---|---|---|
| **TF-IDF baseline** | **0.963** | **0.934** | **0.991** |
| DistilRoBERTa | 0.865 | 0.772 | 0.952 |
| Ensemble (logit average, 20% transformer) | 0.947 | 0.922 | 0.968 |
| Ensemble (35% transformer) | 0.928 | 0.898 | 0.961 |
| Ensemble (50% transformer) | 0.915 | 0.875 | 0.958 |

**Decision:** keep the TF-IDF baseline as the default. Every ensemble is worse than the baseline alone.

## Test (for the record), full system at its Suspicious threshold

| Classifier in the blend | Slice | Precision | Recall | F1 |
|---|---|---|---|---|
| TF-IDF baseline | All test data | 0.905 | 0.958 | 0.930 |
| DistilRoBERTa | All test data | 0.687 | 0.862 | 0.765 |
| TF-IDF baseline | EMSCAD | 0.790 | 0.883 | 0.834 |
| DistilRoBERTa | EMSCAD | 0.455 | 0.898 | 0.604 |
| TF-IDF baseline | Synthetic India | 0.974 | 1.000 | 0.987 |
| DistilRoBERTa | Synthetic India | 0.990 | 0.842 | 0.910 |

## Why the transformer lost, and what would change it

* **Truncation.** EMSCAD postings are long; at 192 tokens the model sees the title, location and part of the
  company profile, but often not the description or requirements where fraud signals sit. TF-IDF sees everything.
* **Less data.** CPU time forced downsampling to 5,211 rows; the baseline used all 13,376.
* **Short training.** Two epochs on CPU, no hyper-parameter search.

Worth trying on a GPU: `--max-length 512 --max-genuine 0 --epochs 3`, or chunking long postings and pooling.
To use the transformer anyway: `VERITAS_CLASSIFIER=transformer python training/fit_blend.py && make eval`, then run
the API with `VERITAS_CLASSIFIER=transformer`.
