"""Optional: LoRA fine-tune of the explainer LLM on data/explanations/train.jsonl.

Default base model is Qwen/Qwen2.5-0.5B-Instruct so it trains on a CPU in reasonable time; on a
single consumer GPU use --model Qwen/Qwen2.5-7B-Instruct --load-4bit (needs bitsandbytes).
Only assistant tokens contribute to the loss.

Usage:
    python training/make_explanation_dataset.py --n 400
    python training/train_lora.py --epochs 2
    python training/train_lora.py --merge          # also writes a merged model for GGUF export
    python training/train_lora.py --check          # tokenise the dataset and report lengths only

To serve the result through Ollama, convert the merged model with llama.cpp and register it:
    python llama.cpp/convert_hf_to_gguf.py model/explainer-lora/merged --outfile model/veritas-explainer.gguf --outtype q8_0
    ollama create veritas-explainer -f training/Modelfile
    VERITAS_LLM=veritas-explainer make run
"""
from __future__ import annotations

import argparse
import json
import math
import os
import random

from common import MODEL, ROOT


def load_rows(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(line)["messages"] for line in f]


def encode(tok, messages, max_len):
    prompt_text = tok.apply_chat_template(messages[:-1], add_generation_prompt=True, tokenize=False)
    full_text = tok.apply_chat_template(messages, tokenize=False)
    prompt_ids = tok(prompt_text, add_special_tokens=False)["input_ids"]
    full_ids = tok(full_text, add_special_tokens=False)["input_ids"]
    full_ids = full_ids[:max_len]
    labels = [-100] * min(len(prompt_ids), len(full_ids)) + full_ids[len(prompt_ids):]
    return full_ids, labels[: len(full_ids)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="Qwen/Qwen2.5-0.5B-Instruct")
    ap.add_argument("--data", default=str(ROOT / "data/explanations/train.jsonl"))
    ap.add_argument("--out", default=str(MODEL / "explainer-lora"))
    ap.add_argument("--epochs", type=float, default=2)
    ap.add_argument("--lr", type=float, default=2e-4)
    ap.add_argument("--rank", type=int, default=16)
    ap.add_argument("--max-len", type=int, default=1024)
    ap.add_argument("--grad-accum", type=int, default=8)
    ap.add_argument("--load-4bit", action="store_true")
    ap.add_argument("--merge", action="store_true")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()

    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    rows = load_rows(a.data)
    if len(rows) < 300:
        print(f"warning: only {len(rows)} examples; 300+ recommended")
    tok = AutoTokenizer.from_pretrained(a.model)
    encoded = [encode(tok, m, a.max_len) for m in rows]
    lengths = sorted(len(ids) for ids, _ in encoded)
    print(f"{len(rows)} examples; tokens median {lengths[len(lengths) // 2]}, max {lengths[-1]}; "
          f"supervised tokens per example ~{sum(sum(l != -100 for l in lab) for _, lab in encoded) // len(encoded)}")
    if a.check:
        return

    from peft import LoraConfig, get_peft_model

    kwargs = {}
    if a.load_4bit:
        from transformers import BitsAndBytesConfig
        kwargs["quantization_config"] = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_compute_dtype=torch.bfloat16)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    model = AutoModelForCausalLM.from_pretrained(a.model, dtype=torch.bfloat16 if device == "cuda" else torch.float32,
                                                 **kwargs)
    # gradient checkpointing keeps activation memory small enough for an 8 GB machine
    model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
    model.enable_input_require_grads()
    model.config.use_cache = False
    model = get_peft_model(model, LoraConfig(r=a.rank, lora_alpha=2 * a.rank, lora_dropout=0.05, task_type="CAUSAL_LM",
                                             target_modules=["q_proj", "k_proj", "v_proj", "o_proj"]))
    model.print_trainable_parameters()
    if not a.load_4bit:
        model.to(device)
    opt = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=a.lr)
    total = math.ceil(len(encoded) * a.epochs / a.grad_accum)
    sched = torch.optim.lr_scheduler.LambdaLR(opt, lambda s: min(1.0, (s + 1) / 10) * max(0.0, 1 - s / total))

    rng = random.Random(0)
    model.train()
    step, micro = 0, 0
    order = []
    while step < total:
        if not order:
            order = list(range(len(encoded)))
            rng.shuffle(order)
        ids, labels = encoded[order.pop()]
        out = model(input_ids=torch.tensor([ids], device=device), labels=torch.tensor([labels], device=device))
        (out.loss / a.grad_accum).backward()
        micro += 1
        if micro % a.grad_accum == 0:
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step(), sched.step(), opt.zero_grad()
            step += 1
            if step % 5 == 0 or step == total:
                print(f"step {step}/{total} loss {out.loss.item():.4f}", flush=True)

    os.makedirs(a.out, exist_ok=True)
    model.save_pretrained(a.out)
    tok.save_pretrained(a.out)
    print("saved adapter to", a.out)
    if a.merge:
        merged = model.merge_and_unload()
        merged.save_pretrained(os.path.join(a.out, "merged"))
        tok.save_pretrained(os.path.join(a.out, "merged"))
        print("saved merged model to", os.path.join(a.out, "merged"))


if __name__ == "__main__":
    main()
