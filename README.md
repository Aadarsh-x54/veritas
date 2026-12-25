# Veritas

**A fake job and internship offer detector for India.** Paste an offer, an email or a WhatsApp message, or upload a screenshot or PDF. Veritas returns:

1. a **risk score from 0 to 100** and a verdict: *Likely genuine*, *Suspicious* or *Likely scam*;
2. the **exact red flags**, each quoting the line that triggered it, highlighted inline in the offer;
3. a **short plain-English explanation** and what to do next.

Everything runs locally. There are no paid APIs, and offers are never stored.

![Result for a scam offer](reports/screenshots/result-scam-desktop.png)

---

## Quick start

**With Docker (one command):**

```bash
docker compose up --build
# open http://localhost:8000
```

This starts the app and a local Ollama server, and pulls `qwen2.5:7b-instruct`, about 4.7 GB on the first run. Until the model is ready, explanations come from the built-in grounded template, so the app is usable right away.

**Without Docker (Python 3.11+ and Tesseract):**

```bash
make setup          # runtime deps (FastAPI, scikit-learn, OCR)
make run            # http://localhost:8000
```

Install Tesseract for screenshot OCR: `sudo apt install tesseract-ocr` / `brew install tesseract` / the Windows installer from UB Mannheim. For LLM explanations, also install [Ollama](https://ollama.com) and run `ollama pull qwen2.5:7b-instruct` (or `llama3.1:8b`, then set `VERITAS_LLM=llama3.1:8b`).

**Retrain from scratch:**

```bash
make setup-train
make train              # download data -> splits -> baseline -> blend -> evaluation
make train-transformer  # optional: fine-tune distilroberta-base, then `make blend eval`
make test               # 119 tests: rules, Hindi/Hinglish, API safety, OCR, model, grounding, real-offer import
make e2e                # browser end-to-end + accessibility audit (needs `make run` and Chrome)
```

Ten sample offers (five scams, five genuine) are in [`samples/`](samples/), and listed under **Try a sample** on the home page.

---

## How it works

```
offer text ──┬── rule engine (12 explainable rules) ──── flags + quoted lines ──┐
 (or OCR)    │                                                                  ├─ calibrated blend ─ score + verdict
             └── classifier (TF-IDF+LR, or fine-tuned DistilRoBERTa) ── p(scam) ┘           │
                                                                                            ▼
                                     local LLM via Ollama, given ONLY flags + offer ─ grounding check ─ explanation
                                                                     (template fallback if rejected or offline)
```

### 1. Rules (`backend/veritas/rules.py`)

| Rule | Severity | Triggers on |
|---|---|---|
| `fee_request` | high | registration / training / verification / joining / "refundable" fees. Negated sentences ("we never charge a fee") are skipped |
| `pay_for_equipment` | high | paying for a laptop, ID card, kit or uniform |
| `payment_channel` | high | UPI IDs (`name@ybl`, `@okaxis`…), payment links (rzp.io, paytm.me…), "scan the QR" |
| `free_email_company` | high | a company is claimed but the contact is Gmail / Yahoo / Outlook / Rediffmail |
| `domain_mismatch` | high | a known employer is named but the email or URL is a look-alike (`tcs-careers.online`) |
| `task_scam` | high | paid likes, ratings, "prepaid / VIP tasks" |
| `messaging_only` | medium | Telegram / WhatsApp as the only channel, t.me / wa.me links |
| `no_interview` | medium | "direct joining", "no interview", spot offers |
| `urgency` | medium | deadlines in hours, "today only", limited seats |
| `unrealistic_pay` | medium | pay far above Indian norms for interns, freshers or part-time work (parses ₹, Rs, k, lakh, LPA, per day/month/task) |
| `sensitive_documents` | medium | Aadhaar, PAN, bank details or OTP requested up front |
| `short_link` | low | bit.ly, tinyurl and similar |

Every flag carries the full line (`quote`), the matched phrase, and character offsets into the text, which the UI uses to highlight the evidence.

### 2. Classifier

- **Shipped (default):** TF-IDF word 1–2-grams plus character 3–5-grams, with class-weighted logistic regression (C = 16; India-specific rows weighted 3x; denied requests masked first), in `training/train_baseline.py`. `training/experiments.py` compares variants on validation.
- **Transformer (trained, not default):** `training/train_transformer.py` fine-tunes `distilroberta-base` (or MiniLM, via `--model`) with inverse-frequency **weighted cross-entropy** and majority-class **downsampling**. It was trained here for 2 epochs on CPU (~1 hour) and lost to the baseline on validation, see [`reports/model_comparison.md`](reports/model_comparison.md). The app always loads the classifier its blend was fitted for; to switch, run `VERITAS_CLASSIFIER=transformer python training/fit_blend.py` and start the API with the same variable. The 317 MB weights are git-ignored.

### 3. Calibrated blend (`backend/veritas/scoring.py`, `training/fit_blend.py`)

```
z     = a · logit(p_clf) + Σ_r w_r · hit_r + b
score = round(100 · sigmoid(z))
```

`a`, `w_r` and `b` come from weighted logistic regression on the **validation split**, with bounds `a ≥ 0` and `w_r ≥ 0.25`, so every rule shown to the user raises the score. Each (source, label) cell gets equal weight, which makes the score read as balanced odds and gives the India-style data as much influence as EMSCAD.

**Verdicts:** score < T_s → *Likely genuine*; T_s ≤ score < 70 → *Suspicious*; score ≥ 70 → *Likely scam*. T_s is the highest threshold that keeps validation scam recall ≥ 0.90 on **both** the EMSCAD and the synthetic India slices. The current values are in `model/blend.json`.

### 4. Explanations (`backend/veritas/explain.py`)

A local model (default `qwen2.5:7b-instruct`, or `llama3.1:8b`) receives only the verdict, the flags with their quoted lines, and the offer text, at temperature 0 with JSON output. Its answer must pass a **two-part grounding check**:

1. **Facts:** any number, email, URL, UPI ID or @handle not present in the offer rejects the answer (the 1930 helpline and cybercrime.gov.in are allowed).
2. **Reasons:** any concern it raises (mismatched details, pay level, no interview, urgency, chat-only contact, fees, documents, accusations such as "illegal") must match a flag that actually fired.

On rejection, or when Ollama is offline, a deterministic template builds the explanation from the flags. `training/check_explainer_llm.py` runs real models through this path and reports what the check caught (`reports/explainer_check_*.md`). On the 10 samples plus 10 held-out offers:

| Explainer | Accepted | Rejected by the check | Unparseable | Character of the answers |
|---|---|---|---|---|
| Qwen2.5-0.5B | 20 | 0 | 0 | short and generic; once claimed a fee was "not mentioned" when it was (now rejected) |
| Qwen2.5-0.5B + LoRA | 17 | 2 | 1 | quotes the exact evidence line; sometimes garbles phone numbers (caught) |
| Qwen2.5-1.5B | 19 | 1 | 0 | readable, names the flags; once claimed "illegal activities" (caught) |

The concept check exists because the first run showed models inventing *reasons* ("discrepancies in location", "low salary") with no invented numbers, which passed the fact check. Rejected answers never reach the user; they get the template. The production default remains a 7B model through Ollama, which has not been measured here.

**LoRA (trained):** `make lora` builds 400 grounded examples (`training/make_explanation_dataset.py`; each target passes the same two-part check) and trains a LoRA adapter (`training/train_lora.py`, default `Qwen2.5-0.5B-Instruct`; `--model Qwen/Qwen2.5-7B-Instruct --load-4bit` on a GPU). The adapter trained here (1 epoch, about 50 minutes on 2 CPU cores, loss 2.83 → 0.10) is in `model/explainer-lora/`. It makes the small model quote its evidence, but it is not better overall than the untuned 1.5B (table above). Export instructions for Ollama are in the script header and in `training/Modelfile`.

### 5. OCR (`backend/veritas/ocr.py`)

Images go through Tesseract after upscaling, dark-mode inversion and auto-contrast. PDFs use the text layer, and pages without one are rendered at 300 dpi and OCR'd (10 pages max, 8 MB max).

---

## Metrics

Held-out test set, final score at the *Suspicious* threshold (full report: [`reports/metrics.md`](reports/metrics.md)).

| Test slice | Precision | Recall (scams) | F1 | ROC AUC | n |
|---|---|---|---|---|---|
| All test data | 0.818 | **0.960** | 0.883 | 0.994 | 3,074 |
| EMSCAD public postings | 0.801 | **0.883** | 0.840 | 0.991 | 2,604 |
| Synthetic India offers, unseen templates | 0.827 | **1.000** | 0.905 | 0.998 | 470 |
| **Offers written by an AI model, new style (external)** | **0.510** | **0.833** | **0.633** | **0.723** | **60** |

> **The last row is the number to quote.** The first three slices come from the same sources as the training
> data. The external slice is 60 offers written by a model the system never trained on (Qwen2.5-1.5B, from short
> briefs), held out and never studied. On text in an unfamiliar style, Veritas now catches **about 5 in 6
> scams** (up from 3 in 5), but about half of what it flags there is genuine. When a scam asks for money, a UPI
> payment or documents, the rules fire with perfect precision. The weak spots are generic-sounding scams with no
> concrete ask, and polished genuine emails. Real, labelled Indian offers are the most valuable next step.

Confusion matrix (all test data):

| | Predicted genuine | Predicted scam |
|---|---|---|
| Actual genuine | 2,624 | 79 |
| Actual scam | 15 | 356 |

**What changed in the latest model** (both models scored on the same test sets):

| Slice | Previous F1 | Current F1 | Previous ROC AUC | Current ROC AUC |
|---|---|---|---|---|
| All test data | 0.841 | **0.883** | 0.993 | **0.994** |
| EMSCAD | 0.834 | **0.840** | 0.989 | **0.991** |
| Synthetic India | 0.844 | **0.905** | 0.990 | **0.998** |
| AI-written, external | 0.590 | **0.633** | 0.686 | **0.723** |

Three changes produced this, each chosen on validation data only ([`reports/experiments.md`](reports/experiments.md)):
1. **More varied training text:** 160 offers written by two other model families (SmolLM2-1.7B and Qwen2.5-0.5B) from
   20 scam and 11 genuine briefs in 6 writing styles, including Hinglish. Qwen2.5-1.5B is kept out entirely, so the external test stays honest.
2. **India-specific rows weighted 3x**, and weaker regularisation (C = 16).
3. **Negation masking for the classifier:** a denied request ("we never charge a registration fee") is replaced by one
   marker token before the classifier reads the text. A bag-of-words model cannot read "never", so anti-fraud
   disclaimers in genuine offers used to look like scams (average score 0.55, now 0.19).

A sentence-embedding model (MiniLM) and ensembles with it were also tried, and they lost.

**Reading these honestly:**

- Overall scam recall meets the ≥ 0.90 target. On EMSCAD alone it is 0.883, just short. That slice is long US job ads from 2012–2014.
- The *Suspicious* threshold is low (15 of 100), because it is set to catch at least 90% of scams in each validation
  source. Some genuine offers therefore show "Suspicious" **with no red flags**. The page says so and explains that the
  wording alone resembles scams. Treat a flag-free "Suspicious" as "check it", not as "scam".
- **The fine-tuned DistilRoBERTa did not beat the baseline** (validation average precision 0.865 vs 0.963), and no ensemble of the two helped. Setup, numbers and what to try on a GPU are in [`reports/model_comparison.md`](reports/model_comparison.md).
- The synthetic slice holds out whole phrasing skeletons, but one generator made all of it, so it is easier than real messages.
- See [`data/README.md`](data/README.md) for sources, labels and limits.

These numbers are for the shipped **TF-IDF baseline**. The report and the About page are regenerated by `make blend eval`.

---

## Real offers, deployment

- **Real, labelled offers:** see [`data/real/README.md`](data/real/README.md) for how to collect, redact and label them.
  `make real-import` validates and redacts them (the email domain and UPI suffix survive for the rules), dedupes them and splits them 50/50.
  The test half then appears as its own row in `reports/metrics.md` and on the About page.
- **Deployment:** [`DEPLOY.md`](DEPLOY.md) covers sizing, a VPS with automatic HTTPS (`docker-compose.prod.yml` + Caddy),
  Render (`render.yaml`) and other Docker hosts, plus a pre-launch checklist.
- **Measuring the 7B explainer:** with Ollama running, `make explainer-check` writes `reports/explainer_check_ollama.md`.

---

## API

| Method | Path | Body | Returns |
|---|---|---|---|
| `POST` | `/analyze` | `{"text": "..."}` | `score`, `verdict`, `flags[]` (rule, title, severity, quote, start, end, match, detail), `explanation` (summary, next_steps, source), `text`, `classifier_probability` |
| `POST` | `/analyze-file` | multipart `file` (PNG/JPG/WEBP/PDF, ≤ 8 MB) | same, using the OCR'd text |
| `GET` | `/health` | – | status, classifier, Ollama reachability, thresholds |
| `GET` | `/samples`, `/metrics` | – | sample offers; headline metrics for the About page |

```bash
curl -s localhost:8000/analyze -H 'Content-Type: application/json' \
  -d '{"text":"Pay registration fee of Rs 1999 to hr@ybl within 24 hours. No interview."}'
```

**Privacy:** offers are processed in memory only. Logs contain the method, path, status, timing and text length, and pass through a filter that removes emails and phone numbers. Storage is off unless you set `VERITAS_STORE_OFFERS=1`.

Environment variables: `VERITAS_LLM`, `OLLAMA_HOST`, `VERITAS_USE_LLM=0` (template only), `VERITAS_CLASSIFIER=baseline|transformer`, `VERITAS_MODEL_DIR`.

---

## Reliability and safety

- **Obfuscation-resistant rules:** text is normalised without changing its length (stylised "bold" WhatsApp letters, full-width digits, zero-width and non-breaking characters), so highlights still line up.
- **Negation that understands scams:** "we never charge a fee" is a denial; "no refund of the fee", "non-refundable deposit" and "we don't ask for money, but…" are not.
- **Measured false alarms:** on 5,339 genuine validation/test postings, the noisiest rule (urgency) fires on 0.4% (it was 5.8% before it required pressure aimed at the candidate); every other rule is at or below 0.1%.
- **Hindi and Hinglish:** Devanagari and romanised-Hindi patterns for fees, equipment, no interview, urgency, chat-only contact, documents and task scams ("रजिस्ट्रेशन फीस जमा करें", "bina interview direct joining", "Aadhaar aur bank details bhejo"). Hindi negation comes after the noun ("koi fees nahi lete", "फीस नहीं"), and the rules handle that.
- **API:** per-client rate limit (`VERITAS_RATE_LIMIT`, default 30 checks a minute), security headers including a strict CSP, generic 500 errors, validation errors that never echo the submitted text, request size limits.
- **Uploads:** content-based type detection, a 40-megapixel cap against decompression bombs, OCR timeouts, password-protected PDF handling, OCR run off the event loop.
- **Frontend:** request timeout, paste a screenshot straight into the text box, long-text warning, Copy result, a no-JavaScript message, sample titles that do not give the answer away.
- **Testing:** 119 pytest tests plus a browser end-to-end run (`make e2e`) with an axe-core WCAG audit of every page at three screen widths, a keyboard check and a real PDF upload. GitHub Actions runs both on every push.
- **Container:** runs as a non-root user.

---

## Frontend

Plain HTML, CSS and JavaScript (no build step), served by FastAPI from `frontend/`. Fonts are self-hosted: Cormorant Garamond for headings and Inter for body text, both under the OFL. The palette is warm off-white `#F7F5F0`, near-black `#141414`, hairlines `#E4E0D8`, and one accent, deep green `#1F3D2B`. Verdict tones are desaturated. Motion is limited to 220 ms fades, and is disabled when the user prefers reduced motion. All text meets WCAG AA contrast. Focus outlines are visible, the tabs work with arrow keys, and there is a skip link.

| Home | Result (mobile) | About |
|---|---|---|
| ![](reports/screenshots/home-desktop.png) | ![](reports/screenshots/result-scam-mobile.png) | ![](reports/screenshots/about-desktop.png) |

---

## 60-second demo script

1. **(0–10 s)** Open `http://localhost:8000`. *"Veritas checks job offers for the scams that hit Indian students and freshers."*
2. **(10–25 s)** Under **Try a sample**, click **Selection email from an HR team** (sample 1), then **Check this offer**. *"Score 100, Likely scam. Four flags: no interview, a 'refundable' registration fee, a 24-hour deadline, and a Gmail address posing as Infosys."* Hover a flag to show its highlighted line in the offer.
3. **(25–35 s)** Point to **What this means**. *"The explanation only repeats what it can quote. If the language model invents anything, a template takes over."*
4. **(35–45 s)** Click **Check another offer**, choose **Offer letter from an IT company** (sample 2), and check it. *"A real Infosys letter scores near 0: official domain, interviews, a realistic CTC, and an explicit no-fee line."*
5. **(45–55 s)** Switch to **Upload a screenshot or PDF** and drop in a WhatsApp screenshot. *"OCR reads it locally."*
6. **(55–60 s)** Open **How it works**. *"Rules, a classifier, a calibrated blend, and live metrics: 0.96 scam recall on held-out data."*

---

## Repository layout

```
data/         data card, EMSCAD downloader, synthetic offers, processed splits, explanation set
training/     data generation, prep, baseline + transformer training, blend fitting, evaluation, LoRA
model/        baseline.joblib, blend.json (and transformer/ after fine-tuning)
backend/      FastAPI app (veritas/), Dockerfile, requirements
frontend/     index, about, report pages; assets (CSS, JS, fonts)
reports/      metrics.md, metrics.json, confusion matrices, screenshots
tests/        pytest suite
samples/      5 scam + 5 genuine offers
```

## Limits

Veritas cannot verify that a company or recruiter exists, and a clean result is not a guarantee. The India-specific training data is synthetic. Text in Hindi and other Indian languages is not supported yet. If you have lost money, call **1930** or report at **cybercrime.gov.in**.
