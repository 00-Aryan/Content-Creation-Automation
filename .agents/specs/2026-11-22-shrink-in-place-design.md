# Shrink-in-Place Repo Cleanup: Product and Design Spec

- **Status:** Draft for owner approval
- **Date:** 2026-11-22
- **Owner and only user:** Aryan
- **Implementer:** Antigravity `agy` CLI
- **Planner and reviewer of plans:** Claude Code
- **Baseline commit:** `ef1b53e` on `main`

## 1. Problem

The repo is a solo creator tool carrying the machinery of a multi-user platform. About 31% of source code (8,356 of 26,934 lines) is custom jobs, events, metrics, audit, notifications, and subscribers, and its six database tables contain 0 rows.

The agent workflow is also too heavy. Phase 3A took about 93 minutes after its code commit, and 56 of those minutes were error-taxonomy updates, even though the full test suite takes 19 seconds and a strict type check takes 27 seconds. These timings come from commit timestamps, so they may include idle time.

If this is not fixed, every future feature pays this cost, including the dashboard, Instagram and YouTube tracking, and script tuning.

## 2. Why now

The owner wants one reliable Education pipeline that produces posted reels and improves from real results. The repo must be easy to change before those features are added.

## 3. Goals

| Goal | Baseline | Target | How to measure |
|---|---:|---:|---|
| Smaller active source | 26,934 lines | 17,500 lines or fewer | Count `.py` lines under `src/content_creation` |
| Fast automated check | No single command | 60 seconds or less | `uv run python scripts/check.py` |
| Fast agent review loop | About 93 minutes after code | 15 minutes or less for a normal task | Commit timestamps on the next three tasks |
| Less required agent reading | Up to about 56,000 tokens for one agent | 2,500 tokens or fewer | Size of `AGENTS.md` plus one agent definition |
| Behavior preserved | Pages 1 to 5 and generation commands work | Same behavior | Characterization test, tests, and page checks |

## 4. Non-goals

- **No new product features.** Dashboard, platform APIs, the readiness score, and wiring the Strategist chain are later projects.
- **No framework migration.** LangGraph, PydanticAI, Langfuse, FastAPI, and a new frontend are out of scope.
- **No script or prompt changes.** `src/content_creation/models/`, `src/content_creation/generation/`, `prompts/`, and `src/content_creation/tracks/education/prompts/` remain frozen.
- **No schema migration or data deletion.** Files under `data/` and the existing SQLite tables stay in place.
- **No remote changes by agents.** Agents do not push, merge, or change Render.
- **No loss of LinkedIn or newsletter code.** They stay available but on hold.

## 5. User stories

- As the owner, I want to give `agy` one prompt and get a small reviewed change quickly, so that I spend my day making content.
- As the owner, I want the app's creator pages to keep working after cleanup, so that I can continue making scripts.
- As the owner, I want removed systems recoverable from a git tag, so that cleanup is low risk.
- As the owner, I want one short rules file, so that agents stop following obsolete instructions.
- As the next implementer, I want clear module boundaries, so that the dashboard and tracking can be added without touching unrelated code.

## 6. Approaches considered

1. **Shrink in place (chosen by owner).** Tag the repo, cut the few connections to the operations layer, delete it, then tidy what remains. The app works after each stage and each commit can be reverted. Some older structure remains for later passes.
2. **Build a new core beside the old one (rejected).** It would produce the cleanest structure, but means maintaining two systems and delays tracked posts.
3. **Adopt a framework stack now (rejected).** The current chain is three linear calls, so frameworks would add complexity before solving a real problem. Self-hosted tracing is also a poor fit for 8 GB of RAM.

## 7. Target shape

Keep these packages:

```text
src/content_creation/
  application/  cli/  collectors/  domains/  generation/  inference/
  inputs/  models/  planning/  prompts/  scoring/  security/  shared/
  storage/  tracks/  ui/  utils/  workflow/
  platform/storage/
```

Remove these packages:

```text
jobs/  events/  metrics/  audit/  notifications/  subscribers/
platform/observability/
```

Also remove `ui/pages/6_operations_dashboard.py`, `ui/components/notification_panel.py`, and the `event-*`, `metrics-*`, and `audit-*` CLI commands.

Human review history stays in `data/review_history/`. Normal observability becomes Python `logging` plus the existing pipeline JSONL logs.

## 8. Requirements

### P0: Stage 0, safety baseline

- Create local tag `archive/pre-shrink-2026-11-22` at the baseline commit and work on branch `refactor/shrink-in-place`.
- Do not stage or modify the untracked `reels/` folder, `.env`, or `data/`.
- Add `scripts/check.py`. It runs Ruff lint, pytest without coverage, and a mypy error-count ratchet, then exits non-zero on failure.
- Remove coverage from default pytest `addopts`, because it causes Windows file-lock failures. Coverage remains available as an explicit command.
- Fix the leaked `topic_id` loop-variable bug in `application/content_intelligence_service.py`, then remove its strict `xfail`. The two current failures must pass.
- Add one offline characterization test using a fake inference provider. It must cover staged topic, score, brief, content intelligence, storyboard, asset generation, manifest, and review approval.

**Accepted when:** `scripts/check.py` passes on the branch with no live network calls.

### P0: Stage 1, fast agent workflow

- Replace `AGENTS.md` with a current rules file of 800 words or fewer.
- Update `CLAUDE.md` and `GEMINI.md` to point to `AGENTS.md` and remove stale status, test counts, and phase scope.
- Add `.agents/agents/builder.md`. It changes only the files needed for one task, runs `scripts/check.py`, makes local commits, and never pushes or merges.
- Add `.agents/agents/reviewer.md`. It is read-only, reviews `git diff main...HEAD`, and reports only correctness, scope, and frozen-path issues.
- Keep each new agent definition to 700 words or fewer.
- Move the eight current agents to `docs/archive/agents/` so agy no longer discovers them.
- Keep these active skills: `windows-python-hygiene`, `security-and-cost-guard`, `systematic-debugging`, `test-driven-development`, and `verification-before-completion`. Move other `.agents/skills/` entries to `docs/archive/skills/`.
- Error-taxonomy updates stop. A task writes a short note only if it finds a new recurring failure.

**Accepted when:** `agy agents` lists `builder` and `reviewer`, and does not list the retired agents.

### P0: Stage 2, disconnect the operations layer

- In `workflow/workflow_action_executor.py`, replace event publishing with structured `logging`. Action results and review transitions must not change.
- In `ui/services/client.py`, remove notification and operations methods, plus operations-related database bootstrapping.
- In `ui/app.py`, remove the notification panel and links to the operations page.
- Remove registration of observability CLI commands.
- In `platform/storage/database.py`, keep `get_db_path` and `create_connection`. Remove imports of operations schemas and stop creating those tables. Existing tables are left in place.

**Accepted when:** no module outside the packages being deleted imports them, and pages 1 to 5 render without exceptions.

### P0: Stage 3, delete the operations layer

- Delete the packages and files listed in section 7.
- Delete tests only when they exclusively test deleted code. Edit mixed tests so that their core assertions remain.
- Remove tests of the retired issue runner when its scripts are removed in Stage 4.

**Accepted when:** `scripts/check.py` passes, the characterization test passes, and active source is 17,500 lines or fewer.

### P0: Stage 4, repo tidy

- Move historical reports to `docs/archive/`, including old task cards, phase reports, handoffs, QA reports, verification reports, and the error taxonomy.
- Keep the active docs small: `docs/README.md`, `docs/project-context.md`, `docs/schema.md`, `docs/voice-and-style.md`, `docs/platform/`, and `docs/refactor/adrs/`.
- Add `docs/CURRENT_STATE.md` as the single source for current status. Do not put test counts in any other active document.
- Create `docs/architecture.md` with the actual pipeline and package map.
- Rewrite the README around local solo use and remove unsupported claims such as "zero hallucination" and stale test badges.
- Archive `WORK_QUEUE.md`, `TASK_SPEC.md`, `agent_flow.md`, `fixer.md`, `ISSUES_REVIEW.md`, `content-factory-implementation-plan.md`, and `testing pipeline.md`.
- Remove issue-runner automation: `scripts/issue_runner.py`, `scripts/issue-runner.sh`, `scripts/issue_pr_body.py`, `scripts/issue_scope_guard.py`, `scripts/create_issues_api.py`, and `run-tasks.sh`.
- Replace the four GitHub workflows with one workflow that runs `scripts/check.py`.

**Accepted when:** every `.md` path referenced by active docs exists, and no active doc contains a `file:///home/` link.

### P1: Stage 5, formatting

- Replace Black and isort with Ruff.
- Run formatting in one isolated commit and exclude the frozen paths from section 4.

**Accepted when:** `git diff -w` for that commit shows no meaningful code change.

### P2: Future design constraints

Do not block these later projects:

1. Connect the pinned queue to the real Strategist, Writer, and Director chain.
2. Add grounding and the pre-publish readiness score using the approved content rules.
3. Add post tracking and a dashboard for YouTube Shorts and Instagram.
4. Add prompt versions and memory based on measured post performance.

## 9. Execution rules

- Use one commit per stage, or several small commits when a stage is large.
- Run the builder for one stage, then the reviewer, then stop for owner approval.
- If a stage needs a frozen path or changes user-visible behavior, stop and report it.
- If `scripts/check.py` fails twice for the same cause, stop and report the failure.

## 10. Risks

| Risk | Mitigation |
|---|---|
| Hidden dependency on deleted code | Disconnect first, then delete, with an import check |
| Generation behavior changes | Offline characterization test before removal |
| Lost history or audit needs | Local archive tag and retained review history |
| Render uses a removed path | Streamlit entrypoint stays the same; owner checks deployment before pushing |
| Large deletion is hard to review | Stage-based commits and diff-only reviewer |

## 11. Success check

The project is complete when:

- All P0 acceptance checks pass.
- The owner can run pages 1 to 5 locally.
- The owner can complete one manual topic through asset generation.
- The next normal agent task finishes its post-code check and review in 15 minutes or less.

## 12. Left to the builder

- Exact implementation of `scripts/check.py`, within the requirements above.
- Exact fake-provider test fixture.
- Exact wording of active docs, provided they remain concise and accurate.
- Exact Ruff rule selection, starting with low-noise correctness rules.

## 13. Decisions made by Claude for owner review

- Remove the issue-runner automation because it belongs to the old queue workflow.
- Keep existing SQLite tables instead of dropping them, to avoid unnecessary data operations.
- Keep `WorkflowActionExecutor` for now because it protects human review. Simplifying it is a later pass.
- Keep Render deployment files unchanged, but do not treat Render as a required workflow.
