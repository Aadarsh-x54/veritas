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

## Status (2026-12-24)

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

### Finished on 2026-12-24
1. **LoRA explainer** trained (1 epoch, 400 examples); adapter in `model/explainer-lora/`.
2. **External test set**: 120 LLM-written offers, split 60 dev / 60 held-out. Held-out result: precision 0.581,
   recall 0.600. That gap from the in-distribution 0.958 recall is now the headline limitation.
3. The explainer checks were re-run after fixing three checker bugs that the LoRA run exposed. Results are in the README.

### What would help most next
1. **Real labelled offers** (consented user reports, cybercrime advisories) as a real-world test set and training data.
2. Train on more varied text: add LLM-written offers from several models and briefs, and keep one generator held out.
3. A transformer on a GPU with longer inputs (`--max-length 512 --max-genuine 0`); see `reports/model_comparison.md`.
4. Measure the 7B explainer through Ollama with `training/check_explainer_llm.py --backend ollama`.
5. Run the Docker build and deploy; Hindi/Hinglish beyond the current keyword coverage.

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
