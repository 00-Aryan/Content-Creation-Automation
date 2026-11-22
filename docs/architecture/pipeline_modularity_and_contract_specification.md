# Content Creation Automation — Pipeline Modularity & Contract Architecture Specification

**Role:** Modularity & Contract Architect  
**Status:** Approved Architectural Blueprint (Pre-Implementation)  
**Target:** Clean Stage Boundaries, Swappable Components, Zero-Collision Parallel Worktrees  

---

## Executive Summary & Architectural Invariants

This specification establishes strict architectural boundaries, explicit data contracts, and zero-collision file/folder ownership across the Content Creation Automation platform.

### Core Architectural Invariants:
1. **Unidirectional Dependency Flow:** Presentation $\rightarrow$ Application Services $\rightarrow$ Domain Engines/Generators $\rightarrow$ Shared Contracts. Storage and Platform adapters remain outward-facing infrastructure implementations conforming to ports defined in the domain/application layers.
2. **Immutability of Upstream Artifacts:** No pipeline stage may mutate an upstream stage's output file or data structure in place. Every stage consumes immutable inputs and emits distinct, versioned output artifacts.
3. **Zero Cross-Stage Internal Imports:** Pipeline stages communicate strictly through Canonical Contracts (`src/content_creation/contracts/`). Stage $A$ is forbidden from importing internal private helpers, repository classes, or generator implementations from Stage $B$.
4. **Contract-First Development:** Shared schemas are frozen. Any schema or boundary signature change must be merged into `main` within `src/content_creation/contracts/` before feature branches may consume it.
5. **Human Governance Gate:** Autonomous execution terminates at draft generation. All transitions to publishable status require human operator approval through the `WorkflowActionExecutor`.

---

## 1. Stage-by-Stage Modularity Map

```mermaid
flowchart TD
    subgraph Ingestion_Lane["Lane 1: Ingestion & Normalization"]
        S1["Stage 1: Collection<br/>(RSS, arXiv, Manual, Media)"]
    end

    subgraph Scoring_Lane["Lane 2: Prioritization & Scoring"]
        S2["Stage 2: Scoring<br/>(Rubric Evaluation)"]
    end

    subgraph Synthesis_Lane["Lane 3: Synthesis & Narrative Planning"]
        S3["Stage 3: Educational Brief<br/>(Concept Grounding)"]
        S4["Stage 4: Content Intelligence<br/>(Hooks & Angles)"]
        S5["Stage 5: Storyboard Planning<br/>(Metaphors & Claim Allocations)"]
    end

    subgraph Generation_Lane["Lane 4: Multi-Format Asset Generation"]
        S6A["Stage 6A: Script Generator<br/>(Short Video)"]
        S6B["Stage 6B: Carousel Generator<br/>(Slide Deck)"]
        S6C["Stage 6C: Newsletter Generator<br/>(Editorial)"]
        S6D["Stage 6D: Thumbnail Generator<br/>(Visual Concept)"]
        S6E["Stage 6E: LinkedIn Generator<br/>(Post & Hook)"]
    end

    subgraph Governance_Lane["Lane 6: Governance & Compilation"]
        S7["Stage 7: Manifest Assembly<br/>(Graph Completeness)"]
        S8["Stage 8: Human Review Gate<br/>(ActionAvailability / ReviewTransition)"]
    end

    subgraph Publishing_Lane["Lane 8 & 9: Planning & Distribution"]
        S9["Stage 9: Editorial Planning<br/>(Weekly Calendar)"]
        S10["Stage 10: Dry-Run Validation<br/>(Pre-flight Checks)"]
        S11["Stage 11: Platform Publishing<br/>(LinkedIn, YT, Newsletters)"]
        S12["Stage 12: Analytics Feedback<br/>(Engagement & Closed-Loop)"]
    end

    S1 -->|"TopicItemContract"| S2
    S2 -->|"TopicScoreContract"| S3
    S3 -->|"BriefContract"| S4
    S3 -->|"BriefContract"| S5
    S4 -->|"ContentIntelligenceContract"| S5
    S5 -->|"StoryboardContract"| S6A
    S5 -->|"StoryboardContract"| S6B
    S5 -->|"StoryboardContract"| S6C
    S5 -->|"StoryboardContract"| S6D
    S5 -->|"StoryboardContract"| S6E
    S6A & S6B & S6C & S6D & S6E -->|"AssetArtifactContract"| S7
    S7 -->|"TopicManifestContract"| S8
    S8 -->|"Approved Manifests"| S9
    S9 -->|"WeeklyCalendarContract"| S10
    S10 -->|"Validated Calendar"| S11
    S11 -->|"PublishReceiptContract"| S12
    S12 -.->|"Score Feedback"| S2
```

---

### Detailed Stage Breakdown

#### Stage 1: Collection & Ingestion (`collect`)
- **Single Responsibility:** Fetch raw external payloads (RSS feeds, arXiv XML, web pages, manual text, YouTube/media metadata), assign a deterministic `id` (`TopicId`) based on URL SHA-256 hash, persist raw audit files to `data/raw/`, validate structural integrity, and emit an immutable normalized `TopicItemContract`.
- **Required Input Contract:** `SourceIngestionRequest` (URL, feed configuration, source category, raw text).
- **Produced Output Contract:** `TopicItemContract` (stored in `data/staged/{id}.json`).
- **Isolation & Replaceability:** Ingestion adapters implement `CollectorPort`. An RSS collector, arXiv collector, or `yt-dlp` media collector can be introduced, replaced, or mocked without downstream scorers knowing or caring.
- **Current Coupling & Anti-Patterns Flagged:**
  - `TopicItem.status` is currently mutated from `"raw"` to `"staged"` to `"scored"` (coupling lifecycle state to data identity).
  - `TopicMetadata` uses `ConfigDict(extra="allow")`, permitting uncontrolled schema drift.
  - Collectors instantiate `LocalStorage` directly, tightly coupling them to filesystem directory paths.

#### Stage 2: Prioritization & Scoring (`score`)
- **Single Responsibility:** Evaluate staged topics against educational and virality rubrics (novelty, explainability, student usefulness, hook potential, credibility) and assign composite scores, thresholds, and ranking tiers.
- **Required Input Contract:** `TopicItemContract` + `ScoringConfig` (weights and thresholds).
- **Produced Output Contract:** `TopicScoreContract` (stored in `data/scored/{id}.json`).
- **Isolation & Replaceability:** The scoring engine can be swapped from a deterministic heuristic rubric to an ML model, an embedding-based novelty ranker, or an LLM-assisted evaluator without altering ingestion or brief synthesis.
- **Current Coupling & Anti-Patterns Flagged:**
  - Scorer currently mutates `TopicItem.metadata` with score fields (`student_usefulness_score`, etc.) rather than keeping scores in a distinct, decoupled model.
  - Hardcoded filesystem path assumptions (`LocalStorage.scored_dir`).

#### Stage 3: Educational Synthesis & Brief Generation (`brief`)
- **Single Responsibility:** Synthesize technical sources into an educational core brief (3 plain-English takeaways, 1 analogy, 1 student takeaway, technical limitations, audience fit, format recommendations). Zero hallucination tolerance.
- **Required Input Contract:** `TopicItemContract` + `TopicScoreContract` + `PromptTemplate` ("summarize.md") via `InferencePort`.
- **Produced Output Contract:** `BriefContract` (stored in `data/briefs/{topic_id}.json`) with initial `review_status = ReviewStatus.DRAFT`.
- **Isolation & Replaceability:** The synthesis engine depends strictly on `InferencePort`. Switching between Gemini 2.5 Flash, Anthropic Claude, Local Ollama, or a mock requires zero changes in downstream stages.
- **Current Coupling & Anti-Patterns Flagged:**
  - Direct import and invocation of `google.generativeai` in `src/content_creation/generation/brief.py`.
  - Fallback mechanism injects dummy placeholder strings into the `Brief` model instead of raising typed domain failures or emitting explicit quality alerts.

#### Stage 4: Content Intelligence (`content_intelligence`)
- **Single Responsibility:** Extract audience-resonant psychological hooks (question, bold claim, contrast, statistic), emotional registers (awe, urgency, surprise, clarity), counter-intuitive angles, and target personas from the Brief.
- **Required Input Contract:** `BriefContract` + `EvidenceBundle` (source excerpt).
- **Produced Output Contract:** `ContentIntelligenceContract` (stored in `data/content_intelligence/{topic_id}.json`).
- **Isolation & Replaceability:** Can be completely replaced, upgraded to an agentic multi-hook generator, or substituted with a deterministic template engine.
- **Current Coupling & Anti-Patterns Flagged:**
  - Service currently queries `LocalStorage` to independently re-fetch `ScoredTopicItem`, introducing an implicit dependency on Stage 2 storage layout instead of receiving an explicit `EvidenceBundle`.
  - Stored under `domains/content_intelligence/` while primary pipeline models live under `models/`.

#### Stage 5: Storyboard Planning (`storyboard`)
- **Single Responsibility:** Formulate narrative blueprints, allocate claims to specific output formats, define visual metaphors, and assign styling rules (`clean_minimal`, `bold_typographic`, `diagram_overlay`, `metaphor_illustration`).
- **Required Input Contract:** `BriefContract` + `ContentIntelligenceContract`.
- **Produced Output Contract:** `StoryboardContract` (stored in `data/storyboards/{topic_id}.json`).
- **Isolation & Replaceability:** Storyboarding logic can be rule-based, interactive human-in-the-loop, or LLM-driven without changing format generators.
- **Current Coupling & Anti-Patterns Flagged:**
  - `Storyboard` schema contains format-specific hardcoded fields (`script_hook`, `carousel_hook`, `newsletter_hook`), preventing dynamic addition of new formats (such as LinkedIn or YouTube Shorts) without schema breaking changes.
  - Downstream `AssetGenerationService` historically fell back to consuming `Brief` directly when Storyboards were absent.

#### Stage 6: Multi-Format Asset Generation (`asset_generation`)
- **Single Responsibility:** Render format-specific publication drafts from the `StoryboardContract` specification.
  - **6A: Short Video Script (`ScriptGenerator` $\rightarrow$ `ScriptPayload`)**
  - **6B: Educational Carousel (`CarouselGenerator` $\rightarrow$ `CarouselPayload`)**
  - **6C: In-Depth Newsletter (`NewsletterGenerator` $\rightarrow$ `NewsletterPayload`)**
  - **6D: High-CTR Thumbnail Concept (`ThumbnailGenerator` $\rightarrow$ `ThumbnailPayload`)**
  - **6E: Professional LinkedIn Post (`LinkedInGenerator` $\rightarrow$ `LinkedInPayload`)**
- **Required Input Contract:** Target format slice of `StoryboardContract` + `BriefContract`.
- **Produced Output Contract:** Concrete `AssetArtifactContract` payloads, each initialized in `ReviewStatus.DRAFT` or `NEEDS_REVIEW`.
- **Isolation & Replaceability:** Each generator implements `AssetGeneratorPort[T]`. Generators run in complete isolation from one another. Refactoring `CarouselGenerator` does not risk touching or breaking `ScriptGenerator`.
- **Current Coupling & Anti-Patterns Flagged:**
  - Monolithic `AssetGenerationService` orchestrates all generators sequentially in a single synchronous loop.
  - Duplication of Gemini API client initialization and retry handling across generator modules.
  - Visual concept generation (`ThumbnailPrompt`) mixed with prompt text generation rather than being cleanly separated from future image-rendering workers.

#### Stage 7: Manifest Assembly & Verification Graph (`manifest`)
- **Single Responsibility:** Pure aggregation and completeness audit. Scans all produced assets for a `topic_id`, verifies presence against planned formats, calculates blocking reasons, and computes the `ready_for_planner` boolean gate.
- **Required Input Contract:** `TopicId` + collection of `AssetEntry` descriptors.
- **Produced Output Contract:** `TopicManifestContract` (stored in `data/manifests/{topic_id}.json`).
- **Isolation & Replaceability:** Pure functional, deterministic aggregation logic. Completely testable with in-memory fixtures.
- **Current Coupling & Anti-Patterns Flagged:**
  - Direct filesystem path traversal in `ManifestBuilder` (`data/scripts/`, `data/carousels/`, etc.) instead of querying an `AssetRepositoryPort`.

#### Stage 8: Human Review & Gatekeeping (`review`)
- **Single Responsibility:** Enforce human operator governance. Controls state transitions of all assets (`DRAFT` $\rightarrow$ `NEEDS_REVIEW` $\rightarrow$ `APPROVED` | `REJECTED`). Records append-only audit entries.
- **Required Input Contract:** `ReviewDecisionContract` (artifact ID, target status, reviewer, notes).
- **Produced Output Contract:** `ReviewHistoryEntryContract` (appended to `data/review_history/{topic_id}.json`) + updated `review_status` on asset.
- **Isolation & Replaceability:** Review operations are domain operations executed through `WorkflowActionExecutor`, decoupling UI (Streamlit), CLI, and future FastAPI endpoints.
- **Current Coupling & Anti-Patterns Flagged:**
  - In-place mutation of asset JSON files on disk when changing `review_status`, violating pure immutability principles.

#### Stage 9: Editorial Planning & Scheduling (`planning`)
- **Single Responsibility:** Schedule approved topic manifests into a weekly publication calendar (`WeeklyCalendarContract`) based on cadence quotas and format diversity constraints.
- **Required Input Contract:** List of approved `TopicManifestContract` (`ready_for_planner == True`) + `PublishingConfig`.
- **Produced Output Contract:** `WeeklyCalendarContract` (stored in `data/calendars/week_{iso_year}_{iso_week}.json`).
- **Isolation & Replaceability:** Scheduling algorithms (greedy, constraint-satisfaction, or manual UI planner) can be swapped independently.
- **Current Coupling & Anti-Patterns Flagged:**
  - Direct filesystem dependency on `LocalStorage.list_manifests()`.

#### Stage 10: Pre-Publish Validation & Dry Run (`dryrun`)
- **Single Responsibility:** Execute deterministic pre-flight compliance checks on a `WeeklyCalendarContract` (verifying asset existence, approved review status, character bounds, missing hooks/CTAs, link validity).
- **Required Input Contract:** `WeeklyCalendarContract` + resolved asset payloads.
- **Produced Output Contract:** `DryRunReportContract` (`passed: bool`, blocking issues, warnings).
- **Isolation & Replaceability:** Validation rules engine is completely swappable and extensible with platform-specific rule sets.

#### Stage 11: Multi-Platform Distribution (`publishing`)
- **Single Responsibility:** Dispatch approved, validated assets to destination platform APIs (LinkedIn, YouTube Shorts, X, Substack/Email) and capture publication receipts.
- **Required Input Contract:** Validated `ScheduledPost` + corresponding Asset Payload + Platform Credentials.
- **Produced Output Contract:** `PublishReceiptContract` (external post ID, permalink, timestamp, HTTP status).
- **Isolation & Replaceability:** Each platform adapter implements `PlatformPublisherPort`. Adding or modifying a platform is zero-touch to all other platforms.

#### Stage 12: Analytics & Closed-Loop Performance (`analytics`)
- **Single Responsibility:** Ingest post engagement metrics (impressions, CTR, retention, reactions) and compute performance snapshots to inform topic scoring and prompt tuning.
- **Required Input Contract:** `PlatformAnalyticsBatch` (post ID, platform, metrics dictionary).
- **Produced Output Contract:** `PostAnalyticsContract` + `PerformanceSnapshotContract`.
- **Isolation & Replaceability:** Analytics ingestion (manual CSV upload vs automated API sync) is isolated from publishing and generation.

---

## 2. Hard File & Folder Ownership Matrix

To enable multiple developers and autonomous AI worktrees to execute in parallel without merge conflicts or architectural drift, the codebase is partitioned into distinct, strictly governed lanes.

```
src/content_creation/
├── contracts/          [LANE 0: CANONICAL CONTRACTS - MAIN ONLY]
│   ├── topic.py
│   ├── brief.py
│   ├── content_intelligence.py
│   ├── storyboard.py
│   ├── assets.py
│   ├── manifest.py
│   ├── review.py
│   ├── planning.py
│   └── publishing.py
├── collectors/         [LANE 1: INGESTION]
├── inputs/             [LANE 1: INGESTION]
├── scoring/            [LANE 2: SCORING]
├── synthesis/          [LANE 3: SYNTHESIS (Brief, CI, Storyboard)]
├── generators/         [LANE 4: ASSET GENERATORS (Script, Carousel, etc.)]
├── tracks/             [LANE 5: TRACK PLUGINS (Education, Gaming, Media)]
├── workflow/           [LANE 6: GOVERNANCE & STATE ENGINES]
├── jobs/               [LANE 6: ASYNC QUEUES & DAEMONS]
├── events/             [LANE 6: EVENT BUS]
├── audit/              [LANE 6: AUDIT TRAIL]
├── storage/            [LANE 7: PERSISTENCE & REPOSITORIES]
├── planning/           [LANE 8: EDITORIAL PLANNING & DRY RUN]
├── platform/           [LANE 9: PUBLISHING ADAPTERS & ANALYTICS]
├── ui/                 [LANE 10: PRESENTATION - STREAMLIT]
└── cli/                [LANE 10: PRESENTATION - CLI]
```

### Governance Matrix

| Lane ID & Name | Owned Directories & Files | Permitted Imports | Strictly Forbidden Imports | Worktree Lane |
| :--- | :--- | :--- | :--- | :--- |
| **Lane 0: Shared Contracts** | `src/content_creation/contracts/`<br>`src/content_creation/shared/enums.py`<br>`src/content_creation/shared/types.py`<br>`docs/schema.md` | Standard Library, Pydantic, typing. | **ANY** internal module: no services, no generators, no storage, no UI, no external SDKs. | `lane/contracts`<br>*(Requires Architect Approval)* |
| **Lane 1: Ingestion** | `src/content_creation/collectors/`<br>`src/content_creation/inputs/`<br>`config/feeds.yaml` | Lane 0 (Contracts), HTTP clients (`httpx`, `feedparser`), standard library. | Scoring, Synthesis, Generators, Workflow engines, UI, Planning. | `worktree/ingestion` |
| **Lane 2: Scoring** | `src/content_creation/scoring/`<br>`config/scoring.yaml` | Lane 0 (Contracts), standard math/statistics libraries. | Collectors internals, LLM clients, Generators, Manifest, UI. | `worktree/scoring` |
| **Lane 3: Synthesis** | `src/content_creation/synthesis/`<br>`prompts/summarize.md` | Lane 0 (Contracts), Inference Port (`InferencePort`). | Format Asset Generators, UI, Collectors, direct LLM SDK imports. | `worktree/synthesis` |
| **Lane 4: Generators** | `src/content_creation/generators/`<br>`prompts/{short_video,carousel,newsletter,thumbnail,linkedin}.md` | Lane 0 (Contracts), Inference Port (`InferencePort`). | **Cross-generator imports** (e.g. `ScriptGenerator` importing `CarouselGenerator`), Collectors, UI. | `worktree/generators` |
| **Lane 5: Tracks** | `src/content_creation/tracks/` | Lane 0 (Contracts), Track Base abstractions. | Bypassing Lane 0 contracts or writing directly to core database tables. | `worktree/tracks` |
| **Lane 6: Governance** | `src/content_creation/workflow/`<br>`src/content_creation/jobs/`<br>`src/content_creation/events/`<br>`src/content_creation/audit/` | Lane 0 (Contracts), Storage Ports. | Presentation code (Streamlit/CLI), Prompt engineering, LLM API calls. | `worktree/workflow` |
| **Lane 7: Persistence** | `src/content_creation/storage/`<br>`src/content_creation/platform/storage/` | Lane 0 (Contracts), SQLite/OS filesystem. | Domain business logic, scoring algorithms, LLM prompts. | `worktree/storage` |
| **Lane 8: Planning** | `src/content_creation/planning/`<br>`config/publishing.yaml` | Lane 0 (Contracts), Manifest contracts. | Generators, Collectors, UI. Pure calendar allocation & dry-run validation. | `worktree/planning` |
| **Lane 9: Distribution** | `src/content_creation/platform/`<br>`src/content_creation/analytics/` | Lane 0 (Contracts), Platform HTTP clients. | Generator internals, editorial status mutation. | `worktree/publishing` |
| **Lane 10: Presentation** | `src/content_creation/ui/`<br>`src/content_creation/cli/` | Application Services, `WorkflowActionExecutor`, Lane 0. | **Direct repository access, raw DB connections, direct LLM generation calls.** | `worktree/ui` |

---

## 3. Shared Data Contracts Specification

All inter-stage communication occurs via Pydantic models with explicit typing, version headers, and strict field constraints.

### 3.1 Base Contract Envelope

All contracts inherit from `BaseContract`:

```python
from datetime import datetime, timezone
from pydantic import BaseModel, ConfigDict, Field

class BaseContract(BaseModel):
    """Canonical base contract for all inter-stage payloads."""
    model_config = ConfigDict(extra="forbid", frozen=True)

    contract_version: str = Field(
        default="1.0.0",
        description="Semantic version of the contract schema"
    )
    schema_id: str = Field(
        ...,
        description="Identifier of schema type, e.g. 'contract:topic_item'"
    )
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        description="UTC creation timestamp"
    )
```

---

### 3.2 Canonical Inter-Stage Schemas

#### Contract 1: `TopicItemContract` (Stage 1 $\rightarrow$ Stage 2)
```python
from typing import Optional, List
from pydantic import Field, HttpUrl
from content_creation.contracts.base import BaseContract
from content_creation.shared.enums import TopicCategory

class TopicItemContract(BaseContract):
    schema_id: str = "contract:topic_item"
    id: str = Field(..., description="Deterministic SHA-256 hash of URL")
    title: str = Field(..., min_length=3, description="Clean topic title")
    url: str = Field(..., description="Canonical source URL")
    source: str = Field(..., description="Origin source identifier (e.g. 'arxiv', 'openai_blog')")
    published_at: str = Field(..., description="ISO-8601 publication timestamp or 'unknown'")
    author: Optional[str] = Field(default=None, description="Author attribution if available")
    raw_text: str = Field(..., min_length=20, description="Full extracted text or excerpt")
    excerpt: Optional[str] = Field(default=None, description="Brief source summary teaser")
    category: TopicCategory = Field(default=TopicCategory.UNKNOWN)
    topic_tags: List[str] = Field(default_factory=list)
    source_type: str = Field(default="rss", description="Source ingestion protocol")
```

#### Contract 2: `TopicScoreContract` (Stage 2 $\rightarrow$ Stage 3)
```python
from typing import Dict, List
from pydantic import Field
from content_creation.contracts.base import BaseContract

class RubricBreakdown(BaseContract):
    schema_id: str = "contract:rubric_breakdown"
    student_usefulness: float = Field(..., ge=0.0, le=10.0)
    novelty: float = Field(..., ge=0.0, le=10.0)
    credibility: float = Field(..., ge=0.0, le=10.0)
    explainability: float = Field(..., ge=0.0, le=10.0)
    hook_potential: float = Field(..., ge=0.0, le=10.0)

class TopicScoreContract(BaseContract):
    schema_id: str = "contract:topic_score"
    topic_id: str = Field(..., description="Topic identifier matching TopicItemContract.id")
    composite_score: float = Field(..., ge=0.0, le=10.0, description="Weighted composite score")
    sub_scores: RubricBreakdown
    rationale: str = Field(..., description="Evaluation rationale explaining score assignments")
    decision: str = Field(..., description="'scored' or 'rejected'")
    scoring_version: str = Field(..., description="Hash or version of scoring.yaml used")
```

#### Contract 3: `BriefContract` (Stage 3 $\rightarrow$ Stage 4 & 5)
```python
from typing import List, Optional
from pydantic import Field, field_validator
from content_creation.contracts.base import BaseContract
from content_creation.shared.enums import ReviewStatus

class BriefContract(BaseContract):
    schema_id: str = "contract:brief"
    topic_id: str = Field(...)
    source_url: str = Field(...)
    why_it_matters: str = Field(..., min_length=20)
    plain_english_summary: List[str] = Field(..., description="Exactly 3 bullet points")
    student_takeaway: str = Field(..., min_length=15)
    analogy: str = Field(..., min_length=15)
    limitation: str = Field(..., min_length=15)
    audience_fit: str = Field(..., min_length=10)
    recommended_formats: List[str] = Field(default_factory=lambda: ["short_video", "carousel", "newsletter"])
    review_status: ReviewStatus = Field(default=ReviewStatus.DRAFT)
    review_notes: Optional[str] = None

    @field_validator("plain_english_summary")
    @classmethod
    def validate_summary_count(cls, v: List[str]) -> List[str]:
        if len(v) != 3:
            raise ValueError("plain_english_summary must contain exactly 3 items")
        return v
```

#### Contract 4: `ContentIntelligenceContract` (Stage 4 $\rightarrow$ Stage 5)
```python
from typing import List, Literal
from pydantic import Field
from content_creation.contracts.base import BaseContract

HookType = Literal["question", "bold_claim", "contrast", "statistic"]

class HookContract(BaseContract):
    schema_id: str = "contract:hook"
    hook_text: str = Field(...)
    hook_type: HookType = Field(...)
    source_field: str = Field(...)

class ContrastPairContract(BaseContract):
    schema_id: str = "contract:contrast_pair"
    before: str = Field(...)
    after: str = Field(...)

class ContentIntelligenceContract(BaseContract):
    schema_id: str = "contract:content_intelligence"
    topic_id: str = Field(...)
    hooks: List[HookContract] = Field(..., min_length=1)
    contrast_pairs: List[ContrastPairContract] = Field(default_factory=list)
    primary_emotion: str = Field(..., description="Target emotional register: awe, urgency, clarity, etc.")
    counter_intuitive_angle: str = Field(...)
    target_personas: List[str] = Field(..., min_length=1)
```

#### Contract 5: `StoryboardContract` (Stage 5 $\rightarrow$ Stage 6 Generators)
```python
from typing import Dict, List, Literal
from pydantic import Field
from content_creation.contracts.base import BaseContract

VisualStyle = Literal["clean_minimal", "bold_typographic", "diagram_overlay", "metaphor_illustration"]

class FormatPlan(BaseContract):
    schema_id: str = "contract:format_plan"
    format_type: str = Field(..., description="e.g. 'short_video', 'carousel', 'newsletter', 'linkedin'")
    hook: str = Field(...)
    cta: str = Field(...)
    allocated_claims: List[str] = Field(..., min_length=1)

class StoryboardContract(BaseContract):
    schema_id: str = "contract:storyboard"
    topic_id: str = Field(...)
    formats: Dict[str, FormatPlan] = Field(..., description="Format-keyed execution blueprints")
    visual_style: VisualStyle = Field(...)
    visual_metaphor: str = Field(..., min_length=10)
```

#### Contract 6: `AssetArtifactContract` Hierarchy (Stage 6 $\rightarrow$ Stage 7 Manifest)
```python
from typing import List, Optional, Literal
from pydantic import Field
from content_creation.contracts.base import BaseContract
from content_creation.shared.enums import ReviewStatus

class BaseAssetPayload(BaseContract):
    """Polymorphic base for all rendered content drafts."""
    schema_id: str = "contract:asset_payload"
    topic_id: str = Field(...)
    format_type: str = Field(...)
    review_status: ReviewStatus = Field(default=ReviewStatus.DRAFT)
    review_notes: Optional[str] = None
    character_count: int = Field(..., ge=0)

class ShortVideoScriptPayload(BaseAssetPayload):
    format_type: Literal["short_video"] = "short_video"
    hook_segment: str = Field(...)
    body_segment: str = Field(...)
    cta_segment: str = Field(...)
    estimated_duration_seconds: int = Field(..., ge=15, le=90)
    audio_cues: List[str] = Field(default_factory=list)

class CarouselSlide(BaseContract):
    schema_id: str = "contract:carousel_slide"
    slide_number: int = Field(..., ge=1)
    slide_title: str = Field(...)
    slide_text: str = Field(...)
    visual_prompt: str = Field(...)

class CarouselPayload(BaseAssetPayload):
    format_type: Literal["carousel"] = "carousel"
    slides: List[CarouselSlide] = Field(..., min_length=3, max_length=10)
    cover_hook: str = Field(...)
    final_cta: str = Field(...)

class NewsletterSection(BaseContract):
    schema_id: str = "contract:newsletter_section"
    heading: str = Field(...)
    content: str = Field(...)

class NewsletterPayload(BaseAssetPayload):
    format_type: Literal["newsletter"] = "newsletter"
    subject_line: str = Field(...)
    preview_text: str = Field(...)
    sections: List[NewsletterSection] = Field(..., min_length=2)
    takeaway_box: str = Field(...)

class ThumbnailPayload(BaseAssetPayload):
    format_type: Literal["thumbnail"] = "thumbnail"
    visual_description: str = Field(...)
    overlay_text: str = Field(..., max_length=50)
    color_palette: List[str] = Field(..., min_length=2)
    aspect_ratio: str = Field(default="16:9")

class LinkedInPayload(BaseAssetPayload):
    format_type: Literal["linkedin"] = "linkedin"
    hook: str = Field(...)
    body: str = Field(...)
    key_takeaways: List[str] = Field(..., min_length=1)
    cta: str = Field(...)
    suggested_hashtags: List[str] = Field(default_factory=list)
```

#### Contract 7: `TopicManifestContract` (Stage 7 $\rightarrow$ Stage 8 & 9)
```python
from typing import Dict, List, Literal
from pydantic import Field
from content_creation.contracts.base import BaseContract

class ManifestAssetRef(BaseContract):
    schema_id: str = "contract:manifest_asset_ref"
    format_type: str = Field(...)
    artifact_path: str = Field(...)
    review_status: str = Field(...)
    sha256_checksum: str = Field(...)

class TopicManifestContract(BaseContract):
    schema_id: str = "contract:topic_manifest"
    topic_id: str = Field(...)
    topic_title: str = Field(...)
    source_url: str = Field(...)
    assets: Dict[str, ManifestAssetRef] = Field(...)
    overall_status: Literal["complete", "partial", "blocked"] = Field(...)
    blocking_reasons: List[str] = Field(default_factory=list)
    ready_for_planner: bool = Field(...)
```

#### Contract 8: `WeeklyCalendarContract` (Stage 9 $\rightarrow$ Stage 10 & 11)
```python
from typing import List, Literal
from pydantic import Field
from content_creation.contracts.base import BaseContract

class ScheduledPostContract(BaseContract):
    schema_id: str = "contract:scheduled_post"
    post_id: str = Field(...)
    day_of_week: int = Field(..., ge=1, le=7)
    scheduled_iso_date: str = Field(...)
    topic_id: str = Field(...)
    format_type: Literal["short_video", "carousel", "newsletter", "thumbnail", "linkedin"]
    asset_path: str = Field(...)
    platform_target: Literal["linkedin", "youtube", "twitter", "substack"]

class WeeklyCalendarContract(BaseContract):
    schema_id: str = "contract:weekly_calendar"
    calendar_id: str = Field(..., description="e.g. 'cal_2026_w24'")
    iso_year: int = Field(...)
    iso_week: int = Field(...)
    posts: List[ScheduledPostContract] = Field(...)
    diversity_score: float = Field(..., ge=0.0, le=1.0)
```

#### Contract 9: `PublishReceiptContract` (Stage 11 $\rightarrow$ Stage 12 & Audit)
```python
from typing import Dict, Optional, Literal
from pydantic import Field
from content_creation.contracts.base import BaseContract

class PublishReceiptContract(BaseContract):
    schema_id: str = "contract:publish_receipt"
    receipt_id: str = Field(...)
    post_id: str = Field(...)
    platform: Literal["linkedin", "youtube", "twitter", "substack"]
    external_post_id: str = Field(...)
    external_url: str = Field(...)
    published_at: str = Field(...)
    status: Literal["success", "failed", "pending_verification"]
    raw_response_metadata: Dict[str, str] = Field(default_factory=dict)
```

---

### 3.3 Exact Stage Boundary Function Signatures

Boundary services interact exclusively via typed signatures taking/returning contracts:

```python
from typing import Protocol, List, Optional
from content_creation.contracts.topic import TopicItemContract
from content_creation.contracts.score import TopicScoreContract
from content_creation.contracts.brief import BriefContract
from content_creation.contracts.storyboard import StoryboardContract
from content_creation.contracts.assets import BaseAssetPayload
from content_creation.contracts.manifest import TopicManifestContract
from content_creation.contracts.planning import WeeklyCalendarContract
from content_creation.contracts.publishing import PublishReceiptContract

class IngestionPort(Protocol):
    def ingest_source(self, url: str, source_category: str) -> TopicItemContract: ...

class ScoringPort(Protocol):
    def score_topic(self, topic: TopicItemContract) -> TopicScoreContract: ...

class SynthesisPort(Protocol):
    def generate_brief(self, scored_topic: TopicScoreContract, raw_topic: TopicItemContract) -> BriefContract: ...

class StoryboardPort(Protocol):
    def generate_storyboard(self, brief: BriefContract) -> StoryboardContract: ...

class AssetGeneratorPort(Protocol):
    def generate_asset(self, storyboard: StoryboardContract, brief: BriefContract) -> BaseAssetPayload: ...

class ManifestPort(Protocol):
    def compile_manifest(self, topic_id: str, assets: List[BaseAssetPayload]) -> TopicManifestContract: ...

class PlanningPort(Protocol):
    def plan_weekly_calendar(self, manifests: List[TopicManifestContract]) -> WeeklyCalendarContract: ...

class PublishingPort(Protocol):
    def publish_post(self, scheduled_post_id: str, asset: BaseAssetPayload) -> PublishReceiptContract: ...
```

---

## 4. Merge-Safe Integration Rules

To ensure that multiple parallel development worktrees merge cleanly without syntax breaks, behavioral drift, or semantic merge conflicts, the following merge-safe rules are strictly enforced.

### Rule 1: Contract-First Law
1. **Schema Freezing:** The `src/content_creation/contracts/` directory and `docs/schema.md` are frozen during feature sprints.
2. **Consensus PR Requirement:** Any addition, modification, or deprecation of a contract schema must be submitted as a standalone "Contract PR" to `main`.
3. **No Downstream Implementation Without Merged Contract:** Feature worktrees (`worktree/scoring`, `worktree/generators`) are forbidden from beginning implementation until the contract PR is merged.
4. **Additive Non-Breaking Evolution:** All updates to schemas must be non-breaking (adding optional fields with defaults). Renaming or deleting fields requires a semantic version bump (`1.0.0` $\rightarrow$ `2.0.0`) and dual-version deserialization support.

### Rule 2: Contract Fixture Isolation (Consumer-Driven Contracts)
1. **Static Test Fixtures:** Each pipeline stage maintains a dedicated fixture directory under `tests/fixtures/contracts/<stage_name>/v1/`.
2. **Independent Stage Unit Testing:** Stages test their internal logic exclusively against these static contract JSON fixtures.
   - Stage 2 (`Scoring`) tests load `tests/fixtures/contracts/ingestion/sample_topic_item.json` and assert output matches `TopicScoreContract`.
   - Stage 6 (`Generators`) tests load `tests/fixtures/contracts/storyboard/sample_storyboard.json` and verify generated assets conform to `BaseAssetPayload`.
3. **Zero Cross-Stage Test Coupling:** A unit test for `CarouselGenerator` must **never** instantiate `BriefGenerator` or run the scoring engine. Tests must remain 100% domain-isolated.

### Rule 3: Artifact Immutability & Event Sourcing
1. **No In-Place Mutation:** No stage is permitted to open, modify, and overwrite another stage's artifact.
   - The Scoring stage does **not** modify `data/staged/{id}.json`. It writes a new artifact to `data/scored/{id}.json`.
   - The Review stage does **not** rewrite the generator's JSON artifact to toggle `review_status = approved`. It writes an append-only `ReviewHistoryEntry` to `data/review_history/{topic_id}.json` and emits a `ReviewApprovedEvent`.
2. **Read-Only Upstream Storage:** In production and tests, input directories from upstream stages are treated as strictly read-only.

### Rule 4: Worktree Lane Boundary Enforcement (CI Pre-Merge Check)
To guarantee zero git collisions, CI enforces a path-allowlist check against incoming feature branches:

```bash
# Example CI Validation Check
BRANCH_LANE=$(git branch --show-current | cut -d'/' -f1)
CHANGED_FILES=$(git diff --name-only origin/main)

# Verify changed files conform strictly to the branch's allocated lane
python -c "
import sys, re
lane = '$BRANCH_LANE'
files = '''$CHANGED_FILES'''.strip().splitlines()
allowed_lanes = {
    'worktree-ingestion': ['src/content_creation/collectors/', 'src/content_creation/inputs/', 'config/feeds.yaml', 'tests/test_collectors.py'],
    'worktree-scoring': ['src/content_creation/scoring/', 'config/scoring.yaml', 'tests/test_scoring.py'],
    'worktree-generators': ['src/content_creation/generators/', 'prompts/', 'tests/test_generators.py'],
    'worktree-ui': ['src/content_creation/ui/', 'tests/test_ui.py'],
}
if lane in allowed_lanes:
    for f in files:
        if not any(f.startswith(prefix) for prefix in allowed_lanes[lane]):
            print(f'VIOLATION: Lane {lane} is forbidden from modifying {f}')
            sys.exit(1)
print('Lane boundary check passed.')
"
```

---

## 5. Summary Architecture Transition Plan

To transition from the legacy structure to this contract-driven modular architecture without destabilizing existing functionality:

```text
Phase 1: Abstract Contracts
  └─ Extract Pydantic schemas into src/content_creation/contracts/
  └─ Freeze contracts in docs/schema.md
  └─ Generate static JSON fixtures for all 12 stages in tests/fixtures/contracts/

Phase 2: Introduce Boundary Ports
  └─ Implement IngestionPort, ScoringPort, SynthesisPort, GeneratorPort protocols
  └─ Wrap existing generation classes behind ports without altering internal logic

Phase 3: Decouple Persistence & Storage
  └─ Refactor LocalStorage from a 16-directory monolith into individual stage repositories
  └─ Enforce artifact immutability (append-only review logs, separate scored outputs)

Phase 4: Worktree Lane Isolation
  └─ Move generation formats into isolated sub-packages under src/content_creation/generators/
  └─ Enable automated CI lane-boundary verification
```

This ensures complete operational independence, swappable components, and seamless parallel branching for all future development.
