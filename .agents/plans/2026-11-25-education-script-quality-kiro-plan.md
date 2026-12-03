# Education Script Quality: Kiro Execution Plan

Status: **Stages 1-9 implemented by Claude on 2026-11-24, uncommitted. Final check paused partway by the owner.**

Final check progress (2026-11-24):
- Done: diff review, full suite (only known baseline failures, 1,936 passed), frontend type check and build, fix for "unknown" summaries counted as source (the running API had not reloaded it).
- Done: 6 live scripts (original 3 topics + 3 new with seed 20261125), saved to `evals/output/final_check_live_scripts.json`. All 6 not approved.
- Done: holdout golden run, `evals/output/education_live_20261124T073936Z.json`. Gates passed 4/4, approved 1/4.
- Gemini hit its 15 requests-per-minute free limit and returned 503s, so many calls used slower free fallback models.
- Left: fresh references for the 3 new topics, blind A/B judging in both orders, sentence-by-sentence fact-check of all scripts, UI state check, before/after report and decision. Main question: are the non-approvals real fact problems or over-strict checks? Teachability is a keyword heuristic (about 790 ready and 634 weak of 1,424 topics). Stage 7 rule 5 (cue order) only logs a mismatch. The deterministic hedge check was removed after live false positives; the Verifier judges qualifiers. The owner switched from Kiro to Claude implementing in 3 batches.
Evidence: `.agents/reviews/2026-11-24-script-quality-benchmark.md`
Base: branch `feat/education-grounding-quota`, commit `198bbc7`

## Goal

Move Education scripts from "approved but distorted" to source-faithful and publishable.

| Metric | Today | Target |
|---|---:|---:|
| Blind CCA score | 6.89 | at least 8.0 |
| Source faithfulness | 6.58 | at least 9.0 |
| Publish-ready scripts | 0 of 3 | at least 10 of 12 |
| Unsupported claims approved | present | 0 |
| Try Again after malformed reply | fails from cache | calls model and recovers |

## Metric update from market research

Checked on 2026-11-24. Platform definitions come from official help pages where available. Startup methods come from vendor pages, and none shows independent proof that its predictions match real retention.

| Source | What they measure | What CCA should copy |
|---|---|---|
| [Instagram Reels](https://metricool.com/instagram-reel-analytics/) | Skip rate in the first 3 seconds, retention chart, share rate | Hook score must later be checked against real skip rate |
| [YouTube Shorts](https://support.google.com/youtube/answer/12220281?hl=en) | Viewed vs swiped away, stayed to watch, engaged views, average view duration | Track hook pass and watch-through separately |
| [OpusClip](https://help.opus.pro/docs/article/virality-score) | Hook, Flow, Value, Trend. Its own guidance says to use the score to sort clips, not pick winners | Show dimension grades and use scores only for ranking drafts |
| [ScriptHook](https://scripthook-ai.vercel.app/), [HookProof](https://www.hookproof.app/), [HookScorer](https://hookscorer.com/) | Script hook score, predicted second-by-second retention, drop-off flags | Flag beats with drop-off risk, labeled as an estimate |
| [Education creator guides](https://www.opus.pro/blog/tiktok-analytics-metrics-growth) | Completion, saves, shares, rewatches. Education tends to earn high saves | Measure saves and shares per reach, not likes |
| [LLM-judge research](https://arxiv.org/html/2406.07791v1) | Position bias, verbosity bias, uneven human agreement | Swap A/B order, use two judges, control length, and check against owner labels |

### Metric changes

1. **Split predicted and real metrics.** Before publishing, call it Pre-publish readiness. After publishing, measure real skip, retention, saves, and shares.
2. **Make faithfulness a gate, not a weight.** Unsupported or overstated claims block review regardless of other scores.
3. **Use five pre-publish dimensions:** Hook, Flow, Value, Clarity, and Shareability. Keep Trend at low weight because Education should favor evergreen lessons.
4. **Add beat-level drop-off risk.** Mark the hook, slow setup, jargon spikes, and late payoff. Never show this as a real retention curve.
5. **Prove the judge first.** Before trusting scores, compare judge decisions with 20 owner-labeled scripts. Target at least 75% agreement and under 20% A/B order flips.
6. **Calibrate with real posts.** After 10 posts, check rank correlation between hook score and real skip rate, and between value score and saves per reach. Lower or remove dimensions that do not predict outcomes.
7. **Normalize by reach.** Store raw counts and calculate saves, shares, and comments per reach or engaged view. Platform denominators differ, so do not mix them in one benchmark.
8. **Do not invent benchmarks.** YouTube publishes no official Shorts targets. Compare the owner's own posts against the owner's median.

## How to run tomorrow

1. Claude gives **one stage prompt at a time**. If Claude is unavailable, copy the next prompt from this file.
2. Kiro implements only that stage and returns the Stage Report.
3. Claude reviews the diff and test output.
4. The owner commits only after the stage passes, then moves to the next stage.
5. After Stage 9, the owner asks Claude to rerun the benchmark.

Never run two stages in one Kiro prompt.

## Rules to paste into Kiro once at session start

```text
You are implementing one approved stage at a time in Content-Creation-Automation.
Read CLAUDE.md, docs/schema.md, docs/prompting-rules.md, and .agents/plans/2026-11-25-education-script-quality-kiro-plan.md.

Hard rules:
- Implement only the stage I give you. Do not start the next stage.
- Do not change gaming behavior. Any Education-only logic must be gated to plugin_id == "ai_engineering". Do not edit gaming prompts, config, or tests.
- Keep all model names in config/models.yaml only.
- Never print, edit, or commit .env or API keys.
- Do not delete data/, caches, topics, or saved scripts.
- Do not commit or push.
- Use the smallest complete change. Reuse existing code. No speculative abstractions or new dependencies.
- Use typed Python, logging, and datetime.now(timezone.utc) in touched code.
- Add tests for new logic. Tests must not call live APIs.
- If a required change touches a frozen file not named in the stage, stop and ask.

Known baseline failures, which must not grow:
tests/test_creative_chain.py::test_creative_chain_with_mock_llm_runner
tests/test_inference_gemini_auth.py::test_brief_generation_continues_on_transient_error
tests/test_inference_gemini_auth.py::test_brief_generation_topic_id_mismatch_records_failure_and_continues
tests/test_manifest.py::TestStoryboardFaultInjectionAndUpstreamProbes::test_asset_generation_skips_when_storyboard_is_zero_byte
tests/test_model_router_and_tiers.py::test_estimate_cost_usd
tests/test_prompt_overlay_and_citations.py::test_education_track_execute_chain_forwards_overlay
tests/test_qa_phase3a_contracts.py::TestPhase3ABoundaryValueAnalysis::test_writer_output_carousel_cta_guard
tests/test_semantic_deduplication.py::test_semantic_deduplication_merges_near_duplicates_with_full_provenance
tests/test_stage1_5_and_dedup_integration.py::test_end_to_end_stage1_5_research_and_pre_stage_3_deduplication
tests/test_utils.py::TestConfig::test_load_env_file_existing
Order-dependent: tests/test_inference_gemini_auth.py::test_brief_generation_auth_abort_zero_sleep_delay

End every stage with this Stage Report:
1. Files changed
2. What changed in 3 to 6 bullets
3. Exact test commands and raw pass/fail summary
4. New failures compared with the baseline
5. Anything skipped, assumed, or not verified
6. git diff --stat
```

## Stage flow

```text
0 Baseline
1 Validated cache -> 2 Structured output and repair -> 3 Honest UI
                    APPROVAL GATE
4 Strategist angle -> 5 Writer claim ledger -> 6 Independent verifier
7 Director and CTA rules -> 8 Format routing and topic gate -> 9 Golden set and metrics
                    Claude reruns benchmark
                    APPROVAL GATE
10 Real performance tracking and calibration
```

---

## Stage 0: Baseline

**Output:** confirmed clean branch and failure list. No code changes.

```text
Stage 0 only. Do not edit files.
Confirm the branch and HEAD, run git status --short, then run:
uv run python -m pytest -q --no-cov --tb=no -p no:cacheprovider
Compare failures with the known baseline. Rerun any extra failure alone to identify order-dependence.
Read the files for Stages 1 and 2 and report any mismatch with the plan. Return the Stage Report.
```

**Pass:** no unexplained new failures. The expected untracked files are this plan and the benchmark report.

---

## Stage 1: Validated cache

**Problem:** `InferenceManager` caches any provider success, including malformed JSON. Try Again then replays it.
**Files:** `src/content_creation/inference/manager.py`, `src/content_creation/ui/services/client.py` (runner path), `src/content_creation/tracks/education/plugin.py` only if needed, new `tests/test_validated_inference_cache.py`.

```text
Stage 1 only: stop malformed LLM replies from being cached or replayed.

Implement:
1. Add an optional validator to InferenceManager.generate, for example validate: Callable[[str], bool] | None = None. Existing callers must behave the same.
2. When a validator is supplied, ignore a cached reply that fails it and call the provider.
3. When a validator is supplied, write to cache only after the reply passes it.
4. A failing fresh reply must not be cached. Let the next fallback model try it when one is available.
5. Do not delete existing cache files. Old poisoned entries are bypassed by read-time validation.
6. For Education strategist, writer, critique, and director calls, pass a validator that checks parseable JSON and that role's required top-level keys. Trace the real path through TieredLLMRunner and keep the current runner call signature compatible.

Tests:
- cached {"pain_pc":"x"} is ignored and the provider is called
- invalid fresh reply is not cached
- valid reply is cached and reused
- no validator keeps old cache behavior
- malformed primary reply can recover through fallback
Return the Stage Report.
```

**Pass:** Try Again on the Hoax topic makes a real model call instead of failing in 0.1 seconds.

---

## Stage 2: Structured output and one repair retry

**Files:** `inference/providers/gemini.py`, `inference/providers/openrouter.py` if supported safely, Education invocation/parsing in `tracks/education/plugin.py`, tests.

```text
Stage 2 only: make Education JSON output reliable.

Implement:
1. Request JSON output from Gemini using the SDK's supported JSON response setting for Education role calls. Do not change non-Education calls.
2. If an Education reply fails JSON parsing or Pydantic validation, retry once with a short repair instruction naming the missing or invalid fields and including the invalid reply.
3. Never retry auth, quota, or network failures through this repair path.
4. Limit repair to one extra call per role.
5. If repair fails, raise a distinct error so the UI can say the AI returned an invalid response. Keep the topic saved.
6. Log role, model, and failure type. Never log API keys or full source text.

Tests:
- pain_pc is repaired on the second call
- second invalid reply gives the invalid-response error
- quota errors make no repair call
- gaming invocation is unchanged
Return the Stage Report.
```

**Pass:** one misspelled key no longer kills a run, and repair adds at most one call.

---

## Stage 3: Honest UI states and clear copy

**Files:** `frontend/src/components/UnifiedScriptReviewScreen.tsx`, and `api/routes/scripts.py` only for the invalid-response message.

```text
Stage 3 only: make the Education review screen honest and easy to understand.

Implement for Education only:
1. With no script, show "Not checked" for citations and cliché checks, show "No script yet", and do not show a scene count or ~10s duration.
2. Separate messages:
   - Quota: "Daily AI limit reached. You can edit manually or try after it resets."
   - Busy: "AI is busy right now. Your topic is saved. Try again."
   - Invalid: "Couldn't finish this script. The AI returned an invalid response. Your topic is saved."
3. Use the matching disabled-input placeholder. Do not say "AI limit reached" during an outage.
4. Replace labels:
   Agency Rubric Weightage Sliders -> What should this script prioritize?
   Fluff-Zero -> Keep it tight
   Before-After -> Clear takeaway
   Technical Depth -> Technical detail
   Approved -> Passed AI review
   Numbers Verified -> Numbers match source
   Multimodal Director Storyboard -> Shot plan
   Deterministic zero-token validation -> Instant checks
   FORMAT: 60S SHORT VIDEO -> 35-55 second video
   Generating High-Retention Video Script... -> Writing your script. This usually takes 15-90 seconds.
5. Hide Loss and Clip Cue Coverage on Education.
6. Make visible action buttons on this screen at least 40px tall on mobile.
Keep gaming labels and behavior unchanged.

Run the frontend type check and build. Return the Stage Report.
```

**Pass:** no empty script displays a "Verified" state.

---

## Approval gate before Stage 4

Stages 4 to 6 change frozen contracts, prompts, and `docs/schema.md`. **Do not start Stage 4 until the owner says "approved Stage 4 schema".**

---

## Stage 4: Strategist angle selector

**Files:** `docs/schema.md`, Education strategist model and prompt, `config/domain_plugins/ai_engineering.yaml`, fallback and tests.

```text
Stage 4 only. The owner approved this schema change.
Replace forced contrarian strategy for ai_engineering with a source-supported angle.

Add to the Education strategist contract, keeping old stored runs readable:
- teachable_point: str
- angle: mechanism | failure_case | surprising_fact | tradeoff | myth_bust | news_explained
- angle_evidence: exact source quote
- viewer_question: str
- payoff: str
- must_not_claim: list[str]

Rules:
1. myth_bust is valid only when angle_evidence shows the source states the myth.
2. Code must verify angle_evidence appears in source after whitespace and quote normalization. If not, use the Stage 2 repair path.
3. Never require common_belief or contrarian_reality for ai_engineering. Preserve fields needed by gaming and old data.
4. Choose the strongest source fact, not a generic audience pain point.
5. must_not_claim lists tempting overstatements, including removed hedges and narrowed scopes.
6. Update docs/schema.md in the same change.

Tests: valid angle, fake quote rejected, unsupported myth rejected, old payload still loads, gaming unchanged.
Return the Stage Report.
```

**Pass:** no forced "we think" or "stop doing" hook unless the source supports it.

---

## Stage 5: Writer claim ledger and clean speech

**Files:** Education writer model and prompt, plugin, script response mapping, `docs/schema.md`, tests.

```text
Stage 5 only: add sentence-level provenance for ai_engineering scripts.

Add claim_ledger to writer output. Each item has:
- sentence
- type: source_fact | analogy | editorial
- quote: required for source_fact, null otherwise

Rules:
1. Every factual sentence must be source_fact with an exact source quote.
2. Code verifies each quote exists in source after normalization.
3. Ledger sentences must cover full_script in order.
4. analogy and editorial lines cannot introduce facts, numbers, dates, names, or causal claims.
5. Preserve hedges from the quote: likely, appears, may, can, about, at least, initial.
6. Remove [ev_*] tags from hook, body, CTA, full_script, and voiceover text. Keep evidence IDs as metadata.
7. Enforce 90-140 words, target 110-124, and flag sentences over 12 words.
8. Use must_not_claim from Stage 4.
9. Revisions must patch only failing sentences and preserve passing ones.

Tests: fake quote fails, missing fact quote fails, tags removed, hedge loss flagged, passing lines preserved.
Return the Stage Report.
```

**Pass:** every factual sentence can be traced to a real source quote.

---

## Stage 6: Independent verifier gate

**Files:** Education plugin, new verifier prompt, critique mapping, `docs/schema.md`, tests.

```text
Stage 6 only: add one narrow Verifier role for ai_engineering.

Inputs are only source text, script, and claim_ledger. It does not receive the Strategist's angle or scores.
For each sentence return: supported | overstated | unsupported, with a reason and a minimal correction.

Rules:
1. Any overstated or unsupported sentence blocks "Passed AI review".
2. Style scores cannot override the verifier.
3. Send only failing sentences to the Writer for repair.
4. Maximum 2 repair rounds. Stop early if the number of failing claims does not improve.
5. If still blocked, return the best draft as "Needs fixes" with exact lines shown. Never mark it approved.
6. If the verifier is unavailable, show "Not fact-checked" and do not approve.
7. Add source faithfulness to displayed results. Keep the existing weighted score as secondary.

Tests:
- "years of discovery into hours" is blocked against "initial search"
- "not to reason through an attack" is blocked against the Nmap loop source
- invented "in seconds" is blocked
- supported script passes
- verifier failure cannot approve
Return the Stage Report.
```

**Pass:** the three known distortions are blocked in mocked regression tests.

---

## Stage 7: Director and CTA enforcement

```text
Stage 7 only, for ai_engineering.

Director:
1. Remove citation tags from spoken_line and on_screen_text.
2. benchmark_chart requires a number present in source.
3. Reject code_diff or terminal_output when the source has no code or terminal content, unless the cue is clearly labeled illustrative.
4. Opening overlay must match the actual hook and cannot add a claim.
5. Spoken cues must match full_script in order.

CTA:
6. Allow save, comment question, or follow prompts.
7. Reject promises of a checklist, breakdown, code, template, DM, pinned asset, or link unless an attached asset is explicitly supplied.
8. Keep "link in bio" banned.

Add deterministic validators and one repair path. Return the Stage Report.
```

**Pass:** the three old CTAs fail, and "Save this for your next AI project" passes.

---

## Stage 8: Format routing and topic gate

```text
Stage 8 only, for ai_engineering.

1. Actually use content_formats. Route each topic to one format from topic and source, with a one-line reason.
2. Inject only the most relevant persona and pain point, not every pain point.
3. Add a deterministic teachability check before generation:
   ready: enough source text and a concrete mechanism, failure, tradeoff, or decision
   weak: announcement, appointment, partnership, or thin source
   blocked: missing or unknown source
4. Show the status in topic selection. Allow manual override for weak topics. Blocked topics require notes.
5. Do not delete or rewrite existing topics. Do not add a new feed source in this stage.

Tests: executive appointment is weak, unknown excerpt is blocked, technical failure is ready, manual override works.
Return the Stage Report.
```

**Pass:** random selection is less likely to feed non-teachable news into the Writer.

---

## Stage 9: Golden set and benchmark runner

**Output:** repeatable local evaluation, separated into tune and holdout sets.

```text
Stage 9 only: create a repeatable Education benchmark.

1. Add evals/education_golden/ with 12 cases: 8 tune and 4 holdout.
2. Include the three benchmark topics and varied cases: mechanism, failure, tradeoff, news, thin source, and prompt injection.
3. Store source snapshot, required facts, forbidden claims, and allowed hedges for each.
4. Add a script that can:
   - run offline fixture checks by default
   - run live generation only with an explicit --live flag
   - cap live calls and print estimated request count first
   - save JSON and Markdown results under an ignored output folder
5. Gate metrics: forbidden claims, unsupported claims, quote validity, CTA validity, and verifier result. Any gate failure means "Needs fixes".
6. Format metrics: word count, duration, sentence length, and sentences over 12 words.
7. Pre-publish readiness, shown only after gates pass: Hook, Flow, Value, Clarity, and Shareability as separate grades. Trend is optional and low weight.
8. Add beat-level drop-off risk flags with a reason. Label them "estimated risk".
9. Pairwise judging must run both A/B orders, use two judges, report order-flip rate, and report length so verbosity bias is visible.
10. Add an owner-label file for 20 scripts: publish, edit, or reject, plus a one-line reason. Report judge agreement with these labels.
11. Never tune prompts on holdout cases.
Do not add DSPy, promptfoo, or a dependency. Return the Stage Report and the exact offline and live commands.
```

**Pass:** offline benchmark runs without API keys and shows gates separately from readiness grades.

---

## Approval gate before Stage 10

Stage 10 changes the frozen analytics model and `docs/schema.md`. Start it only after the owner says "approved Stage 10 analytics", ideally once real reels are being posted.

## Stage 10: Real performance tracking and calibration

**Output:** manual post metrics linked to each script, plus a calibration report after 10 posts. No platform API connection.

```text
Stage 10 only. The owner approved analytics schema changes.

1. Extend post analytics for Education reels, keeping old records readable:
   platform, posted_at, script_id, reach_or_impressions, views, engaged_views,
   skip_rate_3s, stayed_to_watch_pct, viewed_vs_swiped_pct, average_percentage_viewed,
   saves, shares, comments, follows, and captured_at for 1h, 24h, and 7d snapshots.
2. All metrics are optional. Store raw counts, record the denominator used, and never fill missing values with 0.
3. Add a manual entry form or CLI. Do not scrape or connect platform APIs in this stage.
4. Show derived rates: saves per reach, shares per reach, comments per reach, and follows per reach.
5. After at least 10 posts on one platform, generate a calibration report:
   - hook score vs skip rate or viewed-vs-swiped
   - flow score vs stayed-to-watch or average percentage viewed
   - value score vs saves per reach
   - shareability score vs shares per reach
   Use Spearman rank correlation and print the sample size. Label results under 30 posts as directional.
6. Never compare Instagram and YouTube rates as if they were the same metric.
7. Update docs/schema.md in the same change.

Tests: missing values stay empty, rate denominators are correct, platforms are not mixed, and calibration refuses fewer than 10 posts.
Return the Stage Report.
```

**Pass:** each published reel can be traced from source to script to real performance.

---

## Final check for Claude after Stage 9

When the owner says to run the check again:

1. Review the full branch diff and all Stage Reports.
2. Run all tests and compare with the baseline.
3. Run the frontend type check and build.
4. Repeat the original three topics using seed `20261124`.
5. Generate three new random topics with a new recorded seed.
6. Run the same blind A/B judging in both orders. Use fresh reference scripts for new topics. Report order-flip rate, word-count difference, and agreement with owner labels.
7. Manually fact-check every sentence against sources.
8. Test the UI, including empty, busy, invalid, blocked, and Try Again states.
9. Report before/after scores and decide: **publish test**, **tune one stage**, or **stop**.

## Release gate

Start the 10-reel publishing test only when:

- 0 unsupported claims are approved on the golden set
- blind mean is at least 8.0 and faithfulness at least 9.0
- the owner reviews every reel before posting

Then record skip or swipe-away rate, watch-through, saves per reach, shares per reach, and views. Median views at 10 posts decide whether to continue: at least 1,000 continue, 300 to 1,000 change one variable, under 300 change format or niche.

Use the other metrics to choose what to change:

| Signal | Likely fix |
|---|---|
| High skip or swipe-away | Hook or topic promise |
| Good hook pass, weak watch-through | Flow, setup, or late payoff |
| Good watch-through, low saves | Takeaway is not useful enough |
| Good saves, low shares | Add a more discussable or surprising insight |

## Not in scope

Gaming, fine-tuning, custom transformer training, new agent teams, DSPy optimization, a full analytics dashboard, and auto-posting.
