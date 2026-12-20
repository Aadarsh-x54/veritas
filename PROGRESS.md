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

## In progress (started 2026-12-20)

1. **DistilRoBERTa fine-tune** (`make train-transformer`, about 1 hour on 2 CPU cores). The output goes to
   `model/transformer/`, which is git-ignored because it is ~330 MB. Afterwards: `make blend eval`.
2. **Explainer check with a real LLM** (`training/check_explainer_llm.py`), using Qwen2.5 1.5B / 0.5B through
   transformers as a stand-in for Ollama. Output: `reports/explainer_check_*.md`.
3. **LoRA training** of Qwen2.5-0.5B on the explanation set (`make lora`). Output: `model/explainer-lora/`.
4. **LLM-written external test set** (`training/generate_synthetic_ollama.py --backend transformers`, 120 offers).
   Output: `data/synthetic/synthetic_offers_llm.jsonl`, scored by `training/evaluate.py` as its own slice.

If a step above has no output file in the repo, it did not finish. Re-run it with the commands below.

## How to resume

```bash
make setup-train                 # Python deps
make data                        # downloads EMSCAD, rebuilds data/processed (git-ignored)
make train-baseline blend eval   # baseline model + metrics (minutes)
make train-transformer           # fine-tune (needs huggingface.co and *.hf.co reachable)
make blend eval                  # refit blend for the transformer, refresh reports/metrics.md
cd training && python check_explainer_llm.py --backend ollama --model qwen2.5:7b-instruct
make lora                        # optional explainer fine-tune
make test                        # must stay green
```

## Still open

- Run the Docker build on a machine with Docker (`docker compose up --build`). It was not possible in the build environment.
- Run `make synthetic-ollama` with a real Ollama server for the full 2,000 LLM-written offers.
- Collect a small set of **real**, consented Indian scam and genuine offers as a real-world test set.
- Hindi / Hinglish support.
