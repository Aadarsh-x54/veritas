# Veritas - common tasks. Run `make help` for the list.
PY ?= python3
PORT ?= 8000

.PHONY: help setup setup-train data synthetic synthetic-ollama train train-baseline train-transformer \
        blend eval explanations lora test e2e explainer-check real-import deploy resume run docker screenshots clean

help:
	@grep -E '^[a-z0-9-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN{FS=":.*?## "}{printf "  %-20s %s\n",$$1,$$2}'

setup: ## Install runtime dependencies (API + baseline model)
	$(PY) -m pip install -r backend/requirements.txt

setup-train: ## Install everything needed to retrain and test
	$(PY) -m pip install -r training/requirements.txt

data/raw/fake_job_postings.csv:
	$(PY) data/download_emscad.py

synthetic: ## Generate 2,000 synthetic India-style offers (template generator)
	$(PY) training/generate_synthetic.py --n 2000

synthetic-ollama: ## Generate 2,000 synthetic offers with a local LLM via Ollama
	$(PY) training/generate_synthetic_ollama.py --n 2000

data: data/raw/fake_job_postings.csv ## Download EMSCAD and build train/val/test splits
	$(PY) training/prepare_data.py

train-baseline: ## Train the TF-IDF + logistic regression classifier
	cd training && $(PY) train_baseline.py

train-transformer: ## Fine-tune distilroberta-base (CPU: about an hour)
	cd training && $(PY) train_transformer.py

blend: ## Fit the calibrated blend of classifier + rules on validation data
	cd training && $(PY) fit_blend.py

eval: ## Evaluate on the held-out test set -> reports/metrics.md
	cd training && $(PY) evaluate.py

train: data train-baseline blend eval ## Full pipeline with the baseline classifier

explanations: ## Build the 400-example grounded explanation dataset
	cd training && VERITAS_USE_LLM=0 $(PY) make_explanation_dataset.py --n 400

lora: explanations ## LoRA fine-tune the explainer (Qwen2.5-0.5B by default)
	cd training && $(PY) train_lora.py --merge

test: ## Run the pytest suite
	$(PY) -m pytest tests -q

e2e: ## Browser end-to-end + accessibility checks (needs `make run` in another terminal and Chrome)
	cd tests/e2e && npm install --no-audit --no-fund && node e2e.js

explainer-check: ## Measure the Ollama explainer with the grounding check (needs Ollama running locally)
	cd training && $(PY) check_explainer_llm.py --backend ollama --model $${VERITAS_LLM:-qwen2.5:7b-instruct} --n 20 --out ../reports/explainer_check_ollama.md

real-import: ## Import hand-labelled real offers from data/real/*.csv (see data/real/README.md)
	$(PY) training/import_real_offers.py data/real/*.csv

deploy: ## Production: app + HTTPS via Caddy (needs .env, see DEPLOY.md)
	docker compose -f docker-compose.prod.yml up -d --build

resume: ## Run every remaining training step (see PROGRESS.md)
	bash training/run_remaining.sh

run: ## Start API + website on http://localhost:$(PORT)
	cd backend && $(PY) -m uvicorn veritas.api:app --host 0.0.0.0 --port $(PORT)

docker: ## Build and run everything with Docker (app + Ollama)
	docker compose up --build

clean:
	rm -rf data/processed/*.jsonl .pytest_cache **/__pycache__
