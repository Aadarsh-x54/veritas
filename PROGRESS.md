# Progress and resume guide

This file records what is finished, what is in flight and exactly how to continue, so a new
session (or a new person) can pick up from here.

## Done

| Area | State | Where |
|---|---|---|
| Data | EMSCAD (17,356 after dedupe) + 2,000 synthetic India offers, group-held-out splits, data card | `data/`, `training/prepare_data.py`, `data/README.md` |
| Rules | 12 explainable rules with quoted evidence and offsets | `backend/veritas/rules.py` |
| Baseline classifier | TF-IDF + class-weighted LR; test scam recall 0.961 overall | `training/train_baseline.py`, `model/baseline.joblib` |
| Calibrated blend | bounded logistic blend, thresholds tuned for recall >= 0.90 per source | `training/fit_blend.py`, `model/blend.json` |
| Explanations | Ollama explainer + grounding check + template fallback | `backend/veritas/explain.py` |
| LoRA | 400-example grounded dataset + training script | `training/make_explanation_dataset.py`, `training/train_lora.py` |
| OCR | Tesseract for images, PyMuPDF + OCR for PDFs | `backend/veritas/ocr.py` |
| API | `/analyze`, `/analyze-file`, `/health`, `/samples`, `/metrics`; no storage; redacted logs | `backend/veritas/api.py` |
| Frontend | home/results, About, Report a scam, responsive, AA contrast | `frontend/` |
| Tests | 51 pytest tests, all passing | `tests/` |
| Packaging | Makefile, Dockerfile, docker-compose (app + Ollama), README with demo script | repo root |

## Status (2026-12-22, 15:30 IST)

### Done since the first pause
- **Hardening:** obfuscation-resistant rules, scam-aware negation, Hinglish phrasings, urgency false alarms
  cut from 5.8% to 0.4% on genuine postings, API rate limit and security headers, upload guards, frontend
  timeouts and screenshot paste. 91 pytest tests, a browser e2e + accessibility audit (`make e2e`), and CI.
- **DistilRoBERTa fine-tune:** trained (2 epochs on CPU). It **lost** to the TF-IDF baseline on validation
  (average precision 0.865 vs 0.963), so the baseline stays the default. See `reports/model_comparison.md`.
  Weights are in `model/transformer/` locally but git-ignored (317 MB).
- **Real-LLM explainer checks:** Qwen2.5 1.5B and 0.5B run through the explainer. This exposed invented
  *reasons*, so a concept-level grounding check was added. Reports: `reports/explainer_check_*.md`.
- **Metrics refreshed:** test precision 0.905 and recall 0.958 overall (`reports/metrics.md`).

### Not finished
1. **LoRA explainer.** The dataset is ready (400 examples, `data/explanations/train.jsonl`). Training was stopped
   at step ~25 of 50 (1 epoch, about 55 s a step on a 2-core CPU). Resume:
   `cd training && python train_lora.py --epochs 1`, then
   `python check_explainer_llm.py --backend transformers --model Qwen/Qwen2.5-0.5B-Instruct --adapter ../model/explainer-lora --n 10 --out ../reports/explainer_check_qwen0.5b_lora.md`
2. **LLM-written external test set** (not started):
   `python training/generate_synthetic_ollama.py --backend transformers --model Qwen/Qwen2.5-1.5B-Instruct --n 120`,
   then `cd training && python evaluate.py`. It needs about 40 min on CPU, and Qwen 1.5B runs in bfloat16 to fit in 8 GB.
3. Docker build, real Ollama run, and real-world labelled offers (see "Still open").

Tell the next session: "Continue Veritas from PROGRESS.md".

## How to resume

```bash
make setup-train                 # Python deps
make data                        # downloads EMSCAD, rebuilds data/processed (git-ignored)
make train-baseline blend eval   # baseline model + metrics (minutes)
make train-transformer           # optional fine-tune (needs huggingface.co and *.hf.co); lost to baseline so far
make blend eval                  # refit blend (baseline by default), refresh reports/metrics.md
cd training && python check_explainer_llm.py --backend ollama --model qwen2.5:7b-instruct
make lora                        # optional explainer fine-tune
make test                        # must stay green
```

## Still open

- Run the Docker build on a machine with Docker (`docker compose up --build`). It was not possible in the build environment.
- Run `make synthetic-ollama` with a real Ollama server for the full 2,000 LLM-written offers.
- Collect a small set of **real**, consented Indian scam and genuine offers as a real-world test set.
- Hindi / Hinglish support.
