#!/bin/bash
set -x
# Runs every remaining step in order and commits + pushes after each stage.
# Usage (from the repo root):  bash training/run_remaining.sh
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT/training"
push() { cd "$ROOT" && git add -A && (git diff --cached --quiet || git commit -q -m "$1") && git -c push.negotiate=true push -q origin main; cd "$ROOT/training"; }
echo "== finetune"; python3 train_transformer.py > ../reports/finetune.log 2>&1
grep -q "saved to" ../reports/finetune.log || { echo "FINETUNE FAILED"; exit 1; }
echo "== blend+eval transformer"; python3 fit_blend.py && python3 evaluate.py
(cd .. && VERITAS_USE_LLM=0 python3 -m pytest tests -q 2>&1 | tail -2)
push "Fine-tuned DistilRoBERTa classifier: refit blend and metrics"
echo "== explainer check base 1.5B"; VERITAS_USE_LLM=0 python3 check_explainer_llm.py --backend transformers --model Qwen/Qwen2.5-1.5B-Instruct --n 20 --out ../reports/explainer_check_qwen1.5b.md
echo "== explainer check base 0.5B"; VERITAS_USE_LLM=0 python3 check_explainer_llm.py --backend transformers --model Qwen/Qwen2.5-0.5B-Instruct --n 20 --out ../reports/explainer_check_qwen0.5b.md
push "Explainer grounding check with Qwen2.5 1.5B and 0.5B"
echo "== lora"; VERITAS_USE_LLM=0 python3 make_explanation_dataset.py --n 400 && python3 train_lora.py --epochs 2
echo "== explainer check lora 0.5B"; VERITAS_USE_LLM=0 python3 check_explainer_llm.py --backend transformers --model Qwen/Qwen2.5-0.5B-Instruct --adapter ../model/explainer-lora --n 20 --out ../reports/explainer_check_qwen0.5b_lora.md
push "LoRA-tuned explainer adapter and check"
echo "== llm synthetic"; cd .. && python3 training/generate_synthetic_ollama.py --backend transformers --model Qwen/Qwen2.5-1.5B-Instruct --n 120 && cd training
echo "== final eval"; python3 evaluate.py
push "External test set of LLM-written offers; final evaluation"
echo PIPELINE_DONE
