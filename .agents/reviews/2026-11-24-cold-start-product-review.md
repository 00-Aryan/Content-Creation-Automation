# Cold-Start Product and Technical Review

- **Reviewed commit:** `3abe33c` on `main`
- **Date:** 2026-11-24
- **Method:** Clean `git archive`, fresh install, isolated data, real browser use, API probes, and a limited live Gemini run
- **Not touched:** Your running app on ports 3000 and 8000, your `data/`, and your Viral Reel Studio files

## Verdict

**The product direction is strong, but the current build is not safe to use for publishing.** The biggest risk is not missing features. The app can produce invented facts, then label them approved and verified.

The clipper's renderer is the strongest working part. The next milestone should be one trustworthy path from topic to rendered reel, followed by real performance tracking.

## What I could not verify

- I checked all 19 commits by metadata and by running their combined result. I did not line-review all 40,870 added lines.
- Live quality testing was cut short by Gemini `429` rate limits. The prompt-injection case fell back before reaching the model, and the non-AI sourdough case never ran.
- YouTube download, real Whisper transcription, and Instagram or YouTube analytics were not tested.
- Uncommitted clipper changes appeared during this review. They appear to address the empty-RAG bug, but I did not run them.

## Top findings

| Priority | Finding | Evidence | Required outcome |
|---|---|---|---|
| P0 | Fake facts can be approved | With no API key, a test source saying 31% became "3x throughput" and "40% lower memory", then showed `8.3/10`, `Approved`, `Numbers Verified`, and `Ready for production` | Fallback output must be a clearly blocked draft and can never pass review |
| P0 | Critic failure becomes approval | In a live run, the critic got `429`, but the system used hardcoded scores and returned `approved: true`, 75% confidence, `used_fallback: false` | Failed critic means `not evaluated`, and finalization is blocked |
| P0 | Number verification is not real | The script changed "31%" to "over 30%" and the UI still passed it | Every number must match a source span |
| P0 | Main clipper flow returns nothing at `3abe33c` | UI job completed with 0 clips and no message because `rag_hybrid` never indexed the video | Commit and test the in-progress fix, and show an explicit empty state |
| P0 | Any website can call the local API | CORS reflected `https://evil.example` with credentials, and file-path errors reveal whether local files exist | Allow only local frontend origins and restrict file paths |
| P1 | Clean checkout is not healthy | 1,859 passed, 11 failed, 1 xfailed; `faster-whisper` and `chromadb` are not in committed dependencies; mypy reports 232 errors | One green `check` command from a clean clone |
| P1 | Script generation is too slow under rate limits | One script took 345 seconds and made 5 model calls, with retries | Show progress, cap retries, and reduce calls |
| P1 | Director output can corrupt the hook | Overlay became `Animated LLM chat interface with a spinning loadin` | Validate overlay length and reject scene descriptions |
| P1 | CCA to Viral Reel Studio is not a real contract | CCA exports `beats`, while Studio reads `scenes`; a 3-beat export loaded as 1 scene | One versioned `ReelSpec` used by both |
| P1 | No learning loop exists | No analytics routes or dashboard exist in FastAPI or Next.js | Manual metrics first, then API sync |
| P2 | Topic inbox is overwhelming | Fetch took about 2.5 minutes with no progress and returned 1,974 unranked items, including stale and `unknown` entries | Show a ranked top 20 by default |
| P2 | Work is easy to lose | Refresh returns to Step 1, and clipper jobs live in memory | Persist runs and restore the latest one |

## Role-by-role assessment

**CEO:** The opportunity is a creator system that turns trusted knowledge or long videos into reels and learns what performs. Do not expand tracks yet. Success for the next phase is 15 published reels from one frozen prompt version.

**CTO:** LangGraph, FastAPI, and Next.js are reasonable, but the system now has 41,850 source lines and overlapping old and new paths. Choose one production path, then retire Streamlit and old orchestration after parity.

**Product manager:** The main job should be "Give me a reel I can trust and post today." The app currently exposes internal concepts like rubrics, tiers, RAG, and confidence before the user reaches that result.

**Developer:** The modular contracts are a good base. The largest risks are silent exception handling, oversized UI files, stale tests, and dependencies that exist only in the working tree.

**AI engineer:** The Strategist, Writer, Critic, Director structure is sensible. Prompts need claim IDs, schema-enforced outputs, and a clear distinction between generated, repaired, unevaluated, and failed states.

**Harness engineer:** Tests prove many components but not the promise users care about. Add golden end-to-end evals for fake numbers, source drift, provider failure, injection, empty clips, and renderer handoff.

**LLM evaluator:** Current scores cannot be trusted because offline and failed-critic paths use fixed values. Publish confidence must be withheld until it is calibrated against real post performance.

**UX expert:** The visual flow is clean, and the mobile start screen had no horizontal overflow. Trust language is the main UX defect. Replace "Verified" and "Ready" unless a real check passed, and show progress for long jobs.

## How to make it generic

Do not make the code generic by adding more `if track == ...` branches. Keep one engine and move domain differences into a versioned **Content Pack**:

```yaml
pack_id: ai_engineering
audience: ...
promise: ...
voice: ...
source_policy: ...
allowed_claim_types: ...
formats: [explainer, myth_bust, checklist]
hook_patterns: ...
rubric: ...
examples: ...
render_style: ...
```

Use one shared flow:

```text
Source -> Evidence -> Claims -> Angle -> Script -> Verify -> ReelSpec -> Render -> Publish -> Metrics
```

- **Education** starts from a topic and evidence.
- **Clipper** starts from transcript moments and uses the same verification and ReelSpec.
- **Gaming, finance, or storytelling** become Content Packs unless they need a truly different input tool.
- **Viral Reel Studio** owns rendering only and consumes `ReelSpec v1`.

## Recommended order

1. **Trust gate:** Remove fake fallback content, block failed evaluation, and verify every number.
2. **Reliable path:** Commit the clipper fix, secure the API, and make the clean clone green.
3. **ReelSpec v1:** Connect CCA scripts and clipper output to Viral Reel Studio.
4. **Golden evals:** Add 20 reference cases across grounding, hooks, failure modes, and render handoff.
5. **Production test:** Publish 15 reels using one frozen prompt version.
6. **Learning loop:** Add manual metrics, then YouTube and Instagram sync, then prompt tuning.
7. **Generic packs:** Add a second domain only after the first pack produces reliable reels.

The earlier shrink-in-place spec should not be run as written, because the architecture has changed since it was drafted.
