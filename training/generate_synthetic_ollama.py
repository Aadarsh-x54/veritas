"""Generate synthetic India-style job offers with a local LLM (Ollama, or Hugging Face transformers).

Writes the same JSONL schema as generate_synthetic.py. By default these offers are NOT used for
training: training/evaluate.py scores them as an external test set, because they come from a
different generator than the templates. Pass the file to prepare_data.py --synthetic to train on it.
Labels come from the *prompt brief*, not from the model, so the model cannot mislabel examples.

Requirements: Ollama running locally (https://ollama.com) and a model pulled, e.g.
    ollama pull qwen2.5:7b-instruct-q4_K_M
Usage:
    python training/generate_synthetic_ollama.py --n 2000 --model qwen2.5:7b-instruct-q4_K_M \
        --out data/synthetic/synthetic_offers_llm.jsonl
    # without an Ollama server, run a Hugging Face model in-process:
    python training/generate_synthetic_ollama.py --backend transformers --model Qwen/Qwen2.5-0.5B-Instruct --n 300
"""
from __future__ import annotations

import argparse
import json
import os
import random
import re
import sys
import time
import urllib.request
from pathlib import Path

from llm_backends import make_backend

OLLAMA = os.environ.get("OLLAMA_HOST", "http://localhost:11434")

SCAM_BRIEFS = {
    "llm_scam_registration_fee": "asks the candidate to pay a registration, training or security fee before joining",
    "llm_scam_equipment": "asks the candidate to pay for a laptop, ID card or welcome kit that will be 'refunded later'",
    "llm_scam_task": "offers part-time money for liking YouTube videos or rating products, then mentions prepaid tasks",
    "llm_scam_telegram": "comes from a recruiter who insists on continuing only on Telegram or WhatsApp",
    "llm_scam_gmail_bigco": "claims to be from a well-known Indian IT company but uses a Gmail or Yahoo address",
    "llm_scam_fake_letter": "is a formal-looking offer letter that asks for background verification charges",
    "llm_scam_no_interview": "selects the candidate directly with no interview and an unrealistically high stipend",
    "llm_scam_documents": "asks for Aadhaar, PAN and bank account details on chat before any interview",
}
GENUINE_BRIEFS = {
    "llm_genuine_offer": "is a genuine offer letter after interviews, with a realistic Indian salary and an official company email domain",
    "llm_genuine_interview": "is a genuine interview invitation with a scheduling link on the company's own careers site",
    "llm_genuine_internship": "is a genuine internship offer with a realistic stipend of 8,000 to 40,000 rupees a month",
    "llm_genuine_campus": "is a genuine campus placement message mentioning an aptitude test and interviews",
    "llm_genuine_warning": "is a genuine recruiter message that also warns the candidate the company never charges fees",
}
CHANNELS = ["an email", "a WhatsApp message", "a Telegram message", "a formal offer letter", "an SMS"]
CITIES = ["Bengaluru", "Hyderabad", "Pune", "Chennai", "Noida", "Mumbai", "Kolkata", "Jaipur", "Kochi"]

PROMPT = """Write {channel} sent to a job seeker in {city}, India. The message {brief}.
Make it realistic, between 60 and 180 words, using Indian English and rupee amounts where natural.
Invent company and person names; do not use real phone numbers.
Output only the message text, with no title, notes or explanation."""


def clean(text: str) -> str:
    text = re.sub(r"^(here is|here's|sure)[^\n]*\n+", "", text, flags=re.I).strip()
    return text.strip('"').strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=2000)
    ap.add_argument("--model", default="qwen2.5:7b-instruct-q4_K_M")
    ap.add_argument("--out", default="data/synthetic/synthetic_offers_llm.jsonl")
    ap.add_argument("--seed", type=int, default=11)
    ap.add_argument("--backend", choices=["ollama", "transformers"], default="ollama")
    a = ap.parse_args()
    rng = random.Random(a.seed)
    backend = make_backend(a.backend, a.model)
    try:
        backend.check()
    except Exception as e:  # noqa: BLE001
        sys.exit(f"Ollama is not reachable at {OLLAMA}: {e}")

    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    seen: set[str] = set()
    if out.exists():
        for line in out.open(encoding="utf-8"):
            seen.add(" ".join(json.loads(line)["text"].lower().split()))
    written = len(seen)
    with out.open("a", encoding="utf-8") as f:
        while written < a.n:
            label = written % 2 == 0
            family, brief = rng.choice(list((SCAM_BRIEFS if label else GENUINE_BRIEFS).items()))
            channel = rng.choice(CHANNELS)
            prompt = PROMPT.format(channel=channel, city=rng.choice(CITIES), brief=brief)
            try:
                text = clean(backend.generate(prompt, temperature=rng.uniform(0.7, 1.0), max_new_tokens=300))
            except Exception as e:  # noqa: BLE001
                print("generation failed, retrying:", e)
                time.sleep(2)
                continue
            key = " ".join(text.lower().split())
            if len(text) < 80 or key in seen:
                continue
            seen.add(key)
            f.write(json.dumps({"text": text, "label": int(label), "source": "synthetic_llm", "generator": backend.name,
                                "family": family, "group": f"{family}#{channel}",
                                "channel": channel}, ensure_ascii=False) + "\n")
            written += 1
            if written % 50 == 0:
                print(f"{written}/{a.n}")
    print(f"done: {written} examples in {out}")


if __name__ == "__main__":
    main()
