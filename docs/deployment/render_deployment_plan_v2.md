# Deployment Plan v2 — FastAPI + Next.js, $0/month

**Date:** 2026-12-05
**Status:** DRAFT — awaiting approval before implementation
**Supersedes:** [render_deployment_plan.md](render_deployment_plan.md) (Streamlit-only, June 2026)
**Context:** Per the 2026-11-24 pivot, the active app is FastAPI + Next.js + LangGraph + a clipper. The Streamlit app currently live on Render was never updated for this and will be retired once this ships.

Decisions locked in for this plan:
- Streamlit app is **retired**, not kept as a fallback.
- **No spend.** Backend → Render **free** web service (native Python, no Docker). Frontend → Vercel **free** Hobby tier.
- **Split scope:** the clipper (ffmpeg + faster-whisper + ChromaDB) is **not** exposed in this cloud deploy — it needs a real persistent disk and headroom for ffmpeg/whisper that Render's free tier doesn't give you for $0. It keeps running locally (`uvicorn` on your own machine) when you want to use it. Topics / scripts / workflow — the core content pipeline — go live in the cloud.

---

## 1. Target architecture

```
┌──────────────────────┐        HTTPS         ┌───────────────────────────┐
│  Vercel (free)         │  ───────────────▶   │  Render (free web service) │
│  Next.js frontend       │   NEXT_PUBLIC_API_   │  FastAPI + uvicorn          │
│  (frontend/)            │   BASE_URL            │  topics / scripts /         │
│                         │  ◀───────────────   │  workflow routers only      │
└──────────────────────┘      JSON over CORS   │  (clipper router excluded)  │
                                                └───────────────────────────┘

Clipper (ffmpeg + whisper + chromadb) → stays on your own PC, run locally via
`uvicorn content_creation.api.app:app` when you need it. Not reachable from
the Vercel frontend's production build.
```

## 2. Why the clipper doesn't fit $0 cloud hosting

- Render's free web service plan has **no persistent disk option** (that's paid-tier only) — `data/`, the Chroma index, and the whisper model cache would all be wiped on every redeploy.
- 512MB RAM free-tier instance running ffmpeg transcode + faster-whisper (`base.en`) + ChromaDB concurrently is a real OOM risk even for occasional single-user use.
- The core API (topics/scripts/workflow) doesn't touch any of that — it's light JSON + Gemini calls, and its own `data/` writes (briefs, scored topics, manifests) are small enough that an occasional wipe on redeploy is a minor annoyance, not a functional blocker, for a single-user MVP.

So: ship the light half for free now; revisit the clipper's hosting once there's budget (the $7/mo Starter-tier version from the earlier draft is still the right path later — see `git log` for the superseded version if you want to resurrect it).

---

## 3. Changes needed

### 3.1 Split the FastAPI app into a cloud entrypoint and the full (local) one

Add `src/content_creation/api/app_cloud.py`:

```python
"""Cloud-deployable FastAPI app: topics/workflow/scripts only, no clipper.

The clipper router depends on ffmpeg + faster-whisper + a persistent ChromaDB
index, none of which fit Render's free tier. Run the full app (content_creation.api.app:app)
locally when you need clipper endpoints.
"""

from content_creation.api.app import create_app

app = create_app(include_clipper=False)
```

And in `src/content_creation/api/app.py`, make the clipper router mount optional:

```python
def create_app(include_clipper: bool = True) -> FastAPI:
    ...
    application.include_router(topics_router, prefix="/topics", tags=["Topics"])
    application.include_router(workflow_router, prefix="/workflow", tags=["Workflow"])
    application.include_router(scripts_router, prefix="/scripts", tags=["Scripts"])
    if include_clipper:
        application.include_router(clipper_router, prefix="/clipper", tags=["Clipper"])
    ...

app = create_app()
```

This keeps `content_creation.api.app:app` (full app, used locally) unchanged in behavior, and gives Render a separate `app_cloud:app` that never imports/mounts clipper routes — so the heavy deps (`chromadb`, `fastembed`, `faster-whisper`) don't even need to be importable in that environment (optional follow-up: move them to an `rag`/`clipper` extras group in `pyproject.toml` so the free-tier build doesn't install them at all, saving build time/disk — not required, just faster builds).

### 3.2 CORS — restrict once the Vercel URL is known

`src/content_creation/api/app.py` currently has `allow_origins=["*"]`. Tighten it:

```python
allow_origins=[
    "https://<your-vercel-project>.vercel.app",
    "http://localhost:3000",
],
```

### 3.3 No Dockerfile, no render.yaml disk block

Render's free native-Python runtime (no Docker) is enough here since ffmpeg isn't needed for this entrypoint. **Status: done** — reused the existing `content-creation-automation` Render service (same URL, same free-tier slot) instead of creating a second one; just edited its Build/Start Command in place.

- **Build command (live):** `curl -LsSf https://astral.sh/uv/install.sh | sh && export PATH="$HOME/.local/bin:$PATH" && uv pip install -p .venv -e .`
  A bare `uv pip install -e .` (no `--system`, relying on auto-detection) was tried first per [render_runtime_debug_report.md](render_runtime_debug_report.md)'s primary recommendation, but on this service it didn't reliably land `uvicorn` on `PATH` (`uvicorn: command not found`, exit 127). The explicit `-p .venv` target (the report's "alternative fix") is what actually worked.
- **Start command (live):** `.venv/bin/uvicorn content_creation.api.app_cloud:app --host 0.0.0.0 --port $PORT`
  Same lesson: a bare `uvicorn ...` command intermittently failed with `command not found` even after the build fix; the explicit `.venv/bin/` path (matching how the old Streamlit start command already referenced `.venv/bin/streamlit`) is reliable.
- **Env vars (set in Render dashboard, never committed):** `GEMINI_API_KEY`, `OPENROUTER_API_KEY` (optional), `PYTHON_VERSION=3.11`.
- No `CONTENT_FACTORY_ROOT` persistent mount — accept that `data/` resets on redeploy (see §2).
- Verified: `GET /health` → `{"status":"healthy","service":"content-creation-api",...}`; `GET /clipper/jobs/x` → generic FastAPI 404 (confirming the clipper router is genuinely unmounted, not just failing).

### 3.4 Frontend — no code changes

`frontend/` is a stock Next.js 14 app. Vercel free Hobby tier auto-detects `next build` / `next start`.

- Vercel project env var: `NEXT_PUBLIC_API_BASE_URL=https://content-creation-automation.onrender.com`
- `frontend/.env.local` stays `http://localhost:8000` for local dev (already correct, gitignored).
- Since the clipper isn't live in this deploy, the frontend's clipper workspace UI will error against the cloud API — either hide that nav entry behind an env flag, or just leave it (it'll show a clean `404`/`not found` from FastAPI, not a crash) and fix visibility later if it bothers you day-to-day.

---

## 4. Rollout sequence

1. ✅ Added `create_app(include_clipper: bool = True)` + `app_cloud.py` as in §3.1, with tests. [PR #63](https://github.com/00-Aryan/Content-Creation-Automation/pull/63), merged.
2. CORS left at `allow_origins=["*"]` for now (step 7 below, pending the Vercel URL).
3. ✅ PR, green CI, merged to `main`.
4. ✅ **Render (done, in place):** reused the existing `content-creation-automation` service — edited its Build/Start Command to §3.3's values instead of creating a new service. Streamlit's process was replaced the moment the Start Command deploy went live; no separate "retire" step needed. Verified via `/health` and `/clipper/jobs/x`.
5. **Vercel dashboard (manual, still to do):** Import repo → root directory `frontend/` → set `NEXT_PUBLIC_API_BASE_URL=https://content-creation-automation.onrender.com` → deploy.
6. Smoke-test: topics → script generation end-to-end through the real frontend, once Vercel is up.
7. Set the real CORS origin (`ALLOWED_ORIGINS` env var on the Render service) once the Vercel URL is known; no redeploy needed beyond a restart, since it's just an env var.
8. Update `README.md`'s "Live Deployment" section and status badge to describe the FastAPI + Next.js stack instead of Streamlit, and mention the clipper is local-only for now.

---

## 5. Known limitations of the $0 setup (accepted, not fixed here)

- `data/` (briefs, scored topics, manifests, analytics) resets on every Render redeploy — no persistent disk on free tier. Fine for a single-user MVP you're actively iterating on; revisit if you start relying on the hosted instance as the real archive.
- Free tier cold-sleeps after ~15 min idle — same wake-up delay you saw on the Streamlit URL today, now on the new API instead.
- Clipper stays local-only; not reachable from the deployed frontend's production backend.
- `TASK-081` (Streamlit scalability) becomes moot once Streamlit is retired — worth closing after cutover.

When there's budget later, the earlier Docker+Starter-tier+clipper-included plan (persistent disk, ffmpeg baked in) is the straightforward upgrade path — nothing here conflicts with it.
