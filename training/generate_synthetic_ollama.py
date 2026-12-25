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
    # training data from other model families, with more patterns and styles:
    python training/generate_synthetic_ollama.py --backend transformers --briefs extended \
        --model HuggingFaceTB/SmolLM2-1.7B-Instruct --n 120 --out data/synthetic/llm_train_smollm2.jsonl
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
# Extra patterns used for TRAINING data (--briefs extended). The external test set was made with the
# base briefs above by a different model (Qwen2.5-1.5B), so it stays a test of an unseen generator.
SCAM_BRIEFS_EXTRA = {
    "llm_scam_govt_job": "offers a government job (railways, SSC, a PSU) and asks for an exam or application fee by UPI",
    "llm_scam_overseas": "offers a job in Dubai, Canada or the UK and asks for visa processing or medical test charges",
    "llm_scam_interview_slot": "asks the candidate to pay to book an interview slot or an online assessment",
    "llm_scam_remote_app": "asks the candidate to install a screen-sharing or 'HR verification' app and share an OTP",
    "llm_scam_bank_verify": "asks the candidate to send one rupee or a small amount to 'verify the salary account'",
    "llm_scam_crypto_task": "offers daily income for simple online tasks paid in USDT, after a small first deposit",
    "llm_scam_typing": "offers work-from-home typing or form-filling with a refundable registration charge",
}
GENUINE_BRIEFS_EXTRA = {
    "llm_genuine_rejection": "is a polite rejection after an interview, from the company's official email",
    "llm_genuine_onboarding": "lists documents to bring on the first day; the company gives the laptop and ID card",
    "llm_genuine_linkedin": "is a recruiter reaching out on LinkedIn about a role and asking for a convenient time to talk",
    "llm_genuine_bgv": "explains that a background verification agency will contact the candidate, at no cost to them",
    "llm_genuine_followup": "follows up after a final interview with the next steps and a realistic salary range",
    "llm_genuine_whatsapp": "is a genuine HR message on WhatsApp sharing interview timing, with the official invite sent by email",
}
STYLES = ["", "Write it in Hinglish (Hindi written in English letters, mixed with English).",
          "Keep it very short, under 60 words, like a real chat message.",
          "Make it formal and polished.", "Make it casual, with a few emoji.",
          "Include a few small spelling or grammar mistakes, as real messages often have."]
CHANNELS = ["an email", "a WhatsApp message", "a Telegram message", "a formal offer letter", "an SMS"]
CITIES = ["Bengaluru", "Hyderabad", "Pune", "Chennai", "Noida", "Mumbai", "Kolkata", "Jaipur", "Kochi"]

PROMPT = """Write {channel} sent to a job seeker in {city}, India. The message {brief}.
Make it realistic, between 60 and 180 words, using Indian English and rupee amounts where natural.
Invent company and person names; do not use real phone numbers.
Output only the message text, with no title, notes or explanation."""
PROMPT_EXTENDED = """Write {channel} sent to a job seeker in {city}, India. The message {brief}.
Make it realistic, using Indian English and rupee amounts where natural. {style}
Use concrete invented names for the company and people: never placeholders like [Company Name] or [Your Name].
Do not use real phone numbers. Output only the message text, with no title, notes or explanation."""


def clean(text: str) -> str:
    text = re.sub(r"^(here is|here's|sure)[^\n]*\n+", "", text, flags=re.I).strip()
    return text.strip('"').strip()


FILL = {
    "company": ["Nirmaan Analytics", "Kestrel Softlabs", "Saffron Grid", "Banyan Health", "Udaan Logistics",
                "Peepal Learning", "Tarang Media", "Indus Cloudworks", "Kaveri Labs", "Aravali Fintech"],
    "name": ["Priya", "Rahul", "Ananya", "Arjun", "Sneha", "Vikram", "Kavya", "Rohan", "Meera", "Imran"],
    "hr": ["Ritu Sharma", "Amit Verma", "Sunita Rao", "Deepak Nair", "Shalini Gupta", "Farhan Qureshi"],
    "role": ["Data Analyst", "Customer Support Associate", "Software Engineer Trainee", "Marketing Intern",
             "Business Analyst", "Content Writer"],
    "date": ["12 January", "3 February", "18 March", "7 April", "22 May"],
    "time": ["10:30 AM", "2:00 PM", "11:00 AM", "4:30 PM"],
}
_PLACEHOLDER = re.compile(r"\[([^\[\]\n]{2,40})\]")


def fill_placeholders(text: str, rng: random.Random) -> str:
    """Replace template placeholders ("[Company Name]") with neutral invented values, so the text reads
    like a real message. Only names, roles, dates and times are filled; placeholders for contact
    details or money are replaced with neutral words, never with something that looks like a scam signal."""
    chosen: dict[str, str] = {}

    def pick(kind):
        chosen.setdefault(kind, rng.choice(FILL[kind]))
        return chosen[kind]

    def repl(m):
        k = m.group(1).lower()
        if any(w in k for w in ("email", "e-mail", "phone", "number", "contact", "link", "url", "website",
                                "address", "amount", "fee", "salary", "stipend", "upi", "account")):
            return "the details shared earlier"
        generic = {"skill": "skills", "experience": "experience", "qualification": "qualifications",
                   "team": "team", "department": "team", "division": "team", "industry": "industry",
                   "field": "field", "project": "projects", "location": "office", "city": "office",
                   "venue": "office", "platform": "website", "portal": "careers portal"}
        for w, word in generic.items():
            if w in k:
                return word
        if "company" in k or "organi" in k or "firm" in k:
            return pick("company")
        if any(w in k for w in ("your name", "recruiter", "hr", "sender", "manager", "signature")):
            return pick("hr")
        if any(w in k for w in ("name", "candidate", "applicant", "student", "job seeker")):
            return pick("name")
        if any(w in k for w in ("position", "role", "job title", "designation", "job")):
            return pick("role")
        if "time" in k:
            return pick("time")
        if "date" in k or "day" in k:
            return pick("date")
        return ""

    out = _PLACEHOLDER.sub(repl, text)
    return re.sub(r"[ \t]{2,}", " ", out)


def mostly_devanagari(text: str) -> bool:
    letters = [c for c in text if c.isalpha()]
    return bool(letters) and sum("\u0900" <= c <= "\u097f" for c in letters) / len(letters) > 0.3


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=2000)
    ap.add_argument("--model", default="qwen2.5:7b-instruct-q4_K_M")
    ap.add_argument("--out", default="data/synthetic/synthetic_offers_llm.jsonl")
    ap.add_argument("--seed", type=int, default=11)
    ap.add_argument("--backend", choices=["ollama", "transformers"], default="ollama")
    ap.add_argument("--briefs", choices=["base", "extended"], default="base",
                    help="extended adds 13 more patterns, 5 writing styles and bans placeholders (for training data)")
    a = ap.parse_args()
    scam_briefs, genuine_briefs = dict(SCAM_BRIEFS), dict(GENUINE_BRIEFS)
    if a.briefs == "extended":
        scam_briefs.update(SCAM_BRIEFS_EXTRA)
        genuine_briefs.update(GENUINE_BRIEFS_EXTRA)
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
            family, brief = rng.choice(list((scam_briefs if label else genuine_briefs).items()))
            channel = rng.choice(CHANNELS)
            if a.briefs == "extended":
                style = rng.choice(STYLES)
                prompt = PROMPT_EXTENDED.format(channel=channel, city=rng.choice(CITIES), brief=brief, style=style)
            else:
                style = ""
                prompt = PROMPT.format(channel=channel, city=rng.choice(CITIES), brief=brief)
            try:
                text = clean(backend.generate(prompt, temperature=rng.uniform(0.7, 1.0), max_new_tokens=300))
                if a.briefs == "extended":
                    if mostly_devanagari(text):  # asked for Hinglish, got broken Devanagari: drop
                        continue
                    text = fill_placeholders(text, rng)
            except Exception as e:  # noqa: BLE001
                print("generation failed, retrying:", e)
                time.sleep(2)
                continue
            key = " ".join(text.lower().split())
            if len(text) < 60 or key in seen:
                continue
            seen.add(key)
            f.write(json.dumps({"text": text, "label": int(label), "source": "synthetic_llm", "generator": backend.name,
                                "family": family, "group": f"{backend.name}#{family}",
                                "channel": channel, "style": style}, ensure_ascii=False) + "\n")
            f.flush()
            written += 1
            if written % 50 == 0:
                print(f"{written}/{a.n}")
    print(f"done: {written} examples in {out}")


if __name__ == "__main__":
    main()
