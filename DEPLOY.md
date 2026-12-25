# Deploying Veritas

Veritas is one container (FastAPI serving the API and the website), plus an optional Ollama container for
LLM-written explanations. It stores nothing, so there is no database to back up.

## Sizing

| Setup | RAM | CPU | Notes |
|---|---|---|---|
| App only (template explanations) | 1 GB | 1 vCPU | ~15 ms per text check, OCR 1–3 s per screenshot |
| App + Ollama 7B (q4) | 8–10 GB | 4 vCPU | explanations take 5–20 s on CPU; a GPU makes them ~1 s |
| App + Ollama 1.5B/3B | 4 GB | 2–4 vCPU | cheaper; measure with `training/check_explainer_llm.py --backend ollama` first |

## Option A: your own server (VPS) with HTTPS

1. Get a small Ubuntu server (1 GB+ RAM), and point your domain's **A record** at its IP.
2. Install Docker: `curl -fsSL https://get.docker.com | sh`
3. Deploy:
   ```bash
   git clone https://github.com/Aadarsh-x54/veritas && cd veritas
   cp deploy/.env.example .env && nano .env        # set DOMAIN and VERITAS_CORS
   docker compose -f docker-compose.prod.yml up -d --build
   ```
   Caddy gets a Let's Encrypt certificate automatically. Open `https://<your domain>`.
4. With the LLM explainer: set `VERITAS_USE_LLM=1` in `.env`, then
   `docker compose -f docker-compose.prod.yml --profile llm up -d --build`.
5. Update later: `git pull && docker compose -f docker-compose.prod.yml up -d --build`.

## Option B: Render (no server to manage)

New → Blueprint → choose the repo. `render.yaml` sets everything up, and Render provides HTTPS. This runs without the LLM
(template explanations), which is fine: the score and flags do not depend on it.

## Option C: Railway / Fly.io / any Docker host

Build `backend/Dockerfile` with the repo root as context, expose port 8000, set `VERITAS_TRUST_PROXY=1`
(they all sit behind a proxy), `VERITAS_USE_LLM=0`, and use `/health` as the health check.

## Before going public: checklist

- [ ] `VERITAS_TRUST_PROXY=1` **only** behind a proxy you control (otherwise clients can fake their IP and dodge the rate limit)
- [ ] `VERITAS_CORS` set to your own domain
- [ ] `VERITAS_STORE_OFFERS=0` (the default); if you turn it on, publish a privacy notice and get consent
- [ ] HTTPS working; HSTS is sent by Caddy
- [ ] `/health` monitored (UptimeRobot or similar, free)
- [ ] Rate limit suits your traffic. It is per process: run **one** uvicorn worker per container, and scale with more containers behind the proxy
- [ ] The About page's accuracy table is current (`make eval` before each release)
- [ ] The footer's "aid to judgement, not a guarantee" text stays visible

## Operations

- **Logs** contain method, path, status, timing and text length only. Emails and phone numbers are redacted. Offer text is never logged.
- **Health:** `GET /health` reports the classifier, whether Ollama is reachable, and the thresholds.
- **Model updates:** retrain (`make train`), commit `model/` and `reports/`, redeploy. The app always loads the classifier that `model/blend.json` was fitted for.
