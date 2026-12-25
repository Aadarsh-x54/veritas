"""Edge cases: obfuscated text, tricky negations, Hinglish, and API safety behaviour."""
import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image

import veritas.api as api
from veritas.rules import normalize, run_rules

client = TestClient(api.app)


def rules(text):
    return {f.rule for f in run_rules(normalize(text))}


# ------------------------------------------------------------------ normalisation
def test_normalize_keeps_length_and_maps_stylised_text():
    text = "𝐏𝐚𝐲 𝐫𝐞𝐠𝐢𝐬𝐭𝐫𝐚𝐭𝐢𝐨𝐧 𝐟𝐞𝐞\u200b of ₹999\u00a0now"
    out = normalize(text)
    assert len(out) == len(text)
    assert "Pay registration fee" in out and "\u200b" not in out and "\u00a0" not in out


def test_stylised_scam_is_caught():
    assert "fee_request" in rules("𝐏𝐚𝐲 𝐭𝐡𝐞 𝐫𝐞𝐠𝐢𝐬𝐭𝐫𝐚𝐭𝐢𝐨𝐧 𝐟𝐞𝐞 of Rs 999 today")


def test_offsets_valid_after_normalisation():
    from veritas.analyzer import Analyzer
    r = Analyzer().analyze("Hello\u200b there.\n𝐏𝐚𝐲 registration fee of Rs 999 within 24 hours.")
    for f in r["flags"]:
        assert r["text"][f["start"]:f["end"]] == f["quote"]


# ------------------------------------------------------------------ negation
@pytest.mark.parametrize("text", [
    "There is no refund of the registration fee of Rs 2,000.",
    "A non-refundable security deposit of Rs 1500 is required.",
    "We do not ask for money, but a training fee of Rs 999 is mandatory.",
    "No interview needed. Pay the joining fee of Rs 1,000.",
])
def test_scam_phrasings_that_contain_negative_words(text):
    assert "fee_request" in rules(text)


@pytest.mark.parametrize("text", [
    "We never charge any registration fee.",
    "Infosys does not charge any fee at any stage of the recruitment process.",
    "Beware: no genuine employer will ask for a security deposit.",
    "There is no registration fee, and no deposit of any kind.",
])
def test_real_denials_stay_clean(text):
    assert "fee_request" not in rules(text)


# ------------------------------------------------------------------ phrasing coverage
@pytest.mark.parametrize("text,rule", [
    ("A fee of Rs 1,499 has to be paid before joining.", "fee_request"),
    ("Charges of ₹750 are payable for the ID.", "fee_request"),
    ("Registration ke liye Rs 999 jama karo aaj hi.", "fee_request"),
    ("Fees jama karni hogi, 1500 rupees.", "fee_request"),
    ("Details ke liye WhatsApp pe contact karo.", "messaging_only"),
    ("Baaki baat Telegram par karenge, Telegram pe message karo.", "messaging_only"),
])
def test_more_phrasings(text, rule):
    assert rule in rules(text)


def test_long_input_is_fast():
    import time
    text = ("Please pay attention to the following details about the role. " * 400)[:20000]
    t0 = time.perf_counter()
    run_rules(text)
    assert time.perf_counter() - t0 < 2.0


# ------------------------------------------------------------------ API safety
def test_security_headers():
    r = client.get("/health")
    for h in ("x-content-type-options", "content-security-policy", "referrer-policy", "x-frame-options"):
        assert h in r.headers
    assert r.json()["version"]


def test_rate_limit(monkeypatch):
    monkeypatch.setattr(api, "RATE_N", 2)
    monkeypatch.setattr(api, "RATE_WINDOW", 60)
    api._hits.clear()
    body = {"text": "Your interview with our team is scheduled for Monday at 10 am."}
    codes = [client.post("/analyze", json=body).status_code for _ in range(3)]
    assert codes[:2] == [200, 200] and codes[2] == 429
    api._hits.clear()


def test_unexpected_error_is_generic(monkeypatch):
    class Boom:
        def analyze(self, text):
            raise ValueError("secret internal detail")
    monkeypatch.setattr(api, "get_analyzer", lambda: Boom())
    r = TestClient(api.app, raise_server_exceptions=False).post(
        "/analyze", json={"text": "A perfectly ordinary message about a job interview."})
    assert r.status_code == 500 and "secret" not in r.text


def test_validation_error_does_not_echo_input():
    r = client.post("/analyze", json={"text": "x" * 50_000, "note": "private.person@gmail.com"})
    assert r.status_code == 422 and "too long" in r.json()["detail"] and "private.person" not in r.text
    r = client.post("/analyze", json={"wrong": "private.person@gmail.com"})
    assert r.status_code == 422 and "private.person" not in r.text


def test_huge_image_rejected():
    buf = io.BytesIO()
    Image.new("1", (7000, 7000), 1).save(buf, "PNG")
    r = client.post("/analyze-file", files={"file": ("big.png", buf.getvalue(), "image/png")})
    assert r.status_code == 415 and "too large" in r.json()["detail"]


def test_password_pdf_rejected():
    import pymupdf
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), "Pay the training fee of Rs 2,500.")
    data = doc.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="secret", owner_pw="owner")
    r = client.post("/analyze-file", files={"file": ("locked.pdf", data, "application/pdf")})
    assert r.status_code == 415 and "password" in r.json()["detail"].lower()


def test_image_detected_by_content_not_name():
    from tests_helpers import text_png
    png = text_png("Pay registration fee of Rs 1999\nwithin 24 hours to confirm.")
    r = client.post("/analyze-file", files={"file": ("upload.bin", png, "application/octet-stream")})
    assert r.status_code == 200 and "fee_request" in {f["rule"] for f in r.json()["flags"]}


def test_sample_titles_do_not_give_away_answers():
    titles = " ".join(s["title"].lower() for s in client.get("/samples").json())
    assert len(client.get("/samples").json()) == 10
    for word in ("scam", "fake", "genuine", "fraud"):
        assert word not in titles


# ------------------------------------------------------------------ false-positive guards
@pytest.mark.parametrize("text,rule", [
    ("We will contact you within 24 hours if you are shortlisted.", "urgency"),
    ("The role needs someone who can join immediately.", "urgency"),
    ("Urgent requirement for a staff nurse in our ICU.", "urgency"),
    ("Respond immediately to customer tickets during your shift.", "urgency"),
    ("Health insurance cost is covered by the company.", "fee_request"),
    ("We offer direct placement and contract roles.", "no_interview"),
    ("Visit our websites.Microsoft partners are welcome.", "domain_mismatch"),
])
def test_everyday_phrases_do_not_fire(text, rule):
    assert rule not in rules(text)


@pytest.mark.parametrize("text", [
    "Offer valid till tonight only.",
    "Kindly treat this as urgent.",
    "Pay within 24 hours or the offer will be cancelled.",
    "Please confirm immediately to block your slot.",
    "Complete the payment today, otherwise your seat will be given to another candidate.",
])
def test_pressure_still_fires(text):
    assert "urgency" in rules(text)


@pytest.mark.parametrize("text,rule", [
    ("We kindly request that you accept the offer without any further interviews.", "no_interview"),
    ("We're thrilled to offer you a direct hire without needing to go through any further interviews.", "no_interview"),
    ("We've decided to continue our discussions through Telegram or WhatsApp.", "messaging_only"),
])
def test_phrasings_found_in_llm_dev_set(text, rule):
    assert rule in rules(text)


def test_interview_process_is_not_flagged():
    assert "no_interview" not in rules("The process has an aptitude test followed by two interviews.")
    assert "messaging_only" not in rules("We will share the schedule on WhatsApp; the official invite comes by email.")


# ------------------------------------------------------------------ Hindi / Hinglish
@pytest.mark.parametrize("text,rule", [
    ("रजिस्ट्रेशन फीस ₹999 जमा करें।", "fee_request"),
    ("24 घंटे के अंदर भुगतान करें।", "urgency"),
    ("बिना इंटरव्यू सीधी जॉइनिंग।", "no_interview"),
    ("आधार और पैन कार्ड भेजें।", "sensitive_documents"),
    ("व्हाट्सएप पर संपर्क करें।", "messaging_only"),
    ("लैपटॉप के लिए ₹2999 शुल्क।", "pay_for_equipment"),
    ("घर बैठे पैसे कमाएं, सिर्फ वीडियो लाइक करें।", "task_scam"),
    ("Registration fees lagegi Rs 499, jaldi pay karo.", "fee_request"),
    ("Bina interview direct joining.", "no_interview"),
    ("Sirf whatsapp pe baat karo.", "messaging_only"),
    ("Like karo aur ghar baithe paise kamao.", "task_scam"),
    ("Aadhaar aur bank details bhejo verification ke liye.", "sensitive_documents"),
    ("Laptop ke liye charge 2999 dena hoga.", "pay_for_equipment"),
])
def test_hindi_and_hinglish(text, rule):
    assert rule in rules(text)


@pytest.mark.parametrize("text", [
    "हम कोई फीस नहीं लेते। इंटरव्यू के बाद ऑफर लेटर ईमेल पर आएगा।",
    "Hum koi fees nahi lete, interview ke baad offer milega.",
    "Registration fees nahi lagegi, ye bilkul free hai.",
])
def test_hindi_denials_stay_clean(text):
    assert "fee_request" not in rules(text)


def test_classifier_input_masks_denied_requests_only():
    from veritas.rules import mask_denials
    denied = mask_denials("Acme never asks candidates to pay any registration fee or a security deposit.")
    assert "veritasdeniedrequest" in denied and "registration fee" not in denied
    real = mask_denials("Pay the registration fee of Rs 999 now.")
    assert "veritasdeniedrequest" not in real and "registration fee" in real


def test_disclaimer_offer_scores_low():
    from veritas.analyzer import Analyzer
    r = Analyzer().analyze("Beware of fraud: Kaveri Labs never asks candidates to pay any registration fee, "
                           "security deposit or charge for a laptop. Hi Priya, your interview for Data Analyst is "
                           "confirmed for 4 May at our Chennai office. Contact ritu@kaverilabs.ai to reschedule.")
    # no red flag fires, and the score stays far from "Likely scam" (it can sit near the low
    # Suspicious threshold, which is set for recall; see README "Reading these honestly")
    assert r["flags"] == [] and r["score"] < 35, r["score"]
