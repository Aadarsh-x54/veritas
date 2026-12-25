# Classifier experiments (validation split only)

Train rows: 13,495 (1,346 India-specific); validation rows: 2,947 (344 India-specific). Selection score = mean of the two average precisions.

| Variant | AP all | AP India-specific | Selection score |
|---|---|---|---|
| `tfidf-C16-india-x3` **(chosen)** | 0.9322 | 0.9197 | 0.9259 |
| `tfidf-C4-india-x3` | 0.9282 | 0.9229 | 0.9255 |
| `tfidf-C1-india-x3` | 0.9196 | 0.9295 | 0.9245 |
| `ens-0.2` | 0.9226 | 0.9079 | 0.9153 |
| `tfidf-C16` | 0.9251 | 0.9024 | 0.9138 |
| `tfidf-C4` | 0.9186 | 0.9001 | 0.9093 |
| `tfidf-C1` | 0.9099 | 0.9052 | 0.9075 |
| `ens-0.35` | 0.9106 | 0.8962 | 0.9034 |
| `ens-0.5` | 0.8878 | 0.8791 | 0.8834 |
| `minilm` | 0.7107 | 0.8241 | 0.7674 |

Best TF-IDF variant: `tfidf-C16-india-x3` (saved as `model/baseline.joblib`).
Ensembles average the logits of that variant and the MiniLM head; w is the MiniLM weight.
