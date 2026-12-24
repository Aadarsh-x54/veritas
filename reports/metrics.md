# Veritas evaluation

Generated 2026-12-24 by `training/evaluate.py`. Classifier: **tfidf-logreg**.

The **operating point** is the final blended score at or above **20** (verdict *Suspicious* or *Likely scam*). That threshold was chosen on the validation split for scam recall of at least 0.90 on every source slice; nothing in this report was used for training or tuning.

## Headline

| Slice | Precision | Recall (scam) | F1 | ROC AUC | n |
|---|---|---|---|---|---|
| All test data | 0.905 | **0.958** | 0.930 | 0.994 | 3,059 |
| EMSCAD test (public postings) | 0.790 | **0.883** | 0.834 | 0.989 | 2,604 |
| Synthetic India held-out (unseen templates) | 0.974 | **1.000** | 0.987 | 1.000 | 455 |
| LLM-written offers, held-out half (external, never trained on or studied) | 0.581 | **0.600** | 0.590 | 0.686 | 60 |
| LLM-written offers, dev half (studied to fix rules; not a fair test) | 0.722 | **0.867** | 0.788 | 0.824 | 60 |

## Confusion matrix (operating point, all test data)

| | Predicted genuine | Predicted scam |
|---|---|---|
| **Actual genuine** | 2,667 | 36 |
| **Actual scam** | 15 | 341 |

![Confusion matrix](confusion_matrix.png) ![Synthetic held-out](confusion_matrix_synthetic.png)

## Every operating point, every slice

| Slice | Method | Precision | Recall | F1 | TP | FP | FN | TN |
|---|---|---|---|---|---|---|---|---|
| All test data | `classifier_only_p>=0.5` | 0.968 | 0.770 | 0.858 | 274 | 9 | 82 | 2694 |
| All test data | `final_score>=20_(Suspicious_or_worse)` | 0.905 | 0.958 | 0.930 | 341 | 36 | 15 | 2667 |
| All test data | `final_score>=70_(Likely_scam)` | 0.994 | 0.876 | 0.931 | 312 | 2 | 44 | 2701 |
| All test data | `rules_only_any_high_severity` | 0.974 | 0.520 | 0.678 | 185 | 5 | 171 | 2698 |
| EMSCAD test (public postings) | `classifier_only_p>=0.5` | 0.918 | 0.789 | 0.849 | 101 | 9 | 27 | 2467 |
| EMSCAD test (public postings) | `final_score>=20_(Suspicious_or_worse)` | 0.790 | 0.883 | 0.834 | 113 | 30 | 15 | 2446 |
| EMSCAD test (public postings) | `final_score>=70_(Likely_scam)` | 0.979 | 0.727 | 0.834 | 93 | 2 | 35 | 2474 |
| EMSCAD test (public postings) | `rules_only_any_high_severity` | 0.000 | 0.000 | 0.000 | 0 | 2 | 128 | 2474 |
| Synthetic India held-out (unseen templates) | `classifier_only_p>=0.5` | 1.000 | 0.759 | 0.863 | 173 | 0 | 55 | 227 |
| Synthetic India held-out (unseen templates) | `final_score>=20_(Suspicious_or_worse)` | 0.974 | 1.000 | 0.987 | 228 | 6 | 0 | 221 |
| Synthetic India held-out (unseen templates) | `final_score>=70_(Likely_scam)` | 1.000 | 0.961 | 0.980 | 219 | 0 | 9 | 227 |
| Synthetic India held-out (unseen templates) | `rules_only_any_high_severity` | 0.984 | 0.811 | 0.889 | 185 | 3 | 43 | 224 |
| LLM-written offers, held-out half (external, never trained on or studied) | `classifier_only_p>=0.5` | 0.684 | 0.433 | 0.531 | 13 | 6 | 17 | 24 |
| LLM-written offers, held-out half (external, never trained on or studied) | `final_score>=20_(Suspicious_or_worse)` | 0.581 | 0.600 | 0.590 | 18 | 13 | 12 | 17 |
| LLM-written offers, held-out half (external, never trained on or studied) | `final_score>=70_(Likely_scam)` | 1.000 | 0.300 | 0.462 | 9 | 0 | 21 | 30 |
| LLM-written offers, held-out half (external, never trained on or studied) | `rules_only_any_high_severity` | 1.000 | 0.300 | 0.462 | 9 | 0 | 21 | 30 |
| LLM-written offers, dev half (studied to fix rules; not a fair test) | `classifier_only_p>=0.5` | 0.706 | 0.400 | 0.511 | 12 | 5 | 18 | 25 |
| LLM-written offers, dev half (studied to fix rules; not a fair test) | `final_score>=20_(Suspicious_or_worse)` | 0.722 | 0.867 | 0.788 | 26 | 10 | 4 | 20 |
| LLM-written offers, dev half (studied to fix rules; not a fair test) | `final_score>=70_(Likely_scam)` | 1.000 | 0.433 | 0.605 | 13 | 0 | 17 | 30 |
| LLM-written offers, dev half (studied to fix rules; not a fair test) | `rules_only_any_high_severity` | 1.000 | 0.367 | 0.537 | 11 | 0 | 19 | 30 |

## Rule hit rates on the synthetic India held-out set

| Rule | Hits on scams | Hits on genuine offers |
|---|---|---|
| Asks you to pay a fee (`fee_request`) | 47.8% | 0.0% |
| Asks you to pay for a laptop, ID card or kit (`pay_for_equipment`) | 12.7% | 0.0% |
| Payment link or UPI ID in the offer (`payment_channel`) | 0.0% | 1.3% |
| Free email address posing as a company (`free_email_company`) | 19.7% | 0.0% |
| Company name does not match the email or website domain (`domain_mismatch`) | 18.4% | 0.0% |
| Recruiter only reachable on Telegram or WhatsApp (`messaging_only`) | 43.0% | 0.0% |
| Selection without any interview (`no_interview`) | 0.0% | 0.0% |
| Pressure to act immediately (`urgency`) | 32.5% | 0.0% |
| Pay far above market for the role (`unrealistic_pay`) | 41.7% | 0.0% |
| Paid 'tasks' such as liking videos or rating products (`task_scam`) | 27.6% | 0.0% |
| Asks for bank, Aadhaar or PAN details up front (`sensitive_documents`) | 23.2% | 0.0% |
| Shortened or disguised link (`short_link`) | 0.0% | 0.0% |

## Blend parameters

```
score = round(100 * sigmoid(a * logit(p_clf) + sum(w_r * hit_r) + b))
a = 1.237, b = -0.3401
w[fee_request] = 2.6723
w[pay_for_equipment] = 0.25
w[payment_channel] = 0.25
w[free_email_company] = 0.25
w[domain_mismatch] = 0.25
w[messaging_only] = 0.971
w[no_interview] = 1.1517
w[urgency] = 1.3948
w[unrealistic_pay] = 2.1454
w[task_scam] = 2.1183
w[sensitive_documents] = 0.25
w[short_link] = 5.7067
thresholds: suspicious >= 20, scam >= 70
```

## Reading these numbers honestly

* The synthetic held-out set uses phrasing skeletons that were never seen in training, but it was made by the same generator, so it is easier than real-world messages. Treat it as a sanity check for India-specific patterns, not as a field accuracy figure.
* EMSCAD postings are mostly US job ads from 2012-2014; its scams rarely look like Indian WhatsApp or Telegram scams. Its numbers show how the model handles long-form postings.
* After the first evaluation round, a held-out genuine interview-invite skeleton was flagged by the baseline, which exposed too few short genuine emails in the generator. Four short-email genuine skeletons and two short scam hooks were added and the data was re-split. The test set was therefore looked at once during development.
* **The LLM-written offers are the most honest number here.** 120 offers were written by Qwen2.5-1.5B from short briefs (`training/generate_synthetic_ollama.py`), labels fixed by the brief, and split 60/60. The *dev* half was studied once to find rule gaps (two phrasings were added); the *held-out* half was never looked at and is the external figure to quote. The style differs from the training data (placeholders such as [Company Name], emoji, generic corporate tone), and the 1.5B model does not always follow its brief: in the dev half about 4 of 30 'scam' messages contain no scam signal at all, so recall there is understated somewhat.
* No real Indian scam messages with verified labels were available. Collecting and labelling a few hundred (e.g. from cybercrime.gov.in reports) is the most valuable next step.
