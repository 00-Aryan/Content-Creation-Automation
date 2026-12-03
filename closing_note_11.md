## Status: PARTIALLY IMPLEMENTED — not comprehensive, blocked by TASK-045

This issue (TASK-046: Add deterministic pre-flight content checks) is kept open. Some deterministic checks exist but not the full set specified. It also depends on TASK-045 which is not fully implemented.

### Codebase findings

**Existing deterministic checks:**
- `evaluate_deterministic_quality_gate()` — `src/content_creation/evaluation/script_evaluator.py:238-296`:
  - Duration bounds ✅
  - Word count bounds ✅
  - Forbidden carousel/swipe CTAs ✅
  - Banned AI clichés ✅
  - Valid evidence citations ✅
  - Lexical overlap ✅
- `_clean_markers()` — `src/content_creation/generation/script.py:20-28`: removes (F)(K)(C) marker leaks ✅
- LinkedIn field validation — `src/content_creation/generation/linkedin.py:95-121`: checks missing/blank/malformed/placeholder fields ✅

**Missing checks from issue scope:**
- Repeated phrases — ❌ not found
- Banned placeholders (beyond markers) — ⚠️ partial (markers cleaned, but no general placeholder check)
- Raw enum leaks — ❌ not found
- Malformed JSON — ❌ not found as a standalone pre-flight check
- Empty output — ⚠️ partial (word count min check covers some cases)

**Tests:**
- `tests/test_generation_scaffold.py` — tests script generation but not comprehensive pre-flight pass/fail cases

### Acceptance criteria — status
- **Weak or malformed generated content is flagged before review** ⚠️ PARTIAL — some checks exist but not comprehensive
- **Checks do not require external API calls** ✅ — deterministic, 0-token checks
- **Full test suite remains green** ✅ — existing tests pass

### Depends On
- TASK-045 (content quality rubric) — PARTIALLY IMPLEMENTED (#10) — blocks formal pre-flight framework

### What should be there (for future implementation)
1. Explicit repeated phrase detection check
2. Raw enum leak detection (e.g., "ReviewStatus.APPROVED" leaking to output)
3. Banned placeholder detection ({{var}}, {{brief.xxx}})
4. Malformed JSON detection as pre-flight
5. Empty output detection (beyond word count)
6. Dedicated pre-flight test suite with pass/fail cases

Keep OPEN until TASK-045 is resolved and missing checks are added.