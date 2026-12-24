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


def test_concept_check_rejects_reasons_without_a_flag():
    from veritas.explain import check_answer
    text = "Offer from TCS. Pay the refundable training fee of Rs 2,999 to tcshr@ybl."
    flags = run_rules(text)
    assert check_answer("It asks you to pay a training fee, so do not pay.", text, flags, 95) == []
    assert check_answer("There are discrepancies between the location and contact details.", text, flags, 95)
    assert check_answer("It offers a low salary and skips the interview.", text, flags, 95)
    assert check_answer("There is pressure to act quickly.", text, flags, 95)


def test_llm_answer_with_unsupported_reason_falls_back():
    fake = lambda prompt: json.dumps({"summary": "This is a scam: the recruiter is pushing you to act quickly.",
                                      "next_steps": ["Do not pay."]})
    text = "Please pay the registration fee of Rs 2,499 to hr22@ybl."
    exp = explain(text, "Likely scam", 97, run_rules(text), llm=fake)
    assert exp["source"].startswith("template")


def test_denied_concerns_are_not_claims():
    from veritas.explain import check_answer
    text = "Following your interviews we are pleased to offer you the role. We never charge any fee."
    ok = "This reads like a genuine offer. We found no requests for money and no mismatched email addresses."
    assert check_answer(ok, text, run_rules(text), 0) == []
    assert check_answer("There are discrepancies in the details.", text, run_rules(text), 0)


def test_quoted_links_from_the_offer_are_grounded():
    from veritas.explain import check_answer
    text = "Pay the LMS access fee of Rs 1,499. Pay here: rzp.io/l/kestrel42"
    answer = "It asks you to pay a fee (\u201cPay here: rzp.io/l/kestrel42\u201d)."
    assert check_answer(answer, text, run_rules(text), 99) == []


def test_tolerant_json_parsing():
    from veritas.explain import parse_llm_json
    raw = 'Here you go: {"summary": "It asks for a fee ("Pay Rs 999 now"). Do not pay.", "next_steps": ["Do not pay.", "Report it."]}'
    data = parse_llm_json(raw)
    assert data["summary"].startswith("It asks for a fee") and data["next_steps"] == ["Do not pay.", "Report it."]
    import pytest
    with pytest.raises(ValueError):
        parse_llm_json("not json at all")


def test_claims_of_absence_are_rejected():
    from veritas.explain import check_answer
    text = "Pay a refundable registration fee of Rs 2,499 to confirm."
    bad = "The offer includes a registration fee of Rs 2,499 which is not mentioned in the offer text."
    assert check_answer(bad, text, run_rules(text), 100)
