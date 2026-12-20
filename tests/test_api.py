import io
import logging

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFont

from conftest import SAMPLES
from veritas.api import app

client = TestClient(app)


def test_health():
    r = client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok" and body["stores_offers"] is False


def test_analyze_scam_sample():
    text = (SAMPLES / "scam_01_registration_fee_email.txt").read_text()
    r = client.post("/analyze", json={"text": text})
    assert r.status_code == 200
    body = r.json()
    assert body["verdict"] == "Likely scam" and 0 <= body["score"] <= 100
    for flag in body["flags"]:
        assert body["text"][flag["start"]:flag["end"]] == flag["quote"]
    assert body["explanation"]["summary"] and body["explanation"]["next_steps"]


def test_analyze_genuine_sample():
    text = (SAMPLES / "genuine_01_offer_letter.txt").read_text()
    body = client.post("/analyze", json={"text": text}).json()
    assert body["verdict"] == "Likely genuine"


@pytest.mark.parametrize("payload,status", [({"text": "hi"}, 422), ({}, 422), ({"text": ""}, 422)])
def test_analyze_rejects_bad_input(payload, status):
    assert client.post("/analyze", json=payload).status_code == status


def _png(text):
    img = Image.new("RGB", (1400, 420), "white")
    d = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("DejaVuSans.ttf", 34)
    except OSError:
        font = ImageFont.load_default(size=34)
    for i, line in enumerate(text.split("\n")):
        d.text((40, 40 + i * 60), line, fill="black", font=font)
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def test_analyze_file_image_ocr():
    png = _png("Congratulations, you are selected.\nPay registration fee of Rs 1999\nwithin 24 hours to confirm.")
    r = client.post("/analyze-file", files={"file": ("offer.png", png, "image/png")})
    assert r.status_code == 200, r.text
    body = r.json()
    assert "registration" in body["text"].lower()
    assert "fee_request" in {f["rule"] for f in body["flags"]}


def test_analyze_file_pdf():
    import pymupdf
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Offer letter. Pay the training fee of Rs 2,500 via UPI hr22@ybl today.")
    r = client.post("/analyze-file", files={"file": ("offer.pdf", doc.tobytes(), "application/pdf")})
    assert r.status_code == 200, r.text
    assert "payment_channel" in {f["rule"] for f in r.json()["flags"]}


def test_analyze_file_rejects_unsupported():
    r = client.post("/analyze-file", files={"file": ("x.exe", b"MZ" + b"0" * 100, "application/octet-stream")})
    assert r.status_code == 415


def test_logs_do_not_contain_offer_or_pii(caplog):
    from veritas.logging_utils import redact
    assert "[email]" in redact("write to a.b@gmail.com") and "[phone]" in redact("call +91 9876543210")
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    logger = logging.getLogger("veritas.api")
    for f in logger.handlers[0].filters:
        handler.addFilter(f)
    logger.addHandler(handler)
    try:
        client.post("/analyze", json={"text": "Secret phrase zebra. Email me at secret.person@gmail.com or +91 9876543210 now please."})
    finally:
        logger.removeHandler(handler)
    out = stream.getvalue()
    assert "zebra" not in out and "secret.person" not in out and "9876543210" not in out
    assert "analysed" in out


def test_frontend_served():
    r = client.get("/")
    assert r.status_code == 200 and "Veritas" in r.text
    assert client.get("/about").status_code == 200
    assert client.get("/report").status_code == 200
