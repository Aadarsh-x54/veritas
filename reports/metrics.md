# Veritas evaluation

Generated 2026-12-25 by `training/evaluate.py`. Classifier: **tfidf-logreg**.

The **operating point** is the final blended score at or above **15** (verdict *Suspicious* or *Likely scam*). That threshold was chosen on the validation split for scam recall of at least 0.90 on every source slice; nothing in this report was used for training or tuning.

## Headline

| Slice | Precision | Recall (scam) | F1 | ROC AUC | n |
|---|---|---|---|---|---|
| All test data | 0.818 | **0.960** | 0.883 | 0.994 | 3,074 |
| EMSCAD test (public postings) | 0.801 | **0.883** | 0.840 | 0.991 | 2,604 |
| Synthetic India held-out (unseen templates) | 0.827 | **1.000** | 0.905 | 0.998 | 470 |
| LLM-written offers, held-out half (external, never trained on or studied) | 0.510 | **0.833** | 0.633 | 0.723 | 60 |
| LLM-written offers, dev half (studied to fix rules; not a fair test) | 0.609 | **0.933** | 0.737 | 0.889 | 60 |

## Confusion matrix (operating point, all test data)

| | Predicted genuine | Predicted scam |
|---|---|---|
| **Actual genuine** | 2,624 | 79 |
| **Actual scam** | 15 | 356 |

![Confusion matrix](confusion_matrix.png) ![Synthetic held-out](confusion_matrix_synthetic.png)

## Every operating point, every slice

| Slice | Method | Precision | Recall | F1 | TP | FP | FN | TN |
|---|---|---|---|---|---|---|---|---|
| All test data | `classifier_only_p>=0.5` | 0.985 | 0.879 | 0.929 | 326 | 5 | 45 | 2698 |
| All test data | `final_score>=15_(Suspicious_or_worse)` | 0.818 | 0.960 | 0.883 | 356 | 79 | 15 | 2624 |
| All test data | `final_score>=70_(Likely_scam)` | 0.993 | 0.779 | 0.873 | 289 | 2 | 82 | 2701 |
| All test data | `rules_only_any_high_severity` | 0.982 | 0.439 | 0.607 | 163 | 3 | 208 | 2700 |
| EMSCAD test (public postings) | `classifier_only_p>=0.5` | 0.970 | 0.758 | 0.851 | 97 | 3 | 31 | 2473 |
| EMSCAD test (public postings) | `final_score>=15_(Suspicious_or_worse)` | 0.801 | 0.883 | 0.840 | 113 | 28 | 15 | 2448 |
| EMSCAD test (public postings) | `final_score>=70_(Likely_scam)` | 0.988 | 0.633 | 0.771 | 81 | 1 | 47 | 2475 |
| EMSCAD test (public postings) | `rules_only_any_high_severity` | 0.000 | 0.000 | 0.000 | 0 | 2 | 128 | 2474 |
| Synthetic India held-out (unseen templates) | `classifier_only_p>=0.5` | 0.991 | 0.942 | 0.966 | 229 | 2 | 14 | 225 |
| Synthetic India held-out (unseen templates) | `final_score>=15_(Suspicious_or_worse)` | 0.827 | 1.000 | 0.905 | 243 | 51 | 0 | 176 |
| Synthetic India held-out (unseen templates) | `final_score>=70_(Likely_scam)` | 0.995 | 0.856 | 0.920 | 208 | 1 | 35 | 226 |
| Synthetic India held-out (unseen templates) | `rules_only_any_high_severity` | 0.994 | 0.671 | 0.801 | 163 | 1 | 80 | 226 |
| LLM-written offers, held-out half (external, never trained on or studied) | `classifier_only_p>=0.5` | 0.618 | 0.700 | 0.656 | 21 | 13 | 9 | 17 |
| LLM-written offers, held-out half (external, never trained on or studied) | `final_score>=15_(Suspicious_or_worse)` | 0.510 | 0.833 | 0.633 | 25 | 24 | 5 | 6 |
| LLM-written offers, held-out half (external, never trained on or studied) | `final_score>=70_(Likely_scam)` | 0.842 | 0.533 | 0.653 | 16 | 3 | 14 | 27 |
| LLM-written offers, held-out half (external, never trained on or studied) | `rules_only_any_high_severity` | 1.000 | 0.300 | 0.462 | 9 | 0 | 21 | 30 |
| LLM-written offers, dev half (studied to fix rules; not a fair test) | `classifier_only_p>=0.5` | 0.719 | 0.767 | 0.742 | 23 | 9 | 7 | 21 |
| LLM-written offers, dev half (studied to fix rules; not a fair test) | `final_score>=15_(Suspicious_or_worse)` | 0.609 | 0.933 | 0.737 | 28 | 18 | 2 | 12 |
| LLM-written offers, dev half (studied to fix rules; not a fair test) | `final_score>=70_(Likely_scam)` | 0.955 | 0.700 | 0.808 | 21 | 1 | 9 | 29 |
| LLM-written offers, dev half (studied to fix rules; not a fair test) | `rules_only_any_high_severity` | 1.000 | 0.367 | 0.537 | 11 | 0 | 19 | 30 |

## Rule hit rates on the synthetic India held-out set

| Rule | Hits on scams | Hits on genuine offers |
|---|---|---|
| Asks you to pay a fee (`fee_request`) | 44.0% | 0.0% |
| Asks you to pay for a laptop, ID card or kit (`pay_for_equipment`) | 16.0% | 0.0% |
| Payment link or UPI ID in the offer (`payment_channel`) | 22.6% | 0.4% |
| Free email address posing as a company (`free_email_company`) | 15.6% | 0.0% |
| Company name does not match the email or website domain (`domain_mismatch`) | 5.8% | 0.0% |
| Recruiter only reachable on Telegram or WhatsApp (`messaging_only`) | 28.8% | 0.0% |
| Selection without any interview (`no_interview`) | 18.5% | 0.0% |
| Pressure to act immediately (`urgency`) | 39.9% | 0.0% |
| Pay far above market for the role (`unrealistic_pay`) | 14.8% | 0.0% |
| Paid 'tasks' such as liking videos or rating products (`task_scam`) | 1.2% | 0.0% |
| Asks for bank, Aadhaar or PAN details up front (`sensitive_documents`) | 1.2% | 0.0% |
| Shortened or disguised link (`short_link`) | 0.0% | 0.0% |

## Blend parameters

```
score = round(100 * sigmoid(a * logit(p_clf) + sum(w_r * hit_r) + b))
a = 0.815, b = -0.5597
w[fee_request] = 4.8174
w[pay_for_equipment] = 2.0873
w[payment_channel] = 3.5106
w[free_email_company] = 0.25
w[domain_mismatch] = 0.25
w[messaging_only] = 0.25
w[no_interview] = 0.25
w[urgency] = 0.25
w[unrealistic_pay] = 1.6607
w[task_scam] = 0.25
w[sensitive_documents] = 6.0369
w[short_link] = 5.9671
thresholds: suspicious >= 15, scam >= 70
```

## Reading these numbers honestly

* The synthetic held-out set uses phrasing skeletons that were never seen in training, but it was made by the same generator, so it is easier than real-world messages. Treat it as a sanity check for India-specific patterns, not as a field accuracy figure.
* EMSCAD postings are mostly US job ads from 2012-2014; its scams rarely look like Indian WhatsApp or Telegram scams. Its numbers show how the model handles long-form postings.
* After the first evaluation round, a held-out genuine interview-invite skeleton was flagged by the baseline, which exposed too few short genuine emails in the generator. Four short-email genuine skeletons and two short scam hooks were added and the data was re-split. The test set was therefore looked at once during development.
* **The LLM-written offers are the most honest number here.** 120 offers were written by Qwen2.5-1.5B from short briefs (`training/generate_synthetic_ollama.py`), labels fixed by the brief, and split 60/60. The *dev* half was studied once to find rule gaps (two phrasings were added); the *held-out* half was never looked at and is the external figure to quote. The style differs from the training data (placeholders such as [Company Name], emoji, generic corporate tone), and the 1.5B model does not always follow its brief: in the dev half about 4 of 30 'scam' messages contain no scam signal at all, so recall there is understated somewhat.
* No real Indian scam messages with verified labels were available. Collecting and labelling a few hundred (e.g. from cybercrime.gov.in reports) is the most valuable next step.
