"""Plain-English explanations, grounded only on detected flags and the offer text.

1. If Ollama is reachable, a local model (default qwen2.5:7b-instruct) writes the explanation
   from a prompt that contains ONLY the verdict, the flags with their quoted lines, and the offer.
2. The output is validated: every number, email, URL, UPI ID and @handle it mentions must occur in
   the offer text (or be in a small allowlist such as the 1930 helpline). Anything else is treated
   as an invented fact and the answer is discarded.
3. Otherwise - or if Ollama is not running - a deterministic template builds the explanation from
   the flags. The template can never invent facts because it only re-uses flag quotes.
"""
from __future__ import annotations

import json
import os
import re
import urllib.request

from .rules import Flag

OLLAMA_HOST = os.environ.get("OLLAMA_HOST", "http://localhost:11434")
OLLAMA_MODEL = os.environ.get("VERITAS_LLM", "qwen2.5:7b-instruct")
OLLAMA_TIMEOUT = float(os.environ.get("VERITAS_LLM_TIMEOUT", "40"))
USE_LLM = os.environ.get("VERITAS_USE_LLM", "1") not in ("0", "false", "no")

ALLOWED_FACTS = {"1930", "cybercrime.gov.in", "www.cybercrime.gov.in", "sancharsaathi.gov.in"}

NEXT_STEPS = {
    "fee_request": "Do not pay anything. Real employers never charge to apply, train, verify documents or join.",
    "pay_for_equipment": "Do not pay for a laptop, ID card or kit. Employers provide these at their own cost.",
    "payment_channel": "Do not send money to the UPI ID or payment link in this message.",
    "free_email_company": "Find the company's official careers page yourself and check the offer through the contact listed there.",
    "domain_mismatch": "Type the company's official website address yourself instead of using links in the message.",
    "messaging_only": "Ask for an interview by video call and a written offer from an official company email.",
    "no_interview": "Treat any job that skips interviews as unverified until you speak to the employer directly.",
    "urgency": "Take your time. A genuine offer will still be there after you have checked it.",
    "unrealistic_pay": "Compare the pay with similar roles on trusted job portals before you reply.",
    "task_scam": "Stop replying. Paid 'tasks' later ask you to deposit money that you will not get back.",
    "sensitive_documents": "Do not share Aadhaar, PAN, bank details or OTPs until you have a verified written offer.",
    "short_link": "Do not open the shortened link; ask for the full official address instead.",
}
REPORT_STEP = ("If you have already paid or shared details, call the cybercrime helpline 1930 "
               "or report it at cybercrime.gov.in.")
GENUINE_STEPS = [
    "Confirm the offer through the company's official careers page or a known contact.",
    "Never pay any fee, even later in the process; a genuine employer will not ask.",
]

SYSTEM = (
    "You explain job-offer risk assessments to job seekers in India. You are given the verdict, the "
    "red flags that a rule engine found (each with the exact quoted line), and the offer text. "
    "Rules: use ONLY the information given. Do not add company facts, names, numbers, links, laws or "
    "statistics that are not in the input. Do not mention flags that are not listed. Write plain, calm "
    "English for a non-expert. Reply with JSON only: "
    '{"summary": "<2-3 sentences>", "next_steps": ["<short imperative step>", "..."]} '
    "with 2 to 4 next steps."
)

FACT_RE = re.compile(
    r"[\w.+-]+@[\w-]+(?:\.[\w-]+)*"        # emails, UPI IDs, handles with a domain
    r"|@\w{3,}"                              # social handles
    r"|(?:https?://)?(?:[a-z0-9-]+\.)+[a-z]{2,}(?:/\S*)?"  # urls / domains
    r"|\d[\d,]*(?:\.\d+)?",                  # numbers
    re.I,
)


def _norm(s: str) -> str:
    return re.sub(r"[,\s]", "", s.lower()).rstrip(".")


def ungrounded_facts(output: str, source: str) -> list[str]:
    """Return facts (numbers, emails, URLs, handles) in ``output`` that do not occur in ``source``."""
    src = _norm(source)
    bad = []
    for m in FACT_RE.finditer(output):
        tok = m.group(0).rstrip(".,;:)")
        if not tok or _norm(tok) in ALLOWED_FACTS:
            continue
        if re.fullmatch(r"\d", tok):  # single digits ("2 steps", "1 offer") are not facts
            continue
        if _norm(tok) not in src:
            bad.append(tok)
    return bad


def template_explanation(verdict: str, score: int, flags: list[Flag]) -> dict:
    if not flags:
        summary = ("We found none of the warning signs we check for, such as fees, payment requests, "
                   "chat-only recruiters or mismatched email addresses.")
        if verdict != "Likely genuine":
            summary += (" The wording is still similar to scam messages we have seen, so treat it with "
                        "some care until you have verified it.")
        else:
            summary += " The wording also reads like a typical genuine offer."
        return {"summary": summary, "next_steps": GENUINE_STEPS, "source": "template"}

    high = [f for f in flags if f.severity == "high"]
    lead = (high or flags)[0]
    n = len(flags)
    signs = "one warning sign" if n == 1 else f"{n} warning signs"
    summary = f"This offer shows {signs}. The most serious: {lead.title.lower()} (\u201c{_short(lead.quote)}\u201d)."
    if verdict == "Likely scam":
        summary += " This combination matches common job scams in India, so do not act on it."
    elif verdict == "Suspicious":
        summary += " It may still be real, but verify it independently before you share anything or pay."
    else:
        summary += " The rest of the offer reads like a genuine one, but check this point before you go ahead."
    steps, seen = [], set()
    for f in sorted(flags, key=lambda f: {"high": 0, "medium": 1, "low": 2}[f.severity]):
        step = NEXT_STEPS[f.rule]
        if step not in seen:
            steps.append(step)
            seen.add(step)
    steps = steps[:3]
    if verdict != "Likely genuine":
        steps.append(REPORT_STEP)
    return {"summary": summary, "next_steps": steps, "source": "template"}


def _short(s: str, n: int = 110) -> str:
    s = " ".join(s.split())
    return s if len(s) <= n else s[: n - 1].rsplit(" ", 1)[0] + "\u2026"


def build_prompt(text: str, verdict: str, score: int, flags: list[Flag]) -> str:
    flag_lines = "\n".join(f"{i}. {f.title} - quoted line: \"{f.quote}\"" for i, f in enumerate(flags, 1)) or "None."
    return (f"Verdict: {verdict} (risk score {score} out of 100)\n"
            f"Red flags found:\n{flag_lines}\n\n"
            f"Offer text:\n\"\"\"\n{text[:4000]}\n\"\"\"\n\n"
            "Write the JSON now.")


def _ollama(prompt: str) -> str:
    body = json.dumps({"model": OLLAMA_MODEL, "system": SYSTEM, "prompt": prompt, "stream": False,
                       "format": "json", "options": {"temperature": 0, "num_predict": 350}}).encode()
    req = urllib.request.Request(f"{OLLAMA_HOST}/api/generate", data=body,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=OLLAMA_TIMEOUT) as r:
        return json.loads(r.read())["response"]


def explain(text: str, verdict: str, score: int, flags: list[Flag], llm=None) -> dict:
    """Return {"summary", "next_steps", "source"}; ``llm`` can be injected for tests."""
    fallback = template_explanation(verdict, score, flags)
    if not USE_LLM and llm is None:
        return fallback
    call = llm or _ollama
    try:
        raw = call(build_prompt(text, verdict, score, flags))
        data = json.loads(raw)
        summary = str(data["summary"]).strip()
        steps = [str(s).strip() for s in data.get("next_steps", []) if str(s).strip()][:4]
        if not summary or not steps:
            return fallback
        grounding_source = text + " " + " ".join(f.quote for f in flags) + f" {score} 100"
        if ungrounded_facts(summary + " " + " ".join(steps), grounding_source):
            return {**fallback, "source": "template (LLM output rejected: ungrounded facts)"}
        if verdict != "Likely genuine" and REPORT_STEP not in steps and len(steps) < 4:
            steps.append(REPORT_STEP)
        return {"summary": summary, "next_steps": steps, "source": f"ollama:{OLLAMA_MODEL}"}
    except Exception:  # noqa: BLE001 - Ollama not running, timeout, bad JSON
        return fallback
