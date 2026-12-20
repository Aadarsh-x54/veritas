import pytest

from veritas.rules import RULE_IDS, run_rules, segments


def rules(text):
    return {f.rule for f in run_rules(text)}


@pytest.mark.parametrize("text,rule", [
    ("Pay a registration fee of Rs 999 to confirm your seat.", "fee_request"),
    ("A refundable security deposit of ₹2,000 is mandatory.", "fee_request"),
    ("Please pay the LMS access fee of Rs 1,499 to start.", "fee_request"),
    ("You must pay Rs 4,999 for your laptop before dispatch.", "pay_for_equipment"),
    ("Send the amount to hrdesk22@ybl and share the screenshot.", "payment_channel"),
    ("Pay here: rzp.io/l/abc123", "payment_channel"),
    ("Regards, HR Department, TCS. Email: tcs.hr.jobs@gmail.com", "free_email_company"),
    ("Your Amazon offer is ready. Verify at https://amazon-careers.online/offer", "domain_mismatch"),
    ("Please contact me on Telegram @hr_desk_44 for the next step.", "messaging_only"),
    ("Direct joining, no interview.", "no_interview"),
    ("Complete the payment within 24 hours or the offer will be cancelled.", "urgency"),
    ("Part time work from home, earn Rs 3,000 per day.", "unrealistic_pay"),
    ("Internship stipend: Rs 95,000 per month for students.", "unrealistic_pay"),
    ("Like YouTube videos and earn Rs 150 per task.", "task_scam"),
    ("Kindly share your Aadhaar and bank details on WhatsApp.", "sensitive_documents"),
    ("Download the app from bit.ly/xyz123 to continue.", "short_link"),
])
def test_rule_fires(text, rule):
    assert rule in rules(text)


@pytest.mark.parametrize("text,rule", [
    ("Infosys never charges any registration fee at any stage.", "fee_request"),
    ("Beware of fraud: we do not ask for a security deposit.", "fee_request"),
    ("A laptop will be issued to you by the IT team on day one.", "pay_for_equipment"),
    ("Write to careers@infosys.com with questions about your Infosys offer.", "domain_mismatch"),
    ("The process has an aptitude test followed by two interviews.", "no_interview"),
    ("Internship stipend: Rs 15,000 per month.", "unrealistic_pay"),
    ("Senior Engineer offer at INR 32 LPA after three interviews.", "unrealistic_pay"),
])
def test_rule_does_not_fire(text, rule):
    assert rule not in rules(text)


def test_flag_quotes_exact_line_and_offsets():
    text = "Hello Priya.\nPay a registration fee of Rs 999 today.\nRegards"
    flag = next(f for f in run_rules(text) if f.rule == "fee_request")
    assert flag.quote == "Pay a registration fee of Rs 999 today."
    assert text[flag.start:flag.end] == flag.quote
    assert flag.match.lower() in flag.quote.lower()


def test_segments_keep_offsets_for_long_lines():
    text = "A. " * 100 + "Pay the training fee now."
    for seg in segments(text):
        assert text[seg.start:seg.end] == seg.text


def test_every_rule_has_metadata():
    from veritas.rules import RULE_INFO
    assert set(RULE_IDS) == set(RULE_INFO)
    assert all(v["severity"] in {"high", "medium", "low"} for v in RULE_INFO.values())


def test_samples_scams_flagged_genuine_clean():
    from conftest import SAMPLES
    for f in SAMPLES.glob("scam_*.txt"):
        assert any(fl.severity == "high" for fl in run_rules(f.read_text())), f.name
    for f in SAMPLES.glob("genuine_*.txt"):
        assert not [fl for fl in run_rules(f.read_text()) if fl.severity == "high"], f.name


def test_empty_text():
    assert run_rules("") == []
