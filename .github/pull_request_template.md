## Summary
<!-- What does this PR change and why? Link an issue or describe the user/system impact. -->

## Change Type
- [ ] `feat` (new feature or UX capability)
- [ ] `fix` (bug fix)
- [ ] `improve` (prompt tuning, loop checks, context engineering, performance)
- [ ] `docs` / `chore` (documentation, CI, tooling)

## Scope & Safety Check
- [ ] Does **not** modify Week 5 frozen modules (`models/`, `generation/`, `prompts/`, `planning/`, `docs/schema.md`) unless explicitly approved
- [ ] Preserves source-grounding & human-in-the-loop approval invariants
- [ ] No secrets, `.env` values, or personal local paths committed

## Verification
- [ ] `uv run python -m pytest -q` passed
- [ ] `npm --prefix frontend run build && npm --prefix frontend run lint` passed
- [ ] Verified in local dev or Vercel preview deployment (if UI changed)
