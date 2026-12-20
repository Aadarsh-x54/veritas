import json

from veritas.explain import REPORT_STEP, explain, template_explanation, ungrounded_facts
from veritas.rules import run_rules

OFFER = "Pay registration fee of Rs 2,499 to UPI hr22@ybl within 24 hours."


def test_template_is_grounded():
    flags = run_rules(OFFER)
    exp = template_explanation("Likely scam", 97, flags)
    assert exp["source"] == "template"
    assert not ungrounded_facts(exp["summary"] + " " + " ".join(exp["next_steps"]), OFFER)
    assert REPORT_STEP in exp["next_steps"]


def test_genuine_template_without_flags():
    exp = template_explanation("Likely genuine", 4, [])
    assert "none of the warning signs" in exp["summary"]


def test_llm_output_accepted_when_grounded():
    fake = lambda prompt: json.dumps({"summary": "The offer asks for a registration fee of Rs 2,499 via UPI.",
                                      "next_steps": ["Do not pay.", "Verify the company."]})
    exp = explain(OFFER, "Likely scam", 97, run_rules(OFFER), llm=fake)
    assert exp["source"].startswith("ollama")


def test_llm_output_rejected_when_inventing_facts():
    fake = lambda prompt: json.dumps({"summary": "This company was reported 4,312 times at scamwatch.example.org.",
                                      "next_steps": ["Call 98765 43210."]})
    exp = explain(OFFER, "Likely scam", 97, run_rules(OFFER), llm=fake)
    assert exp["source"].startswith("template")


def test_llm_failure_falls_back():
    def boom(prompt):
        raise TimeoutError
    assert explain(OFFER, "Likely scam", 97, run_rules(OFFER), llm=boom)["source"] == "template"


def test_prompt_contains_only_flags_and_text():
    from veritas.explain import build_prompt
    flags = run_rules(OFFER)
    prompt = build_prompt(OFFER, "Likely scam", 97, flags)
    assert OFFER in prompt and all(f.quote in prompt for f in flags)
