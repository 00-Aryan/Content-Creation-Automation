/**
 * Client library for Content Creation Automation FastAPI service.
 */

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL || "http://localhost:8000";

export interface TopicItem {
  id: string;
  title: string;
  source: string;
  url?: string | null;
  category: string;
  excerpt?: string | null;
  priority_score?: number | null;
  status: string;
  teachability?: "ready" | "weak" | "blocked" | null;
  teachability_reason?: string | null;
}

export interface ManualTopicRequest {
  title: string;
  raw_text: string;
  category?: string;
  url?: string;
}

export interface EvidenceSourceItem {
  evidence_id: string;
  title?: string | null;
  url?: string | null;
  angle_tag: string;
  snippet: string;
}

export interface QualityGateSummary {
  passed: boolean;
  cliche_warnings: string[];
  invalid_citations: string[];
  duration_seconds: number;
  word_count: number;
  pacing_status: string;
  has_forbidden_cta: boolean;
  failure_reasons: string[];
}

export interface EvaluationWeights {
  hook_tension: number;
  info_density: number;
  value_delta: number;
  technical_precision: number;
}

export type GamingSubmode = "patch_notes" | "meta_shift" | "clutch_breakdown";
export type RankTier = "casual" | "ranked_climber" | "competitive_esports";
export type PacingCue =
  | "hard_cut"
  | "zoom_punch"
  | "slow_mo_0.5x"
  | "freeze_frame"
  | "killfeed_pop"
  | "b_roll_diagram"
  | "normal";

export interface GamingInputs {
  game_title: string;
  submode: GamingSubmode;
  patch_version?: string | null;
  source_material: string;
  clip_source_timestamp?: string | null;
  target_rank_tier?: RankTier;
  hot_take_angle?: string | null;
}

export interface SectionRevision {
  section: "hook" | "setup" | "core_insight" | "proof" | "cta";
  issue: string;
  concrete_fix: string;
}

export interface StrategistCritique {
  hook_tension_score: number;
  info_density_score: number;
  value_delta_score: number;
  technical_precision_score: number;
  applied_weights?: EvaluationWeights;
  approval_threshold: number;
  weighted_score: number;
  approved: boolean;
  sentiment_summary?: string;
  failing_sections?: SectionRevision[];
  revision_instructions?: string;
  penalty_total?: number;
  penalty_breakdown?: Record<string, number>;
  effective_score?: number;
  total_loss?: number;
  publish_confidence?: number;
  numeric_delta_verified?: boolean;
  unverified_numbers?: string[];
  clip_cue_coverage?: number;
}

export interface DirectorVisualCue {
  beat_index: number;
  start_second: number;
  end_second: number;
  spoken_line: string;
  visual_type:
    | "diagram"
    | "code_diff"
    | "terminal_output"
    | "architecture_flow"
    | "benchmark_chart"
    | "text_overlay"
    | "talking_head_callout";
  visual_description: string;
  on_screen_text?: string;
  pacing_cue?: PacingCue;
  source_clip_ref?: string | null;
}

export interface DirectorStoryboard {
  opening_visual_hook: string;
  cues: DirectorVisualCue[];
  total_duration_seconds: number;
}

export interface StageTelemetryItem {
  role: string;
  model: string;
  provider: string;
  prompt_tokens: number;
  completion_tokens: number;
  total_tokens: number;
  tokens_estimated: boolean;
  duration_seconds: number;
  retries: number;
  cached: boolean;
}

export interface RunTelemetrySummary {
  total_prompt_tokens: number;
  total_completion_tokens: number;
  total_tokens: number;
  topic_token_budget: number;
  est_cost_usd: number;
  cost_known?: boolean;
  total_duration_seconds: number;
  tokens_estimated: boolean;
  stages: StageTelemetryItem[];
  tools_used: string[];
}

export interface ScriptGenerateResponse {
  topic_id: string;
  hook: string;
  script_text: string;
  cta: string;
  estimated_duration_sec: number;
  opening_visual_hook: string;
  scenes_count: number;
  word_count: number;
  elapsed_seconds: number;
  evidence_sources?: EvidenceSourceItem[];
  quality_gate?: QualityGateSummary | null;
  used_fallback?: boolean;
  fallback_reason?: string | null;
  plugin_id?: string | null;
  research_status?: string;
  critique?: StrategistCritique | null;
  revision_count?: number;
  storyboard?: DirectorStoryboard | null;
  publish_confidence?: number | null;
  total_loss?: number | null;
  effective_score?: number | null;
  penalty_breakdown?: Record<string, number> | null;
  telemetry?: RunTelemetrySummary | null;
}

export interface ScriptEvaluateRequest {
  topic_id?: string;
  script_text?: string;
  source_text?: string;
  cta_text?: string;
  claims?: string[];
  use_llm?: boolean;
}

export interface ScriptEvaluateResponse {
  word_count: number;
  estimated_speaking_seconds: number;
  opening_sentence_length_words: number;
  average_sentence_length_words: number;
  has_forbidden_carousel_cta: boolean;
  forbidden_cta_matches: string[];
  overlap_score: number;
  claims_supported_ratio: number;
  groundedness_passed: boolean;
  latency_ms: number;
  llm_faithfulness_score?: number | null;
  llm_faithfulness_rationale?: string | null;
  has_banned_cliches?: boolean;
  banned_cliches_found?: string[];
  has_invalid_citations?: boolean;
  invalid_evidence_citations?: string[];
  valid_evidence_citations?: string[];
  passed_deterministic_gate?: boolean;
  deterministic_gate_failures?: string[];
  evidence_sources?: EvidenceSourceItem[];
  quality_gate?: QualityGateSummary | null;
}

export interface WorkflowRunResponse {
  topic_id: string;
  thread_id: string;
  interrupted: boolean;
  current_stage: string;
  pending_interrupt?: Record<string, unknown> | null;
  manifest_ready: boolean;
  generated_assets_count: number;
  active_formats: string[];
  elapsed_seconds: number;
}

export interface WorkflowStateResponse {
  thread_id: string;
  topic_id?: string | null;
  current_stage: string;
  is_interrupted: boolean;
  pending_interrupt?: Record<string, unknown> | null;
  manifest_ready: boolean;
  review_verdict?: string | null;
  revision_count: number;
  active_formats: string[];
  generated_asset_types: string[];
}

export interface WorkflowResumeResponse {
  topic_id: string;
  thread_id: string;
  interrupted: boolean;
  current_stage: string;
  pending_interrupt?: Record<string, unknown> | null;
  manifest_ready: boolean;
  review_history_count: number;
  elapsed_seconds: number;
}

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

async function request<T>(
  path: string,
  options: RequestInit = {}
): Promise<T> {
  const url = `${API_BASE_URL}${path}`;
  const headers = {
    "Content-Type": "application/json",
    ...(options.headers || {}),
  };

  try {
    const res = await fetch(url, { ...options, headers });
    if (!res.ok) {
      let errorMsg = `HTTP ${res.status} ${res.statusText}`;
      try {
        const data = await res.json();
        if (data && data.detail) {
          errorMsg = typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail);
        }
      } catch {
        // use default errorMsg
      }
      throw new ApiError(errorMsg, res.status);
    }
    return (await res.json()) as T;
  } catch (err: unknown) {
    if (err instanceof ApiError) {
      throw err;
    }
    const msg = err instanceof Error ? err.message : String(err);
    const isNetworkError =
      !msg || /failed to fetch|load failed|networkerror|network request failed/i.test(msg);
    throw new ApiError(
      isNetworkError
        ? "Could not reach the backend API. If this is the first request in a while, the server may still be waking up or timed out — wait a few seconds and try again."
        : msg,
      0
    );
  }
}

/**
 * Strip raw arXiv RSS boilerplate prefix ("arXiv:2612.12345v1 Announce Type: cross Abstract:") for display.
 */
export function cleanTopicExcerpt(excerpt?: string | null): string {
  if (!excerpt) return "";
  return excerpt
    .replace(/^arXiv:\S+\s*(?:Announce Type:\s*\S+\s*)?Abstract:\s*/i, "")
    .trim();
}

export interface HealthResponse {
  status: string;
  service: string;
  version: string;
  timestamp: string;
  clipper_available: boolean;
}

export async function fetchHealth(): Promise<HealthResponse> {
  return request<HealthResponse>("/health");
}

function buildTopicsQuery(
  strategy?: string,
  options?: { q?: string; limit?: number }
): string {
  const params = new URLSearchParams();
  if (strategy) params.set("strategy", strategy);
  if (options?.q && options.q.trim()) params.set("q", options.q.trim());
  if (options?.limit && options.limit > 0) params.set("limit", String(options.limit));
  const qs = params.toString();
  return qs ? `?${qs}` : "";
}

export async function getTopics(
  strategy?: string,
  options?: { q?: string; limit?: number }
): Promise<TopicItem[]> {
  return request<TopicItem[]>(`/topics${buildTopicsQuery(strategy, options)}`);
}

export async function fetchTopics(
  strategy?: string,
  options?: { q?: string; limit?: number }
): Promise<TopicItem[]> {
  return request<TopicItem[]>(`/topics/fetch${buildTopicsQuery(strategy, options)}`, {
    method: "POST",
  });
}

export async function createManualTopic(
  payload: ManualTopicRequest
): Promise<TopicItem> {
  return request<TopicItem>("/topics/manual", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function selectTopic(
  topicId: string
): Promise<{ selected_topic_id: string; status: string; max_selected: number }> {
  return request("/topics/select", {
    method: "POST",
    body: JSON.stringify({ topic_id: topicId }),
  });
}

export async function generateScript(
  topicId: string,
  options?: {
    instruction?: string;
    current_script?: string;
    current_hook?: string;
    current_cta?: string;
    current_visual_hook?: string;
    plugin_id?: string;
    weights?: EvaluationWeights;
    gaming_inputs?: GamingInputs | null;
  }
): Promise<ScriptGenerateResponse> {
  return request<ScriptGenerateResponse>("/scripts/generate", {
    method: "POST",
    body: JSON.stringify({
      topic_id: topicId,
      instruction: options?.instruction,
      current_script: options?.current_script,
      current_hook: options?.current_hook,
      current_cta: options?.current_cta,
      current_visual_hook: options?.current_visual_hook,
      plugin_id: options?.plugin_id ?? "ai_engineering",
      weights: options?.weights,
      gaming_inputs: options?.gaming_inputs,
    }),
  });
}

export async function evaluateScript(
  payload: ScriptEvaluateRequest
): Promise<ScriptEvaluateResponse> {
  return request<ScriptEvaluateResponse>("/scripts/evaluate", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function runWorkflow(
  topicId: string,
  threadId?: string,
  activeFormats: string[] = ["short_video"]
): Promise<WorkflowRunResponse> {
  return request<WorkflowRunResponse>("/workflow/run", {
    method: "POST",
    body: JSON.stringify({
      topic_id: topicId,
      thread_id: threadId,
      active_formats: activeFormats,
    }),
  });
}

export async function getWorkflowState(
  threadId: string
): Promise<WorkflowStateResponse> {
  return request<WorkflowStateResponse>(`/workflow/state/${encodeURIComponent(threadId)}`);
}

export async function resumeWorkflow(
  threadId: string,
  decision: Record<string, unknown>,
  feedback?: string,
  topicId?: string
): Promise<WorkflowResumeResponse> {
  return request<WorkflowResumeResponse>("/workflow/resume", {
    method: "POST",
    body: JSON.stringify({
      thread_id: threadId,
      topic_id: topicId,
      decision,
      feedback,
    }),
  });
}

/**
 * Executes one-click approval across Stages 3-7 LangGraph gates to produce finalized manifest.
 */
export async function finalizeScriptWorkflow(
  topicId: string,
  threadId: string
): Promise<WorkflowResumeResponse> {
  // 1. Run graph to Stage 5 gate
  await runWorkflow(topicId, threadId, ["short_video"]);
  // 2. Resume Stage 5 gate with approval (advances to Stage 7 gate)
  await resumeWorkflow(threadId, { approved: true }, undefined, topicId);
  // 3. Resume Stage 7 gate with final approval (marks manifest ready)
  return resumeWorkflow(threadId, { action: "approve" }, undefined, topicId);
}

/**
 * Downloads a generated shot sheet (.md) or EDL JSON (.json) from the backend export API.
 */
export async function exportScriptAsset(
  topicId: string,
  format: "shot_sheet_md" | "edl_json"
): Promise<void> {
  const url = `${API_BASE_URL}/scripts/${encodeURIComponent(topicId)}/export?format=${encodeURIComponent(format)}`;
  const res = await fetch(url);
  if (!res.ok) {
    let errorMsg = `HTTP ${res.status} ${res.statusText}`;
    try {
      const data = await res.json();
      if (data && data.detail) {
        errorMsg = typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail);
      }
    } catch {
      // use default errorMsg
    }
    throw new ApiError(errorMsg, res.status);
  }

  const text = await res.text();
  const mimeType =
    format === "shot_sheet_md"
      ? "text/markdown;charset=utf-8"
      : "application/json;charset=utf-8";
  const blob = new Blob([text], { type: mimeType });
  const downloadUrl = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = downloadUrl;
  link.download =
    format === "shot_sheet_md"
      ? `shot_sheet_${topicId.slice(0, 8)}.md`
      : `edl_${topicId.slice(0, 8)}.json`;
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  URL.revokeObjectURL(downloadUrl);
}

// =====================================================================
// YouTube Clipper API Contracts & Functions (Sprint 4)
// =====================================================================

export type ClipLayoutPreset =
  | "center_9_16"
  | "split_30_70_gaming"
  | "smoothed_speaker_lock";

export type FacecamCorner =
  | "top_left"
  | "top_right"
  | "bottom_left"
  | "bottom_right";

export type RagTrackLabel = "general" | "ai_tech_edu" | "gaming_esports";
export type ClipMode = "rag_hybrid" | "legacy_window";
export type ClipperReactionSummary = ReactionSummary;

export interface ClipCutRange {
  start_second: number;
  end_second: number;
  spoken_text: string;
  overlay_text?: string;
}

export interface ReactionSummary {
  rms_zscore?: number | null;
  silence_ratio?: number | null;
  scene_cuts_per_min?: number | null;
  youtube_heatmap_peak?: number | null;
  composite_energy_score?: number | null;
  rrf_score?: number | null;
}

export interface OverlayGuardrail {
  numeric_delta_verified?: boolean;
  unverified_numbers?: string[];
  passed?: boolean;
}

export interface ClipperClipItem {
  clip_id: string;
  title: string;
  publish_confidence: number;
  total_duration_seconds: number;
  layout_preset: ClipLayoutPreset;
  facecam_corner: FacecamCorner;
  hook_reason: string;
  cuts: ClipCutRange[];
  critique: StrategistCritique;
  used_fallback: boolean;
  render_status: "not_rendered" | "ready" | "failed";
  download_url?: string | null;
  reaction_summary?: ReactionSummary | null;
  overlay_guardrail?: OverlayGuardrail | null;
  video_id?: string | null;
  job_id?: string | null;
}

export interface ClipperJobCreateRequest {
  youtube_url?: string | null;
  local_video_path?: string | null;
  subtitle_path?: string | null;
  layout_preset?: ClipLayoutPreset;
  facecam_corner?: FacecamCorner;
  top_k?: number;
  weights?: EvaluationWeights | Record<string, number> | null;
  clip_mode?: "rag_hybrid" | "legacy_window";
  track?: RagTrackLabel;
  query_text?: string | null;
  background?: boolean;
}

export interface ClipperJobResponse {
  job_id: string;
  status: "pending" | "processing" | "completed" | "failed" | string;
  stage?: string;
  completed_batches?: number;
  total_batches?: number;
  error_message?: string | null;
  clip_mode?: string;
  source_title: string;
  source_duration_seconds: number;
  clips: ClipperClipItem[];
  created_at: string;
}

export interface ClipperSearchRequest {
  query_text?: string | null;
  mode?: "cross_vod_search" | "intra_vod_highlights";
  video_id?: string | null;
  track?: RagTrackLabel | null;
  min_rms_zscore?: number | null;
  max_silence_ratio?: number;
  min_duration_sec?: number;
  max_duration_sec?: number;
  required_entities?: string[];
  top_k?: number;
}

export type ClipperSearchResponse = ClipperClipItem[];

export interface ClipperRenderRequest {
  layout_preset?: ClipLayoutPreset;
  facecam_corner?: FacecamCorner;
  burn_captions?: boolean;
}

export interface ClipperRenderResponse {
  job_id: string;
  clip_id: string;
  status: string;
  layout_preset: ClipLayoutPreset;
  download_url: string;
  duration_seconds: number;
}

/**
 * Initiates a new video intake, moment scoring, and ranking job on the backend.
 */
export async function createClipperJob(
  payload: ClipperJobCreateRequest
): Promise<ClipperJobResponse> {
  const res = await fetch(`${API_BASE_URL}/clipper/jobs`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });

  if (!res.ok) {
    let errorMsg = `HTTP ${res.status} ${res.statusText}`;
    try {
      const data = await res.json();
      if (data && data.detail) {
        errorMsg = typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail);
      }
    } catch {
      // fallback
    }
    throw new ApiError(errorMsg, res.status);
  }

  return res.json();
}

/**
 * Retrieves full details and status of a clipper job.
 */
export async function getClipperJob(jobId: string): Promise<ClipperJobResponse> {
  const res = await fetch(`${API_BASE_URL}/clipper/jobs/${encodeURIComponent(jobId)}`);
  if (!res.ok) {
    let errorMsg = `HTTP ${res.status} ${res.statusText}`;
    try {
      const data = await res.json();
      if (data && data.detail) {
        errorMsg = typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail);
      }
    } catch {
      // fallback
    }
    throw new ApiError(errorMsg, res.status);
  }
  return res.json();
}

/**
 * Searches the indexed VideoRAG library across past videos or highlights.
 */
export async function searchClipperLibrary(
  payload: ClipperSearchRequest
): Promise<ClipperSearchResponse> {
  const res = await fetch(`${API_BASE_URL}/clipper/search`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });

  if (!res.ok) {
    let errorMsg = `HTTP ${res.status} ${res.statusText}`;
    try {
      const data = await res.json();
      if (data && data.detail) {
        errorMsg = typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail);
      }
    } catch {
      // fallback
    }
    throw new ApiError(errorMsg, res.status);
  }

  return res.json();
}

/**
 * Requests rendering of an EDL to 9:16 MP4 using local FFmpeg.
 */
export async function renderClipperClip(
  jobId: string,
  clipId: string,
  payload?: ClipperRenderRequest
): Promise<ClipperRenderResponse> {
  const res = await fetch(
    `${API_BASE_URL}/clipper/jobs/${encodeURIComponent(jobId)}/clips/${encodeURIComponent(clipId)}/render`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload || {}),
    }
  );

  if (!res.ok) {
    let errorMsg = `HTTP ${res.status} ${res.statusText}`;
    try {
      const data = await res.json();
      if (data && data.detail) {
        errorMsg = typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail);
      }
    } catch {
      // fallback
    }
    throw new ApiError(errorMsg, res.status);
  }

  return res.json();
}

/**
 * Constructs direct download URL for a rendered MP4 or EDL JSON definition.
 */
export function getClipperDownloadUrl(
  jobId: string,
  clipId: string,
  format: "mp4" | "edl_json"
): string {
  return `${API_BASE_URL}/clipper/jobs/${encodeURIComponent(jobId)}/clips/${encodeURIComponent(clipId)}/download?format=${encodeURIComponent(format)}`;
}

/**
 * Downloads a clip asset (MP4 binary blob or EDL JSON) with clean browser download handling.
 */
export async function downloadClipperAsset(
  jobId: string,
  clipId: string,
  format: "mp4" | "edl_json",
  filename?: string
): Promise<void> {
  const url = getClipperDownloadUrl(jobId, clipId, format);
  const res = await fetch(url);

  if (!res.ok) {
    let errorMsg = `HTTP ${res.status} ${res.statusText}`;
    try {
      const data = await res.json();
      if (data && data.detail) {
        errorMsg = typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail);
      }
    } catch {
      // fallback
    }
    throw new ApiError(errorMsg, res.status);
  }

  const blob = await res.blob();
  const downloadUrl = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = downloadUrl;
  link.download = filename || (format === "mp4" ? `${clipId}.mp4` : `${clipId}_edl.json`);
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  URL.revokeObjectURL(downloadUrl);
}
