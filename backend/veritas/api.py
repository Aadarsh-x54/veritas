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
import threading
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .analyzer import MAX_CHARS, get_analyzer
from .explain import OLLAMA_HOST, OLLAMA_MODEL, USE_LLM
from .logging_utils import get_logger
from .ocr import OcrUnavailable, UnsupportedFile, extract_text

log = get_logger("veritas.api")
MAX_UPLOAD = 8 * 1024 * 1024
STORE = os.environ.get("VERITAS_STORE_OFFERS", "0") == "1"
STORE_DIR = Path(os.environ.get("VERITAS_STORE_DIR", "stored_offers"))
ROOT = Path(__file__).resolve().parents[2]
FRONTEND = Path(os.environ.get("VERITAS_FRONTEND_DIR", ROOT / "frontend"))
SAMPLES = Path(os.environ.get("VERITAS_SAMPLES_DIR", ROOT / "samples"))
REPORTS = Path(os.environ.get("VERITAS_REPORTS_DIR", ROOT / "reports"))
VERSION = "1.1.0"

# ---- rate limit: N analyses per client per window (VERITAS_RATE_LIMIT="30/60", 0 disables) ----
_rl = os.environ.get("VERITAS_RATE_LIMIT", "30/60")
RATE_N, RATE_WINDOW = (int(x) for x in _rl.split("/")) if "/" in _rl else (int(_rl), 60)
TRUST_PROXY = os.environ.get("VERITAS_TRUST_PROXY", "0") == "1"  # read X-Forwarded-For behind a proxy
_hits: dict[str, deque] = defaultdict(deque)
_hits_lock = threading.Lock()


def _client_ip(request: Request) -> str:
    if TRUST_PROXY and request.headers.get("x-forwarded-for"):
        return request.headers["x-forwarded-for"].split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def _rate_limited(request: Request) -> int:
    """Return seconds to wait if this client is over the limit, else 0 (and record the hit)."""
    if RATE_N <= 0:
        return 0
    now, key = time.monotonic(), _client_ip(request)
    with _hits_lock:
        q = _hits[key]
        while q and now - q[0] > RATE_WINDOW:
            q.popleft()
        if len(q) >= RATE_N:
            return int(RATE_WINDOW - (now - q[0])) + 1
        q.append(now)
        if len(_hits) > 10_000:  # bound memory: forget idle clients
            for k in [k for k, v in _hits.items() if not v or now - v[-1] > RATE_WINDOW][:5_000]:
                _hits.pop(k, None)
    return 0


SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "X-Frame-Options": "DENY",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    "Content-Security-Policy": ("default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
                                "script-src 'self' 'unsafe-inline'; font-src 'self'; connect-src 'self'; "
                                "frame-ancestors 'none'; base-uri 'none'; form-action 'self'"),
}

@asynccontextmanager
async def lifespan(_app):
    a = get_analyzer()  # load the model once, before the first request
    log.info("model ready: %s", a.classifier.name)
    yield


app = FastAPI(title="Veritas", version=VERSION, lifespan=lifespan,
              description="Fake job and internship offer detector. Offers are not stored.")
app.add_middleware(CORSMiddleware, allow_origins=os.environ.get("VERITAS_CORS", "*").split(","),
                   allow_methods=["GET", "POST"], allow_headers=["*"])


class AnalyzeIn(BaseModel):
    text: str = Field(..., min_length=1, max_length=MAX_CHARS * 2)


@app.middleware("http")
async def access_log(request: Request, call_next):
    t0 = time.perf_counter()
    if request.method == "POST" and request.url.path in ("/analyze", "/analyze-file"):
        wait = _rate_limited(request)
        if wait:
            log.info("%s %s -> 429 rate limited", request.method, request.url.path)
            return JSONResponse({"detail": f"Too many checks in a short time. Please wait {wait} seconds."},
                                status_code=429, headers={"Retry-After": str(wait), **SECURITY_HEADERS})
    try:
        response = await call_next(request)
    except Exception as exc:  # noqa: BLE001 - never leak internals or offer text
        log.error("%s %s -> 500 (%s)", request.method, request.url.path, type(exc).__name__)
        response = JSONResponse({"detail": "Something went wrong on our side. Please try again."}, status_code=500)
    for k, v in SECURITY_HEADERS.items():
        response.headers.setdefault(k, v)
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
        text = await run_in_threadpool(extract_text, data, file.content_type, file.filename or "")
    except UnsupportedFile as e:
        raise HTTPException(415, str(e)) from e
    except OcrUnavailable as e:
        raise HTTPException(503, str(e)) from e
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
    return {"status": "ok", "version": VERSION, "classifier": a.classifier.name, "llm": OLLAMA_MODEL, "ollama": ollama,
            "stores_offers": STORE,
            "thresholds": {"suspicious": a.blend.t_suspicious, "scam": a.blend.t_scam}}


@app.get("/samples")
def samples():
    """Sample offers for the 'try a sample' list, in the order and with the neutral titles of
    samples/index.json (titles do not reveal which samples are scams)."""
    index_path = SAMPLES / "index.json"
    index = json.loads(index_path.read_text(encoding="utf-8")) if index_path.exists() else {}
    files = {f.stem: f for f in SAMPLES.glob("*.txt")}
    order = [k for k in index if k in files] + sorted(k for k in files if k not in index)
    return [{"id": k, "title": index.get(k, k.replace("_", " ")), "kind": f"Sample {i}",
             "text": files[k].read_text(encoding="utf-8")} for i, k in enumerate(order, 1)]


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
              "LLM-written offers, held-out half (external, never trained on or studied)": "Offers written by an AI model, new style (external test)",
              "Real offers, test half (hand-labelled)": "Real offers (hand-labelled)"}
    rows = [{"name": labels.get(k, k), **{x: v[key][x] for x in ("precision", "recall", "f1", "n")}}
            for k, v in m["slices"].items() if "dev half" not in k]
    clf = m["classifier"]
    label = ("fine-tuned DistilRoBERTa" if "distilroberta" in clf else
             "TF-IDF with logistic regression (baseline)" if clf == "tfidf-logreg" else clf)
    return {"classifier": clf, "classifier_label": label, "thresholds": t, "rows": rows, "date": m["date"]}


@app.exception_handler(HTTPException)
async def http_error(_: Request, exc: HTTPException):
    return JSONResponse({"detail": exc.detail}, status_code=exc.status_code)


@app.exception_handler(RequestValidationError)
async def validation_error(_: Request, exc: RequestValidationError):
    # Pydantic's default error echoes the submitted input back; send a plain message instead.
    too_long = any(e.get("type") == "string_too_long" for e in exc.errors())
    msg = (f"That text is too long. Please paste at most {MAX_CHARS * 2:,} characters." if too_long
           else "Please send the offer as JSON: {\"text\": \"...\"}.")
    return JSONResponse({"detail": msg}, status_code=422)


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
