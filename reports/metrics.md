# Veritas evaluation

Generated 2026-12-20 by `training/evaluate.py`. Classifier: **tfidf-logreg**.

The **operating point** is the final blended score at or above **19** (verdict *Suspicious* or *Likely scam*). That threshold was chosen on the validation split for scam recall of at least 0.90 on every source slice; nothing in this report was used for training or tuning.

## Headline

| Slice | Precision | Recall (scam) | F1 | ROC AUC | n |
|---|---|---|---|---|---|
| All test data | 0.884 | **0.961** | 0.921 | 0.993 | 3,059 |
| EMSCAD test (public postings) | 0.750 | **0.891** | 0.814 | 0.988 | 2,604 |
| Synthetic India held-out (unseen templates) | 0.970 | **1.000** | 0.985 | 1.000 | 455 |

## Confusion matrix (operating point, all test data)

| | Predicted genuine | Predicted scam |
|---|---|---|
| **Actual genuine** | 2,658 | 45 |
| **Actual scam** | 14 | 342 |

![Confusion matrix](confusion_matrix.png) ![Synthetic held-out](confusion_matrix_synthetic.png)

## Every operating point, every slice

| Slice | Method | Precision | Recall | F1 | TP | FP | FN | TN |
|---|---|---|---|---|---|---|---|---|
| All test data | `classifier_only_p>=0.5` | 0.968 | 0.770 | 0.858 | 274 | 9 | 82 | 2694 |
| All test data | `final_score>=19_(Suspicious_or_worse)` | 0.884 | 0.961 | 0.921 | 342 | 45 | 14 | 2658 |
| All test data | `final_score>=70_(Likely_scam)` | 0.994 | 0.874 | 0.930 | 311 | 2 | 45 | 2701 |
| All test data | `rules_only_any_high_severity` | 0.969 | 0.520 | 0.676 | 185 | 6 | 171 | 2697 |
| EMSCAD test (public postings) | `classifier_only_p>=0.5` | 0.918 | 0.789 | 0.849 | 101 | 9 | 27 | 2467 |
| EMSCAD test (public postings) | `final_score>=19_(Suspicious_or_worse)` | 0.750 | 0.891 | 0.814 | 114 | 38 | 14 | 2438 |
| EMSCAD test (public postings) | `final_score>=70_(Likely_scam)` | 0.979 | 0.727 | 0.834 | 93 | 2 | 35 | 2474 |
| EMSCAD test (public postings) | `rules_only_any_high_severity` | 0.000 | 0.000 | 0.000 | 0 | 3 | 128 | 2473 |
| Synthetic India held-out (unseen templates) | `classifier_only_p>=0.5` | 1.000 | 0.759 | 0.863 | 173 | 0 | 55 | 227 |
| Synthetic India held-out (unseen templates) | `final_score>=19_(Suspicious_or_worse)` | 0.970 | 1.000 | 0.985 | 228 | 7 | 0 | 220 |
| Synthetic India held-out (unseen templates) | `final_score>=70_(Likely_scam)` | 1.000 | 0.956 | 0.978 | 218 | 0 | 10 | 227 |
| Synthetic India held-out (unseen templates) | `rules_only_any_high_severity` | 0.984 | 0.811 | 0.889 | 185 | 3 | 43 | 224 |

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
a = 1.2466, b = -0.36
w[fee_request] = 2.6004
w[pay_for_equipment] = 0.25
w[payment_channel] = 0.25
w[free_email_company] = 0.25
w[domain_mismatch] = 0.25
w[messaging_only] = 0.9735
w[no_interview] = 0.8303
w[urgency] = 1.5574
w[unrealistic_pay] = 2.1466
w[task_scam] = 2.1243
w[sensitive_documents] = 0.25
w[short_link] = 5.7236
thresholds: suspicious >= 19, scam >= 70
```

## Reading these numbers honestly

* The synthetic held-out set uses phrasing skeletons that were never seen in training, but it was made by the same generator, so it is easier than real-world messages. Treat it as a sanity check for India-specific patterns, not as a field accuracy figure.
* EMSCAD postings are mostly US job ads from 2012-2014; its scams rarely look like Indian WhatsApp or Telegram scams. Its numbers show how the model handles long-form postings.
* After the first evaluation round, a held-out genuine interview-invite skeleton was flagged by the baseline, which exposed too few short genuine emails in the generator. Four short-email genuine skeletons and two short scam hooks were added and the data was re-split. The test set was therefore looked at once during development.
* No real Indian scam messages with verified labels were available. Collecting and labelling a few hundred (e.g. from cybercrime.gov.in reports) is the most valuable next step.
