# CCA Education Script Benchmark

Date: 2026-11-24
Scope: AI and Tech Education only. Gaming was not changed or tested.
Commit tested: `198bbc7`. No application code was changed during this review.

## Verdict

**CCA has a strong skeleton but is not yet trustworthy enough to publish without a human fact-check.**

- Three randomly selected topics produced **0 of 3 publish-ready scripts**, because each one distorted or invented something.
- CCA approved all three with a mean self-score of **8.19/10**. Independent blind judges scored the same scripts **6.89/10**.
- A source-only reference script won **12 of 12** blind judgments, with a mean of **8.62/10**.
- The largest gap was source faithfulness: **6.58 for CCA and 9.42 for the reference**.
- The main cause is structural. The Strategist must produce a "common belief" and "contrarian reality" for every topic, so the model invents a myth to bust when the source contains none.

The fix is not a new model or more agents. Change what the pipeline is rewarded for, then verify each claim against the source.

## How the test worked

1. Three topics were drawn with a fixed random seed from all 1,424 Education topics.
2. CCA generated each script through the real API.
3. A reference script was written using only the same source article.
4. Gemini 3.5 Flash Lite and Baidu ERNIE 5.5 Flash each judged every pair twice, with A and B swapped. That made 12 judgments.
5. Citation tags were removed before judging so they could not reveal which script came from CCA.

Weighted rubric: source faithfulness 25%, hook 20%, clarity 15%, specificity 15%, payoff 15%, curiosity 10%.

**Limits of this evidence**

- This is a small sample of three topics, so treat it as a diagnosis and not a statistical result.
- I wrote the reference scripts after reading the sources and knowing the rubric, so they represent a strong target and not a neutral baseline.
- AI judges do not measure real retention. No audience data exists yet.
- The reference scripts run 56 to 57 seconds, slightly over the 55-second target, and each has one sentence over 12 words.
- The third CCA script needed a short refine instruction because of the cache bug described below.

## Scores

| Topic | CCA self-score | CCA blind | Reference blind |
|---|---:|---:|---:|
| AI search for antimicrobial molecules | 8.03 | 6.75 | 8.69 |
| Vixen and Keyhole Panda cyber operations | 8.75 | 7.16 | 8.90 |
| Fake Russian troll error hoax | 7.80 | 6.76 | 8.29 |
| **Mean** | **8.19** | **6.89** | **8.62** |

| Dimension | CCA | Reference |
|---|---:|---:|
| Source faithfulness | 6.58 | 9.42 |
| Clarity | 7.17 | 9.00 |
| Specificity | 7.00 | 8.33 |
| Payoff | 6.42 | 8.25 |
| Curiosity | 7.08 | 8.17 |
| Hook | 7.25 | 8.08 |

Both judges independently preferred the reference: Gemini 6 of 6 and ERNIE 6 of 6.

## Side-by-side scripts

### 1. AI search for antimicrobial molecules

**CCA**

> We think building AI models means training transformers purely for text generation. Stop writing basic CRUD apps. Researchers are using Codex and deep learning to mine extinct genomes and compress years of antibiotic discovery into hours. Think of DNA as a massive text file. César de la Fuente's lab treats biology as an information system. Their deep-learning models act like high-speed pattern scanners. They scan vast genome datasets to find candidate molecules that fight drug-resistant infections. But predictions are not pills. Teams still need rigorous wet-lab validation to confirm toxicity and effectiveness. Drop a comment with PIPELINE to get the full system breakdown.

Problems:

- The opening myth and "basic CRUD apps" have nothing to do with the source.
- The source says the **initial candidate search** can go from years to hours. CCA widens that to **antibiotic discovery**.
- It misses the strongest fact in the source: no new class of antibiotics for 50 years.
- The CTA promises a breakdown that does not exist.

**Reference: "The AI Antibiotic Hunt Has One Catch"**

> No new class of antibiotics in 50 years. That is bioengineer César de la Fuente's warning. So his lab searches somewhere stranger: extinct genomes. The idea is simple. DNA and proteins work like an alphabet. Deep-learning models learn patterns in those sequences. Then they scan huge datasets for candidate molecules. That first search can shrink from years to hours. Here is what most headlines miss. A prediction is not a medicine. Every candidate must still kill the microbe in a lab. Then come toxicity tests, manufacturing, regulators, and clinical trials. Codex and ChatGPT help with the glue work, like code and data processing. So here is the AI engineering lesson. Models rank possibilities. Experiments decide the truth. What is the ground truth in your AI project? Comment it.

Known weakness: the lab searches living and extinct genomes, and this wording emphasizes extinct ones.

### 2. Vixen and Keyhole Panda

**CCA**

> Every security headline claims AI is hacking networks entirely on its own. That story is backwards. These actors used ChatGPT to debug port-scanning scripts and parse Nmap output, not to reason through an attack for them. OpenAI banned threat groups like Vixen Panda for using LLMs to speed up routine tasks. Think of a developer using Copilot to fix firewall configs. The AI acts as a productivity multiplier, not an autonomous brain. OpenAI found no evidence that these models gave actors novel capabilities they could not otherwise obtain from public resources. For system design, stop fearing rogue AI hackers and build for accelerated script-based threats. Drop a comment with THREAT to get my breakdown of the LLM ATT&CK framework.

Problems:

- **"Not to reason through an attack" conflicts with the source.** One actor researched an LLM loop that analyzed Nmap output and generated the next commands.
- "Every security headline" is an invented generalization.
- OpenAI banned **accounts associated with** the groups, not the groups themselves.
- This was CCA's highest self-score, at 8.75.

**Reference: "The Hacker Prompt That Looks Like an AI Agent"**

> Did ChatGPT give state-linked hackers a superpower? OpenAI's investigation says no. It banned accounts linked to two China-attributed groups, Keyhole Panda and Vixen Panda. Much of their usage looked painfully ordinary. Modify a port scanner. Configure a firewall. Set up Docker. But one detail should make AI engineers pay attention. One actor researched an automated penetration testing loop. The LLM reads Nmap output. It builds the next command. The result goes back into the LLM. That is the basic agent loop. Still, OpenAI found no evidence of novel capabilities. The same help was available from public resources. So the lesson is not panic. It is permissions. If your agent can run commands, limit what it can touch. Save this before you give an agent shell access.

Known weakness: "basic agent loop" and the permissions advice are editorial engineering takeaways, not source claims.

### 3. Fake Russian troll error

**CCA**

> You trust that viral ChatGPT error screenshot. It was fake. OpenAI spotted the tell in seconds: invalid JSON, wrong model name. Every week another fake model-output screenshot floods your feed, and you have no way to check it. On June 18, an account in the United States posted a manual fake claiming a Russian user ran out of GPT-4o credits. A real API call under JSON mode returns parseable syntax and your correct model id. This fake failed both because a person hand-typed it. The original tweet got 5 reposts, but commentary on it spread a thousand times more. Non-AI deception fooled people into blaming AI. The checklist is pinned. Grab the two tells that expose a fake model output there.

Problems:

- "In seconds" and "every week" are invented.
- The source says the activity **likely** originated in the US and the message **appears** manually created. CCA removes that uncertainty.
- The JSON mode explanation is not in the source.
- "The checklist is pinned" promises an asset that does not exist.
- It misses the best twist: the same X account really had posted model-generated replies.

**Reference: "The Fake ChatGPT Error That Fooled the Internet"**

> A viral post claimed to expose a Russian AI troll. The proof was a JSON error saying its GPT-4o credits had expired. It was a hoax. And the JSON helped give it away. OpenAI found two problems. The snippet was not valid JSON. It also got the model's name wrong. OpenAI says the message appears to be manually created. But here is the twist. The same X account had really posted replies generated by OpenAI's models. So the fake sat on top of something real. The original post got five reposts. Posts about it spread at least a thousand times further. Next time you see an AI screenshot, check the format, the model name, and the primary source. Save this for the next viral one.

## Root causes

| Priority | Finding | Evidence | Fix |
|---|---|---|---|
| P0 | Bad model replies are cached as successes | A reply with `pain_pc` instead of `pain_point` was cached, and Try Again failed in 0.1 seconds | Cache only after parsing and validation |
| P0 | Model output has no enforced schema | The Gemini provider sets no response schema, so one misspelled key kills a run | Use structured output and retry validation failures once |
| P0 | Empty scripts show trust signals | With 0 words, the UI shows Source Citations "Verified" | Show "Not checked" until a script exists |
| P1 | Every topic is forced into a contrarian frame | The Strategist schema requires `common_belief` and `contrarian_reality` | Pick an angle that the source supports |
| P1 | No dimension measures faithfulness | The rubric scores hook, info, value, and technical precision | Add a claim check that can block approval |
| P1 | The Strategist grades its own strategy | The same role writes the angle and audits the result | Use a separate verifier with no stake in the angle |
| P1 | Only numbers are verified | "In seconds", "likely" removal, and the Nmap distortion all passed | Verify every factual sentence against a source quote |
| P1 | CTAs promise assets that do not exist | "Full breakdown" and "checklist is pinned" | Allow only save, comment, or follow CTAs unless an asset is attached |
| P1 | Spoken lines contain citation tags | Tags appear in `full_script` and Director spoken lines | Store citations as metadata |
| P1 | Topic intake is narrow | 1,420 of 1,424 topics come from OpenAI, all as news, and 107 have no excerpt | Add source diversity and a teachability gate |
| P2 | The plugin's formats are never used | `content_formats` is validated but not sent to any prompt | Route topics to a format |
| P2 | Revisions rewrite the whole script | The Writer gets the entire draft again | Patch only failing lines |
| P2 | Director rules are not enforced | "Zero Novel Capabilities" used `benchmark_chart` with no number | Validate cue types in code |

## Role-by-role changes

### Strategist: from myth-buster to angle selector

Replace the required contrarian fields with:

```json
{
  "teachable_point": "One thing the viewer will understand",
  "angle": "mechanism | failure_case | surprising_fact | tradeoff | myth_bust | news_explained",
  "angle_evidence": "Exact source quote that justifies this angle",
  "viewer_question": "The question the hook opens",
  "payoff": "The answer delivered by the end",
  "must_not_claim": ["Tempting overstatements the source does not support"]
}
```

`myth_bust` is allowed only when the source itself states the myth. `must_not_claim` is the cheapest high-value addition, because it warns the Writer about the exact exaggeration before drafting.

### Writer: every sentence carries a receipt

Keep the spoken script clean and return a claim ledger beside it:

```json
{"sentence": "That first search can shrink from years to hours.", "type": "source_fact", "quote": "reduce the initial search for candidate molecules from years to hours"}
```

Allowed types are `source_fact`, `analogy`, and `editorial`. Code checks that each quote really exists in the source. Hedges such as "likely" and "appears" must be preserved.

### Verifier: new, narrow, and independent

Add one small role, not a new agent team. It reads only the source and the ledger and returns `supported`, `overstated`, or `unsupported` per sentence. Any overstated or unsupported claim blocks approval and sends only that sentence back for repair.

### Director

Keep the role. Remove citation tags from spoken lines, validate that `benchmark_chart` contains a source number, and require the overlay to match the actual hook.

### AI Engineering plugin

Use `content_formats` for real. Route each topic to one format, such as `production_postmortem` or `system_design`. Stop injecting every audience pain point, because that pressure produced off-topic lines like "Stop writing basic CRUD apps."

## What deep learning can teach this pipeline

These are design analogies. CCA should not train a neural network yet, because it has no labeled dataset or performance data.

| DL idea | Pipeline version | Value now |
|---|---|---|
| **Loss function** | Define what "good" means: faithfulness gate first, then clarity, hook, and payoff | Very high |
| **Train, validation, test split** | Tune prompts on some topics and judge on untouched ones | Very high |
| **Attention** | The claim ledger shows which source span supports each sentence | Very high |
| **Residual connections** | Revisions keep good lines and patch only failing ones | High |
| **Beam search** | Generate 5 short hooks, score them, and expand only the best | High |
| **Multi-head attention** | Separate checks for accuracy, clarity, and retention | Medium |
| **Early stopping** | Stop revising when the score stops improving | Medium |
| **Contrastive learning** | Show the model pairs of faithful and distorted lines | Medium |
| **Gradient descent via text** | Critique feedback improves a draft, as in TextGrad | Medium, after the verifier exists |
| **Learning to rank** | Train a small ranker from your approvals and real retention | Later, after 30 to 50 posts |
| **Fine-tuning a transformer** | Train a custom writing model | Not now |

Today's "loss" is penalty arithmetic with no learning behind it. Treat it as a score until real outcomes are connected.

## What strong public projects do

- **[Purffle Shorts](https://github.com/Chamanrajragu/purffle-shorts):** scores separate rubric dimensions and uses lower temperature for grading than writing. Worth borrowing.
- **[STORM](https://github.com/stanford-oval/storm):** asks questions from multiple perspectives before writing. Worth borrowing in a small form for research.
- **[DSPy](https://github.com/stanfordnlp/dspy) and [GEPA](https://arxiv.org/abs/2507.19457):** optimize prompts against a metric. Useful once a golden set exists.
- **[promptfoo](https://github.com/promptfoo/promptfoo):** regression tests for prompts. Good fit for the golden set.
- **[ViralForge](https://github.com/fendouai/ViralForge):** separates a reference video's structure from its content. Useful for learning formats from videos you have rights to analyze.
- **[MoneyPrinterTurbo](https://github.com/harry0703/MoneyPrinterTurbo):** strong automation, but script generation is much simpler than CCA's. Popularity here does not prove script quality.

Star counts show interest in the tools. I did not find a public repo with verified evidence of "extraordinary" scripts, so none should be copied as a quality benchmark.

Evidence on short-form hooks is mostly practitioner opinion. Learning research on [segmenting and signaling](https://link.springer.com/article/10.1007/s10758-024-09745-2) is more useful for explanations, although that study is small (N=22).

## UX rating: 4.9/10

These are reviewer ratings from testing the live pages.

| Area | Score | Finding |
|---|---:|---|
| Speed to first script | 8 | Three clicks from start to generation |
| Editing | 7 | Hook, body, CTA, undo, and reset are easy to find |
| Mobile | 5 | No horizontal overflow, but 8 of 13 buttons are under 36px tall |
| Topic selection | 4 | 1,424 mostly OpenAI news items, with no teachability signal |
| Review trust | 4 | Approved can appear beside failing feedback, and empty scripts show Verified |
| Parameter clarity | 3 | Labels describe the system, not the user's goal |
| Error recovery | 3 | Try Again can repeat a cached failure forever |

### Recommended copy

| Current | Recommended |
|---|---|
| Agency Rubric Weightage Sliders | What should this script prioritize? |
| Fluff-Zero | Keep it tight |
| Before-After | Clear takeaway |
| Technical Depth | Technical detail |
| Loss: 1.53 | Remove or hide |
| Confidence: 81% | Ready to review, Needs fixes, or Blocked |
| Approved | Passed AI review |
| Numbers Verified | Facts checked against source |
| Clip Cue Coverage | Hide on Education |
| Multimodal Director Storyboard | Shot plan |
| Deterministic zero-token validation | Instant checks |
| FORMAT: 60S SHORT VIDEO | 35-55 second video |
| Generating High-Retention Video Script... | Writing your script. This usually takes 15-90 seconds. |
| AI limit reached (shown during an outage) | AI is unavailable. You can still edit manually. |

**Better error copy:**

> **Couldn't finish this script.** The AI returned an invalid response. Your topic is saved. **Generate again**

**Empty state:**

> **No script yet.** Generate a draft to run the fact and pacing checks.

**Blocked state:**

> **1 claim needs fixing.** "Compress years of discovery into hours" goes beyond the source, which only covers the initial search. **Fix this line**

## Recommended plan

CEO decision: fix trust, publish a small test, and let real numbers decide what to build next.

| Bet | Work | Success measure |
|---|---|---|
| **1. Reliability** | Validate before caching, structured output, one repair retry, honest empty states | Malformed replies recover, and Try Again calls the model |
| **2. Truthful scripts** | Angle selector, claim ledger, verifier, CTA rule, clean spoken text | 0 unsupported claims on a 12-topic golden set, blind mean at least 8.0 |
| **3. Real signal** | Publish 10 reviewed Education reels and record views, watch %, saves | Median at least 1,000 views continues, 300-1,000 changes one variable, under 300 changes niche or format |

Assumption for the plan: 5 hours per week and a ₹0 to ₹500 cash cap. Adjust these to your real availability, and pause during exams.

**Not doing yet:** fine-tuning, a custom transformer, more agents, DSPy optimization, a full analytics dashboard, or platform auto-posting. Each one needs labeled data or a proven distribution signal first.

**Coordination note:** the claim ledger and new Strategist fields change frozen contracts, so they must be approved and updated together with `docs/schema.md`.
