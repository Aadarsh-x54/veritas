"""Run the real explanation path with a real LLM and measure how often its answer is grounded.

For each offer: rules + classifier + blend -> explain(..., llm=backend). Reports how many LLM answers
were accepted, how many were rejected by the grounding check (and which facts were invented), and
how many failed to parse. Writes reports/explainer_check.md.

Usage:
    python training/check_explainer_llm.py --backend ollama --model qwen2.5:7b-instruct
    python training/check_explainer_llm.py --backend transformers --model Qwen/Qwen2.5-1.5B-Instruct --n 20
    python training/check_explainer_llm.py --backend transformers --model Qwen/Qwen2.5-0.5B-Instruct \
        --adapter model/explainer-lora --n 20      # after `make lora`
"""
from __future__ import annotations

import argparse
import json
import time
from collections import Counter
from pathlib import Path

from common import REPORTS, ROOT, load_split
from llm_backends import make_backend
from veritas.analyzer import Analyzer
from veritas.explain import SYSTEM, build_prompt, check_answer, parse_llm_json
from veritas.rules import run_rules


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--backend", choices=["ollama", "transformers"], default="ollama")
    ap.add_argument("--model", default="qwen2.5:7b-instruct")
    ap.add_argument("--adapter", default=None)
    ap.add_argument("--n", type=int, default=20, help="test-split offers to add to the 10 samples")
    ap.add_argument("--out", default=str(REPORTS / "explainer_check.md"))
    a = ap.parse_args()

    backend = make_backend(a.backend, a.model, a.adapter)
    backend.check()
    analyzer = Analyzer()
    offers = [(p.stem, p.read_text(encoding="utf-8")) for p in sorted((ROOT / "samples").glob("*.txt"))]
    test = load_split("test")
    syn = test[test.source != "emscad"].sample(min(a.n, int((test.source != "emscad").sum())), random_state=1)
    offers += [(f"test:{r.group}", r.text) for r in syn.itertuples()]

    rows, outcome, invented = [], Counter(), Counter()
    t0 = time.time()
    for name, text in offers:
        res = analyzer.analyze(text)  # template explanation (VERITAS_USE_LLM may be off)
        flags = run_rules(res["text"])
        raw = backend.generate(build_prompt(res["text"], res["verdict"], res["score"], flags), system=SYSTEM,
                               temperature=0.0, max_new_tokens=350, json_mode=True)
        try:
            data = parse_llm_json(raw)
            answer = str(data["summary"]) + " " + " ".join(map(str, data.get("next_steps", [])))
            bad = check_answer(answer, res["text"], flags, res["score"])
            status = "rejected" if bad else "accepted"
            invented.update(bad)
        except Exception:  # noqa: BLE001
            data, bad, status = None, [], "unparseable"
        outcome[status] += 1
        rows.append({"offer": name, "verdict": res["verdict"], "score": res["score"], "status": status,
                     "invented": bad, "summary": (data or {}).get("summary", raw[:200])})
        print(f"{name:55s} {res['verdict']:15s} {status}", flush=True)

    n = len(rows)
    lines = [f"# Explainer check: {backend.name}", "",
             f"{n} offers (10 samples + {n - 10} held-out synthetic test offers), greedy decoding, "
             f"{(time.time() - t0) / n:.1f} s per offer on this machine.", "",
             "| Outcome | Count | Share |", "|---|---|---|"]
    for k in ("accepted", "rejected", "unparseable"):
        lines.append(f"| {k} | {outcome[k]} | {outcome[k] / n:.0%} |")
    lines += ["", "*Accepted*: every number, email, URL and handle in the answer appears in the offer, so it is shown "
              "to the user. *Rejected* or *unparseable*: the user sees the deterministic template instead, so no "
              "invented fact reaches the screen either way.", ""]
    if invented:
        lines += ["Problems caught by the check: " +
                  ", ".join(f"`{k}` ×{v}" for k, v in invented.most_common(12)), ""]
    lines += ["## Answers", "", "| Offer | Verdict | Outcome | Summary written by the model |", "|---|---|---|---|"]
    for r in rows:
        summ = " ".join(str(r["summary"]).split()).replace("|", "/")[:260]
        why = ("; ".join(r["invented"]) if r["invented"] else "").replace("|", "/")
        lines.append(f"| {r['offer']} | {r['verdict']} ({r['score']}) | {r['status']}{' (' + why + ')' if why else ''} | {summ} |")
    Path(a.out).write_text("\n".join(lines) + "\n")
    print("\n".join(lines[:12]))


if __name__ == "__main__":
    main()
