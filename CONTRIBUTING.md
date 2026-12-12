# Contributing to Content Creation Automation

Thanks for contributing! This repo follows **GitHub Flow** so `main` stays deployable at all times (Vercel and Render auto-deploy from `main`).

## 1. Branching Model & Naming

Never commit directly to `main`. Branch from up-to-date `main`, open a Pull Request, wait for CI checks, and **squash-merge** (source branches auto-delete on merge).

Use a descriptive prefix:
- `feat/<short-slug>` — new features or UX capabilities (e.g. `feat/curated-topic-picks`, `feat/telemetry-drawer`, `feat/mcp-tools`)
- `fix/<short-slug>` — bug fixes (e.g. `fix/rss-fetch-timeout`)
- `improve/<short-slug>` — prompt, loop-check, or context-engineering tuning (e.g. `improve/prompt-hooks`, `improve/context-grounding`)
- `docs/<short-slug>` — documentation updates
- `chore/<short-slug>` — CI, tooling, dependency, or repo housekeeping

### Planned Contributor Tracks
- **Topic Discovery (Option A):** `feat/curated-topic-picks` — make "Write My Own Topic" primary + surface a top-ranked teachable shortlist instead of a raw 1,800-item RSS dump.
- **Prompt & Rubric Tuning:** `improve/prompt-*` — hook formulas, critique rubrics, and creator voice alignment.
- **Loop & Grounding Checks:** `improve/loop-checks` — verifier / deterministic gate checks and citation accuracy.
- **Context Engineering:** `improve/context-*` — evidence retrieval, compact prompt packing, and source provenance.
- **Pipeline Telemetry & Token Cost Drawer:** `feat/run-inspector-drawer` — optional right-side inspector drawer showing token spend, latency per stage, and tools/models invoked without cluttering the main canvas.
- **MCP / Tool Integrations:** `feat/mcp-*` — external research, asset, or publishing connectors.

## 2. Commit Messages

Use [Conventional Commits](https://www.conventionalcommits.org/):
- `feat(scope): ...`
- `fix(scope): ...`
- `improve(scope): ...`
- `docs(scope): ...`
- `chore(scope): ...`

## 3. Scope Rules (Read `CLAUDE.md` First)

Before editing backend code, check `CLAUDE.md` ("Week 5 Scope"). Unless a PR explicitly addresses an approved schema/bug fix, avoid modifying frozen modules:
- `src/content_creation/models/`
- `src/content_creation/generation/`
- `prompts/`
- `src/content_creation/planning/`
- `docs/schema.md`

Also preserve source-grounding invariants (`docs/project-context.md`): no ungrounded claims, no auto-publishing without human approval, and never commit `.env` files or API keys (`gitleaks` and `detect-secrets` enforce this).

## 4. Local Development

**Backend (FastAPI):**
```bash
uv sync --all-extras --dev
uv run uvicorn content_creation.api.app:app --reload
```
For the cloud/no-clipper app variant: `uv run uvicorn content_creation.api.app_cloud:app --reload`.

**Frontend (Next.js):**
```bash
npm --prefix frontend ci
npm --prefix frontend run dev
```

## 5. Required Checks Before Opening a PR

Run these locally before pushing:

```bash
# Python tests (must pass with 0 unexpected failures)
uv run python -m pytest -q

# Python formatting & type checks on changed files
uv run black --check <changed-files>
uv run isort --check-only <changed-files>
uv run mypy --explicit-package-bases <changed-files>

# Frontend build & lint
npm --prefix frontend run build
npm --prefix frontend run lint
```

On every PR to `main`, GitHub Actions runs **Test Suite**, **Frontend Build & Lint**, **Code Quality** (`black`, `isort`, `mypy`), and **Secret Scan** (`gitleaks`), and Vercel generates a preview URL for UI verification.
