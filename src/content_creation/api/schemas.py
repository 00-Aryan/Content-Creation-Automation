"""Pydantic request and response schemas for Content Creation Automation API."""

from typing import Any, Dict, List, Literal, Optional, Union

from pydantic import BaseModel, Field

from content_creation.contracts.agency import (
    DirectorStoryboardContract,
    EvaluationWeightsContract,
    GamingInputsContract,
    StrategistCritiqueContract,
)
from content_creation.contracts.clipper import ClipLayoutPreset, FacecamCorner
from content_creation.contracts.video_rag import RagTrackLabel


class HealthResponse(BaseModel):
    """Health check response schema."""

    status: str = Field(default="healthy", description="Service health state")
    service: str = Field(
        default="content-creation-api", description="Service identifier"
    )
    version: str = Field(default="0.1.0", description="API version")
    timestamp: str = Field(description="ISO-8601 UTC timestamp")
    clipper_available: bool = Field(
        default=True,
        description="Whether the YouTube Clipper router is mounted on this deployment",
    )


class WorkflowRunRequest(BaseModel):
    """Request payload to initiate or advance Stages 3-7 LangGraph."""

    topic_id: str = Field(description="Target topic identifier")
    thread_id: Optional[str] = Field(
        default=None, description="Optional custom LangGraph thread_id"
    )
    active_formats: Optional[List[str]] = Field(
        default=None,
        description="Active asset formats to synthesize (defaults to ['short_video'])",
    )
    checkpoint_db: Optional[str] = Field(
        default=None,
        description="Optional custom SQLite checkpoint database path",
    )


class WorkflowRunResponse(BaseModel):
    """Response payload following a Stages 3-7 LangGraph execution step."""

    topic_id: str
    thread_id: str
    interrupted: bool = Field(
        description="Whether graph execution paused at an interrupt gate"
    )
    current_stage: str = Field(description="Current stage or node identifier")
    pending_interrupt: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Payload presented at the interrupt gate (e.g. stage5_approval or stage7_review)",
    )
    manifest_ready: bool = Field(
        default=False, description="Whether all assets and manifest are finalized"
    )
    generated_assets_count: int = Field(
        default=0, description="Total synthesized asset count in state"
    )
    active_formats: List[str] = Field(
        default_factory=list, description="Active asset formats"
    )
    elapsed_seconds: float = Field(
        default=0.0, description="Execution elapsed time in seconds"
    )


class WorkflowStateResponse(BaseModel):
    """Response payload detailing the checkpointed state of a workflow thread."""

    thread_id: str
    topic_id: Optional[str] = None
    current_stage: str = Field(description="Current stage or completion status")
    is_interrupted: bool = Field(
        description="Whether the thread is currently paused at a gate"
    )
    pending_interrupt: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Active interrupt gate payload if paused",
    )
    manifest_ready: bool = Field(
        default=False, description="Whether manifest preparation is complete"
    )
    review_verdict: Optional[str] = Field(
        default=None, description="Stage 7 review verdict if reached"
    )
    revision_count: int = Field(default=0, description="Number of revisions executed")
    active_formats: List[str] = Field(default_factory=list)
    generated_asset_types: List[str] = Field(default_factory=list)


class WorkflowResumeRequest(BaseModel):
    """Request payload to resume an interrupted LangGraph execution gate."""

    topic_id: Optional[str] = Field(
        default=None, description="Topic ID (or resolved from thread_id)"
    )
    thread_id: Optional[str] = Field(default=None, description="LangGraph thread_id")
    decision: Dict[str, Any] = Field(
        default_factory=lambda: {"action": "approve"},
        description="Resume payload (e.g. {'approved': True} for stage5 or {'action': 'approve'} for stage7)",
    )
    feedback: Optional[str] = Field(
        default=None, description="Optional revision feedback or instructions"
    )
    active_formats: Optional[List[str]] = Field(
        default=None, description="Optional updated active formats"
    )
    checkpoint_db: Optional[str] = Field(
        default=None, description="Optional custom checkpoint DB path"
    )


class WorkflowResumeResponse(BaseModel):
    """Response payload after resuming an interrupted LangGraph gate."""

    topic_id: str
    thread_id: str
    interrupted: bool
    current_stage: str
    pending_interrupt: Optional[Dict[str, Any]] = None
    manifest_ready: bool = False
    review_history_count: int = 0
    elapsed_seconds: float = 0.0


class EvidenceSourceItem(BaseModel):
    """Compact verified evidence source item attached from research/query expansion."""

    evidence_id: str = Field(description="Unique evidence identifier, e.g. ev_arxiv_1")
    title: Optional[str] = Field(
        default=None, description="Source paper or article title"
    )
    url: Optional[str] = Field(default=None, description="Source URL or canonical link")
    angle_tag: str = Field(
        default="primary_source", description="Research angle or focus"
    )
    snippet: str = Field(description="Key verified excerpt or metric")


class QualityGateSummary(BaseModel):
    """Clean plain-language summary of 0-token deterministic quality and safety checks."""

    passed: bool = Field(description="Whether script passed all deterministic checks")
    cliche_warnings: List[str] = Field(
        default_factory=list, description="Banned AI clichés detected"
    )
    invalid_citations: List[str] = Field(
        default_factory=list, description="Citations not found in evidence bundle"
    )
    duration_seconds: float = Field(description="Estimated spoken duration in seconds")
    word_count: int = Field(description="Spoken word count")
    pacing_status: str = Field(
        default="Good", description="Pacing status (e.g. Good, Too Fast, Too Slow)"
    )
    has_forbidden_cta: bool = Field(
        default=False, description="Whether carousel/swipe CTA was detected"
    )
    failure_reasons: List[str] = Field(
        default_factory=list, description="Human-readable check failures if any"
    )


class ScriptGenerateRequest(BaseModel):
    """Request payload to execute video-script creative chain or refine existing draft."""

    topic_id: str = Field(
        description="Target topic identifier to transform into video script"
    )
    instruction: Optional[str] = Field(
        default=None,
        description="Optional AI refinement prompt, e.g. 'Make the hook punchier'",
    )
    current_script: Optional[str] = Field(
        default=None, description="Current script text to refine"
    )
    current_hook: Optional[str] = Field(
        default=None, description="Current hook sentence to refine"
    )
    current_cta: Optional[str] = Field(
        default=None, description="Current CTA to refine"
    )
    current_visual_hook: Optional[str] = Field(
        default=None, description="Current visual hook to refine"
    )
    plugin_id: Optional[str] = Field(
        default="ai_engineering",
        description="Optional domain plugin profile identifier",
    )
    weights: Optional[Union[EvaluationWeightsContract, Dict[str, float]]] = Field(
        default=None,
        description="Optional dynamic evaluation weights slider overrides",
    )
    gaming_inputs: Optional[GamingInputsContract] = Field(
        default=None,
        description="Optional domain inputs for gaming_esports synthesis",
    )


class ScriptGenerateResponse(BaseModel):
    """Response payload containing generated video script artifacts."""

    topic_id: str
    hook: str = Field(description="Spoken hook sentence")
    script_text: str = Field(description="Complete spoken video script")
    cta: str = Field(description="Video-native Call to Action (no carousel copy)")
    estimated_duration_sec: int = Field(
        description="Estimated spoken duration in seconds"
    )
    opening_visual_hook: str = Field(
        description="Short 3-5 word opening visual text cue"
    )
    scenes_count: int = Field(description="Number of director storyboard scenes")
    word_count: int = Field(description="Spoken body word count")
    elapsed_seconds: float = 0.0
    evidence_sources: List[EvidenceSourceItem] = Field(
        default_factory=list,
        description="Attached evidence items from research",
    )
    quality_gate: Optional[QualityGateSummary] = Field(
        default=None,
        description="Deterministic quality gate summary",
    )
    used_fallback: bool = Field(
        default=False,
        description="Whether fallback was used instead of live LLM",
    )
    fallback_reason: Optional[str] = Field(
        default=None,
        description="Non-leaking reason for fallback if used",
    )
    plugin_id: Optional[str] = Field(
        default=None,
        description="Domain plugin identifier used",
    )
    research_status: str = Field(
        default="offline_skipped",
        description="Evidence research attachment state: 'attached' or 'offline_skipped'",
    )
    critique: Optional[Union[StrategistCritiqueContract, Dict[str, Any]]] = Field(
        default=None,
        description="Quantitative Strategist critique audit and scoring payload",
    )
    revision_count: int = Field(
        default=0,
        description="Number of critique revision cycles performed",
    )
    storyboard: Optional[Union[DirectorStoryboardContract, Dict[str, Any]]] = Field(
        default=None,
        description="Multimodal Director storyboard contract containing beat-by-beat visual cues",
    )
    publish_confidence: Optional[float] = Field(
        default=None,
        description="Deterministic sigmoid publish confidence [0.0, 1.0]",
    )
    total_loss: Optional[float] = Field(
        default=None,
        description="Deterministic total loss (10.0 - effective_score)",
    )
    effective_score: Optional[float] = Field(
        default=None,
        description="Deterministic score after penalty deductions [0.0, 10.0]",
    )
    penalty_breakdown: Optional[Dict[str, float]] = Field(
        default=None,
        description="Itemized penalty deductions (cliche, pacing, ungrounded)",
    )
    telemetry: Optional["RunTelemetrySummary"] = Field(
        default=None,
        description="Per-stage token, latency, model, and tool telemetry for the run",
    )


class StageTelemetryItem(BaseModel):
    """Per-stage execution metrics for the Studio Run Inspector."""

    role: str
    model: str
    provider: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    tokens_estimated: bool = False
    duration_seconds: float = 0.0
    retries: int = 0
    cached: bool = False


class RunTelemetrySummary(BaseModel):
    """Aggregated token usage, cost, duration, and tool checks for a generation run."""

    total_prompt_tokens: int = 0
    total_completion_tokens: int = 0
    total_tokens: int = 0
    topic_token_budget: int = 25000
    est_cost_usd: float = 0.0
    cost_known: bool = True
    total_duration_seconds: float = 0.0
    tokens_estimated: bool = False
    stages: List[StageTelemetryItem] = Field(default_factory=list)
    tools_used: List[str] = Field(default_factory=list)


class ScriptEvaluateRequest(BaseModel):
    """Request payload for script quality and groundedness evaluation."""

    topic_id: Optional[str] = Field(
        default=None,
        description="Optional topic ID to automatically fetch persisted script, brief, and source context",
    )
    script_text: Optional[str] = Field(
        default=None,
        description="Optional raw or spoken script text (required if topic_id is omitted)",
    )
    source_text: Optional[str] = Field(
        default=None,
        description="Grounding context (e.g. paper abstract, notes, or brief summary)",
    )
    cta_text: Optional[str] = Field(
        default=None,
        description="Call to action text to audit for forbidden carousel copy",
    )
    claims: Optional[List[str]] = Field(
        default=None,
        description="List of factual claims to verify against source context",
    )
    use_llm: bool = Field(
        default=False,
        description="Whether to execute on-demand LLM faithfulness check in addition to deterministic rules",
    )


class ScriptEvaluateResponse(BaseModel):
    """Response payload containing deterministic and on-demand script evaluation metrics."""

    word_count: int
    estimated_speaking_seconds: float
    opening_sentence_length_words: int
    average_sentence_length_words: float
    has_forbidden_carousel_cta: bool
    forbidden_cta_matches: List[str] = Field(default_factory=list)
    overlap_score: float
    claims_supported_ratio: float
    groundedness_passed: bool
    latency_ms: float
    llm_faithfulness_score: Optional[float] = None
    llm_faithfulness_rationale: Optional[str] = None
    has_banned_cliches: bool = False
    banned_cliches_found: List[str] = Field(default_factory=list)
    has_invalid_citations: bool = False
    invalid_evidence_citations: List[str] = Field(default_factory=list)
    valid_evidence_citations: List[str] = Field(default_factory=list)
    passed_deterministic_gate: bool = True
    deterministic_gate_failures: List[str] = Field(default_factory=list)
    evidence_sources: List[EvidenceSourceItem] = Field(
        default_factory=list,
        description="Attached evidence items from research",
    )
    quality_gate: Optional[QualityGateSummary] = Field(
        default=None,
        description="Deterministic quality gate summary",
    )


class ErrorDetail(BaseModel):
    """Standardized error response body."""

    detail: str
    error_type: str


class TopicItemSchema(BaseModel):
    """Normalized topic schema for topic selection screens."""

    id: str
    title: str
    source: str = "manual"
    url: Optional[str] = None
    category: Optional[str] = None
    excerpt: Optional[str] = None
    priority_score: Optional[float] = None
    status: Optional[str] = None
    teachability: Optional[str] = Field(
        default=None, description="Education only: ready, weak, or blocked"
    )
    teachability_reason: Optional[str] = None


class ManualTopicRequest(BaseModel):
    """Request payload to manually ingest a candidate topic."""

    title: str = Field(description="Topic title")
    raw_text: str = Field(description="Raw context, paper excerpt, or technical notes")
    url: Optional[str] = Field(default=None, description="Source URL or reference link")
    category: Optional[str] = Field(
        default="concept", description="Topic category (concept, paper, release, tool)"
    )


class SelectTopicRequest(BaseModel):
    """Request payload for single-topic selection."""

    topic_id: str = Field(description="The unique ID of the single selected topic")


# =====================================================================
# Clipper API Schemas
# =====================================================================


class ClipperJobCreateRequest(BaseModel):
    """Request payload to initiate a new YouTube or local clipper intake and ranking job."""

    youtube_url: Optional[str] = Field(default=None, description="YouTube video URL")
    local_video_path: Optional[str] = Field(
        default=None, description="Path to local video file"
    )
    subtitle_path: Optional[str] = Field(
        default=None, description="Optional path to subtitle sidecar (.vtt/.json3/.srt)"
    )
    layout_preset: ClipLayoutPreset = Field(
        default="center_9_16", description="Target 9:16 layout preset"
    )
    facecam_corner: FacecamCorner = Field(
        default="top_right", description="Corner position of facecam for gaming layout"
    )
    top_k: int = Field(
        default=5, ge=1, le=20, description="Maximum number of ranked clips to generate"
    )
    weights: Optional[Union[EvaluationWeightsContract, Dict[str, float]]] = Field(
        default=None, description="Custom evaluation weights"
    )
    clip_mode: Literal["rag_hybrid", "legacy_window"] = Field(
        default="legacy_window", description="Clipping pipeline mode"
    )
    track: RagTrackLabel = Field(
        default="general", description="Content domain track label"
    )
    query_text: Optional[str] = Field(
        default=None, description="Optional query for targeted highlight search"
    )
    background: bool = Field(
        default=False,
        description="Run batch ingestion and scoring asynchronously in background",
    )


class ClipCutRangeResponse(BaseModel):
    """Cut range item in an EDL."""

    start_second: float
    end_second: float
    spoken_text: str
    overlay_text: str = ""


class ClipperClipItemResponse(BaseModel):
    """Item describing a ranked short-form candidate clip."""

    clip_id: str
    title: str
    publish_confidence: float
    total_duration_seconds: float
    layout_preset: ClipLayoutPreset
    facecam_corner: FacecamCorner
    hook_reason: str = ""
    cuts: List[ClipCutRangeResponse]
    critique: StrategistCritiqueContract
    used_fallback: bool
    render_status: str = Field(
        default="not_rendered", description="'not_rendered' | 'ready' | 'failed'"
    )
    download_url: Optional[str] = None
    reaction_summary: Optional[Dict[str, Optional[Union[float, int]]]] = None
    overlay_guardrail: Optional[Dict[str, Any]] = None
    video_id: Optional[str] = None


class ClipperJobResponse(BaseModel):
    """Full status and results of a clipper job."""

    job_id: str
    status: str = Field(
        default="completed",
        description="'pending' | 'processing' | 'completed' | 'failed'",
    )
    stage: str = Field(default="completed", description="Active pipeline stage")
    completed_batches: int = Field(default=0, ge=0)
    total_batches: int = Field(default=0, ge=0)
    error_message: Optional[str] = None
    clip_mode: str = Field(default="legacy_window")
    source_title: str
    source_duration_seconds: float
    clips: List[ClipperClipItemResponse]
    created_at: str


class ClipperSearchRequest(BaseModel):
    """Request payload for searching cross-VOD video RAG library."""

    query_text: Optional[str] = Field(
        default=None, description="Natural language semantic search query"
    )
    mode: Literal["cross_vod_search", "intra_vod_highlights"] = Field(
        default="cross_vod_search", description="Search mode"
    )
    video_id: Optional[str] = Field(
        default=None, description="Optional target video ID filter"
    )
    track: Optional[RagTrackLabel] = Field(
        default=None, description="Domain track filter"
    )
    min_rms_zscore: Optional[float] = Field(
        default=None, description="Minimum RMS energy z-score"
    )
    max_silence_ratio: float = Field(
        default=0.35, ge=0.0, le=1.0, description="Max tolerated silence"
    )
    min_duration_sec: float = Field(
        default=20.0, ge=0.0, description="Min clip duration"
    )
    max_duration_sec: float = Field(
        default=65.0, gt=0.0, description="Max clip duration"
    )
    required_entities: tuple[str, ...] = Field(
        default=(), description="Required keyword entities"
    )
    top_k: int = Field(
        default=8, ge=1, le=30, description="Maximum ranked results to return"
    )


class ClipperRenderRequest(BaseModel):
    """Request payload to render a short-form clip to MP4."""

    layout_preset: Optional[ClipLayoutPreset] = None
    facecam_corner: Optional[FacecamCorner] = None
    burn_captions: bool = True


class ClipperRenderResponse(BaseModel):
    """Response payload following a clip render."""

    job_id: str
    clip_id: str
    status: str = "rendered"
    layout_preset: ClipLayoutPreset
    download_url: str
    duration_seconds: float
