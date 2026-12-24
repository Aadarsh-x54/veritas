"""Build a grounded explanation dataset for optional LoRA fine-tuning of the explainer LLM.

Each example is a chat triple: the explainer system prompt, the exact user prompt the backend
sends (verdict + flags + offer), and a target JSON answer. Targets are written from the flags only,
with several phrasings, and each one must pass ``check_answer`` (facts and reasons) so the model is never
trained on an invented fact.

Usage: python training/make_explanation_dataset.py --n 400
"""
from __future__ import annotations

import argparse
import json
import random

from common import ROOT, load_split
from veritas.analyzer import Analyzer
from veritas.rules import run_rules
from veritas.explain import NEXT_STEPS, REPORT_STEP, SYSTEM, build_prompt, check_answer

OPENERS = {
    "Likely scam": ["This message has the hallmarks of a job scam.", "This offer is very likely a scam.",
                    "Several parts of this offer match well-known job scams."],
    "Suspicious": ["Some parts of this offer are worrying.", "This offer needs checking before you trust it.",
                   "This may be genuine, but it shows warning signs."],
    "Likely genuine": ["This offer reads like a genuine one.", "Nothing here looks like a typical scam.",
                       "This looks like a normal recruitment message."],
}


def target(rng: random.Random, verdict: str, flags: list) -> dict:
    opener = rng.choice(OPENERS[verdict])
    if flags:
        named = [f"{f.title.lower()} (\u201c{' '.join(f.quote.split())[:90]}\u201d)" for f in flags[:2]]
        body = " The main concern: " + "; also ".join(named) + "."
        steps = []
        for f in flags:
            s = NEXT_STEPS[f.rule]
            if s not in steps:
                steps.append(s)
        steps = steps[:3]
    else:
        body = " We found no requests for money, no chat-only recruiter and no mismatched email addresses."
        steps = ["Confirm the offer on the company's official careers page.",
                 "Never pay any fee at any later stage."]
    if verdict == "Likely scam":
        body += " Do not pay or share personal details."
    if verdict != "Likely genuine":
        steps.append(REPORT_STEP)
    return {"summary": opener + body, "next_steps": steps}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=400)
    ap.add_argument("--seed", type=int, default=3)
    ap.add_argument("--out", default=str(ROOT / "data/explanations/train.jsonl"))
    a = ap.parse_args()
    rng = random.Random(a.seed)
    train = load_split("train")
    syn = train[train.source != "emscad"].sample(frac=1, random_state=a.seed)
    em = train[train.source == "emscad"].sample(frac=1, random_state=a.seed)
    pool = list(syn.itertuples())[: int(a.n * 0.8)] + list(em.itertuples())[: int(a.n * 0.4)]
    analyzer = Analyzer()
    written, rejected = 0, 0
    with open(a.out, "w", encoding="utf-8") as f:
        for row in pool:
            if written >= a.n:
                break
            text = row.text[:3000]
            res = analyzer.analyze(text)
            flags = run_rules(text)
            t = target(rng, res["verdict"], flags)
            # targets must pass the same two-part check that live answers face
            if check_answer(t["summary"] + " " + " ".join(t["next_steps"]), text, flags, res["score"]):
                rejected += 1
                continue
            f.write(json.dumps({"messages": [
                {"role": "system", "content": SYSTEM},
                {"role": "user", "content": build_prompt(text, res["verdict"], res["score"], flags)},
                {"role": "assistant", "content": json.dumps(t, ensure_ascii=False)},
            ]}, ensure_ascii=False) + "\n")
            written += 1
    print(f"wrote {written} examples to {a.out} ({rejected} rejected by the grounding check)")


if __name__ == "__main__":
    main()
