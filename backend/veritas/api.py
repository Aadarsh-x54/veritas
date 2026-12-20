"""Veritas HTTP API.

    POST /analyze       {"text": "..."}             -> analysis
    POST /analyze-file  multipart file (image/PDF)  -> analysis (+ "extracted_text")
    GET  /health                                    -> status

Privacy: offers are processed in memory and never written to disk or logs. Log lines contain only
request metadata (path, status, timing, sizes) and pass through a filter that strips emails and
phone numbers. Set VERITAS_STORE_OFFERS=1 to opt in to saving offers (off by default).
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .analyzer import MAX_CHARS, get_analyzer
from .explain import OLLAMA_HOST, OLLAMA_MODEL, USE_LLM
from .logging_utils import get_logger
from .ocr import UnsupportedFile, extract_text

log = get_logger("veritas.api")
MAX_UPLOAD = 8 * 1024 * 1024
STORE = os.environ.get("VERITAS_STORE_OFFERS", "0") == "1"
STORE_DIR = Path(os.environ.get("VERITAS_STORE_DIR", "stored_offers"))
ROOT = Path(__file__).resolve().parents[2]
FRONTEND = Path(os.environ.get("VERITAS_FRONTEND_DIR", ROOT / "frontend"))
SAMPLES = Path(os.environ.get("VERITAS_SAMPLES_DIR", ROOT / "samples"))
REPORTS = Path(os.environ.get("VERITAS_REPORTS_DIR", ROOT / "reports"))

@asynccontextmanager
async def lifespan(_app):
    a = get_analyzer()  # load the model once, before the first request
    log.info("model ready: %s", a.classifier.name)
    yield


app = FastAPI(title="Veritas", version="1.0.0", lifespan=lifespan,
              description="Fake job and internship offer detector. Offers are not stored.")
app.add_middleware(CORSMiddleware, allow_origins=os.environ.get("VERITAS_CORS", "*").split(","),
                   allow_methods=["GET", "POST"], allow_headers=["*"])


class AnalyzeIn(BaseModel):
    text: str = Field(..., min_length=1, max_length=MAX_CHARS * 2)


@app.middleware("http")
async def access_log(request: Request, call_next):
    t0 = time.perf_counter()
    response = await call_next(request)
    if not request.url.path.startswith("/assets"):
        log.info("%s %s -> %s in %.0f ms", request.method, request.url.path, response.status_code,
                 (time.perf_counter() - t0) * 1000)
    return response


def _maybe_store(text: str, result: dict):
    if not STORE:
        return
    STORE_DIR.mkdir(parents=True, exist_ok=True)
    name = hashlib.sha256(text.encode()).hexdigest()[:16]
    (STORE_DIR / f"{name}.json").write_text(json.dumps({"stored_at": datetime.now(timezone.utc).isoformat(),
                                                        "text": text, "score": result["score"]}))


def _run(text: str) -> dict:
    if len(text.strip()) < 20:
        raise HTTPException(422, "Please paste the full offer - at least a sentence or two.")
    result = get_analyzer().analyze(text)
    log.info("analysed %d chars: score=%s flags=%d explanation=%s", len(text), result["score"],
             len(result["flags"]), result["explanation"]["source"])
    _maybe_store(text, result)
    return result


@app.post("/analyze")
def analyze(body: AnalyzeIn):
    return _run(body.text)


@app.post("/analyze-file")
async def analyze_file(file: UploadFile = File(...)):
    data = await file.read(MAX_UPLOAD + 1)
    if len(data) > MAX_UPLOAD:
        raise HTTPException(413, "File is larger than 8 MB.")
    if not data:
        raise HTTPException(422, "The file is empty.")
    try:
        text = extract_text(data, file.content_type, file.filename or "")
    except UnsupportedFile as e:
        raise HTTPException(415, str(e)) from e
    if len(text.strip()) < 20:
        raise HTTPException(422, "We could not read enough text from this file. Try pasting the text instead.")
    result = _run(text)
    result["extracted_text"] = True
    return result


@app.get("/health")
def health():
    a = get_analyzer()
    ollama = "disabled"
    if USE_LLM:
        import urllib.request
        try:
            urllib.request.urlopen(f"{OLLAMA_HOST}/api/tags", timeout=1.5)
            ollama = "reachable"
        except Exception:  # noqa: BLE001
            ollama = "unreachable (template explanations in use)"
    return {"status": "ok", "classifier": a.classifier.name, "llm": OLLAMA_MODEL, "ollama": ollama,
            "stores_offers": STORE,
            "thresholds": {"suspicious": a.blend.t_suspicious, "scam": a.blend.t_scam}}


def _sample_title(stem: str) -> str:
    words = stem.split("_")[2:]
    return " ".join(words).capitalize().replace("Whatsapp", "WhatsApp").replace("whatsapp", "WhatsApp")


@app.get("/samples")
def samples():
    """The sample offers in /samples, for the 'try a sample' list."""
    out = []
    for f in sorted(SAMPLES.glob("*.txt")):
        kind = "Scam" if f.name.startswith("scam_") else "Genuine"
        out.append({"id": f.stem, "title": _sample_title(f.stem), "kind": kind, "text": f.read_text(encoding="utf-8")})
    # interleave so the list is not grouped by answer
    scams = [s for s in out if s["kind"] == "Scam"]
    genuine = [s for s in out if s["kind"] == "Genuine"]
    mixed = [x for pair in zip(scams, genuine) for x in pair] + scams[len(genuine):] + genuine[len(scams):]
    for s in mixed:
        s["kind"] = "Sample " + str(mixed.index(s) + 1)
    return mixed


@app.get("/metrics")
def metrics():
    """Headline evaluation numbers from reports/metrics.json (written by training/evaluate.py)."""
    path = REPORTS / "metrics.json"
    if not path.exists():
        raise HTTPException(404, "No evaluation yet. Run `make train`.")
    m = json.loads(path.read_text())
    t = m["blend"]["thresholds"]
    key = f"final_score>={t['suspicious']}_(Suspicious_or_worse)"
    labels = {"All test data": "All held-out data", "EMSCAD test (public postings)": "Public job postings (EMSCAD)",
              "Synthetic India held-out (unseen templates)": "Indian offers (synthetic, unseen templates)",
              "LLM-written offers (external, never trained on)": "Indian offers written by an AI model (external test)"}
    rows = [{"name": labels.get(k, k), **{x: v[key][x] for x in ("precision", "recall", "f1", "n")}}
            for k, v in m["slices"].items()]
    clf = m["classifier"]
    label = ("fine-tuned DistilRoBERTa" if "distilroberta" in clf else
             "TF-IDF with logistic regression (baseline)" if clf == "tfidf-logreg" else clf)
    return {"classifier": clf, "classifier_label": label, "thresholds": t, "rows": rows, "date": m["date"]}


@app.exception_handler(HTTPException)
async def http_error(_: Request, exc: HTTPException):
    return JSONResponse({"detail": exc.detail}, status_code=exc.status_code)


# ----------------------------------------------------------------------------- frontend
if FRONTEND.exists():
    app.mount("/assets", StaticFiles(directory=FRONTEND / "assets"), name="assets")

    @app.get("/", include_in_schema=False)
    def index():
        return FileResponse(FRONTEND / "index.html")

    @app.get("/{page}", include_in_schema=False)
    def page(page: str):
        name = page if page.endswith(".html") else f"{page}.html"
        path = (FRONTEND / name).resolve()
        if path.parent != FRONTEND.resolve() or not path.exists():
            return FileResponse(FRONTEND / "404.html", status_code=404)
        return FileResponse(path)
