"use client";

import React, { useState, useEffect, useRef, useCallback } from "react";
import {
  Scissors,
  Film,
  Download,
  AlertCircle,
  Loader2,
  Sliders,
  ChevronDown,
  ChevronUp,
  Clock,
  Layers,
  FileJson,
  Monitor,
  Video,
  FileVideo,
  Search,
  Sparkles,
  CheckCircle2,
  AlertTriangle,
  Volume2,
  Zap,
  Copy,
  Check,
  Archive,
} from "lucide-react";
import {
  ClipCutRange,
  ClipLayoutPreset,
  ClipperClipItem,
  ClipperJobCreateRequest,
  ClipperJobResponse,
  EvaluationWeights,
  FacecamCorner,
  OverlayGuardrail,
  RagTrackLabel,
  ReactionSummary,
  createClipperJob,
  downloadClipperAsset,
  getClipperDownloadUrl,
  getClipperJob,
  renderClipperClip,
  searchClipperLibrary,
} from "../lib/api";

export function YouTubeClipperWorkspace() {
  // Top-level workspace mode: "clip" (default) or "search"
  const [workspaceMode, setWorkspaceMode] = useState<"clip" | "search">("clip");

  // Ingestion Source State (Clip mode)
  const [sourceMode, setSourceMode] = useState<"youtube" | "local">("youtube");
  const [youtubeUrl, setYoutubeUrl] = useState<string>("");
  const [localVideoPath, setLocalVideoPath] = useState<string>("");
  const [subtitlePath, setSubtitlePath] = useState<string>("");

  // Target Track & Goal / Focus Prompt (Clip mode)
  const [track, setTrack] = useState<RagTrackLabel>("general");
  const [focusPrompt, setFocusPrompt] = useState<string>("");

  // Search Past Videos State
  const [searchQuery, setSearchQuery] = useState<string>("");
  const [searchTrack, setSearchTrack] = useState<RagTrackLabel | "all">("all");
  const [searchMinRms, setSearchMinRms] = useState<number | null>(null);
  const [searchTopK, setSearchTopK] = useState<number>(5);
  const [isSearching, setIsSearching] = useState<boolean>(false);
  const [searchResults, setSearchResults] = useState<ClipperClipItem[] | null>(null);

  // Intake configuration state
  const [layoutPreset, setLayoutPreset] = useState<ClipLayoutPreset>("center_9_16");
  const [facecamCorner, setFacecamCorner] = useState<FacecamCorner>("top_right");
  const [topK, setTopK] = useState<number>(5);

  // Agency rubric weights state
  const [showWeights, setShowWeights] = useState<boolean>(false);
  const [weights, setWeights] = useState<EvaluationWeights>({
    hook_tension: 0.3,
    info_density: 0.25,
    value_delta: 0.25,
    technical_precision: 0.2,
  });

  // Job processing & error state
  const [isSubmitting, setIsSubmitting] = useState<boolean>(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [jobResponse, setJobResponse] = useState<ClipperJobResponse | null>(null);

  // Polling ref for async background batch processing
  const pollTimerRef = useRef<NodeJS.Timeout | null>(null);

  // Per-clip render state
  const [renderingClips, setRenderingClips] = useState<Record<string, boolean>>({});
  const [clipErrors, setClipErrors] = useState<Record<string, string | null>>({});
  const [expandedCuts, setExpandedCuts] = useState<Record<string, boolean>>({});
  const [clipLayoutOverrides, setClipLayoutOverrides] = useState<Record<string, ClipLayoutPreset>>({});
  const [clipFacecamOverrides, setClipFacecamOverrides] = useState<Record<string, FacecamCorner>>({});
  const [burnCaptionsOverrides, setBurnCaptionsOverrides] = useState<Record<string, boolean>>({});
  const [copiedClipId, setCopiedClipId] = useState<string | null>(null);

  // Stop background polling cleanly
  const stopPolling = useCallback(() => {
    if (pollTimerRef.current) {
      clearInterval(pollTimerRef.current);
      pollTimerRef.current = null;
    }
  }, []);

  // Ensure polling is stopped on unmount
  useEffect(() => {
    return () => {
      stopPolling();
    };
  }, [stopPolling]);

  // Mode Switch Handlers (auto-clear stale errors)
  function handleWorkspaceModeChange(mode: "clip" | "search") {
    setWorkspaceMode(mode);
    setErrorMessage(null);
    stopPolling();
  }

  function handleSourceModeChange(mode: "youtube" | "local") {
    setSourceMode(mode);
    setErrorMessage(null);
  }

  // Start polling async clipper job
  const startPolling = useCallback(
    (jobId: string) => {
      stopPolling();
      pollTimerRef.current = setInterval(async () => {
        try {
          const updated = await getClipperJob(jobId);
          setJobResponse(updated);

          if (updated.status === "completed") {
            stopPolling();
            setIsSubmitting(false);
          } else if (updated.status === "failed") {
            stopPolling();
            setIsSubmitting(false);
            setErrorMessage(
              updated.error_message || "Video processing failed. Please verify source and try again."
            );
          }
        } catch (err: any) {
          stopPolling();
          setIsSubmitting(false);
          setErrorMessage(err.message || "Failed to retrieve job status.");
        }
      }, 2000);
    },
    [stopPolling]
  );

  // Trigger intake & moment scoring
  async function handleFindClips(e: React.FormEvent) {
    e.preventDefault();
    setErrorMessage(null);
    stopPolling();

    const cleanLocalVideo = localVideoPath.trim().replace(/^["']|["']$/g, "").trim();
    const cleanSubtitle = subtitlePath.trim().replace(/^["']|["']$/g, "").trim();

    if (sourceMode === "youtube" && !youtubeUrl.trim()) {
      setErrorMessage("Please enter a valid YouTube video URL.");
      return;
    }
    if (sourceMode === "local" && !cleanLocalVideo) {
      setErrorMessage("Please provide a local video file path.");
      return;
    }

    setIsSubmitting(true);
    try {
      const payload: ClipperJobCreateRequest = {
        youtube_url: sourceMode === "youtube" ? youtubeUrl.trim() : null,
        local_video_path: sourceMode === "local" ? cleanLocalVideo : null,
        subtitle_path: sourceMode === "local" && cleanSubtitle ? cleanSubtitle : null,
        layout_preset: layoutPreset,
        facecam_corner: facecamCorner,
        top_k: topK,
        weights: showWeights ? weights : null,
        clip_mode: "rag_hybrid",
        track: track,
        query_text: focusPrompt.trim() ? focusPrompt.trim() : null,
        background: true,
      };

      const res = await createClipperJob(payload);
      setJobResponse(res);

      if (res.status === "processing" || res.status === "pending") {
        startPolling(res.job_id);
      } else {
        setIsSubmitting(false);
      }
    } catch (err: any) {
      setIsSubmitting(false);
      setErrorMessage(err.message || "Failed to create clipper job. Ensure backend is running.");
    }
  }

  // Search Past Videos Handler
  async function handleSearchPastVideos(e: React.FormEvent) {
    e.preventDefault();
    setErrorMessage(null);

    const cleanQuery = searchQuery.trim();
    if (!cleanQuery) {
      setErrorMessage("Please enter a search query (e.g. clutch play, benchmark latency).");
      return;
    }

    setIsSearching(true);
    try {
      const results = await searchClipperLibrary({
        query_text: cleanQuery,
        mode: "cross_vod_search",
        track: searchTrack === "all" ? null : searchTrack,
        min_rms_zscore: searchMinRms,
        top_k: searchTopK,
      });
      setSearchResults(results);
    } catch (err: any) {
      setErrorMessage(err.message || "Failed to search video library.");
    } finally {
      setIsSearching(false);
    }
  }

  // Trigger per-clip FFmpeg render
  async function handleRenderClip(clip: ClipperClipItem, targetJobId: string) {
    const clipId = clip.clip_id;

    setRenderingClips((prev) => ({ ...prev, [clipId]: true }));
    setClipErrors((prev) => ({ ...prev, [clipId]: null }));

    try {
      const chosenLayout = clipLayoutOverrides[clipId] || clip.layout_preset;
      const chosenCorner = clipFacecamOverrides[clipId] || clip.facecam_corner;
      const burn = burnCaptionsOverrides[clipId] !== undefined ? burnCaptionsOverrides[clipId] : true;

      const renderRes = await renderClipperClip(targetJobId, clipId, {
        layout_preset: chosenLayout,
        facecam_corner: chosenCorner,
        burn_captions: burn,
      });

      // Update clip render status in jobResponse state
      setJobResponse((prev) => {
        if (!prev) return prev;
        const updatedClips = prev.clips.map((c) =>
          c.clip_id === clipId
            ? { ...c, render_status: "ready" as const, download_url: renderRes.download_url }
            : c
        );
        return { ...prev, clips: updatedClips };
      });

      // Update in searchResults if relevant
      setSearchResults((prev) => {
        if (!prev) return prev;
        return prev.map((c) =>
          c.clip_id === clipId
            ? { ...c, render_status: "ready" as const, download_url: renderRes.download_url }
            : c
        );
      });
    } catch (err: any) {
      setClipErrors((prev) => ({
        ...prev,
        [clipId]: err.message || "Failed to render clip.",
      }));
    } finally {
      setRenderingClips((prev) => ({ ...prev, [clipId]: false }));
    }
  }

  // Asset downloads
  async function handleDownload(targetJobId: string, clipId: string, format: "mp4" | "edl_json") {
    try {
      await downloadClipperAsset(targetJobId, clipId, format);
    } catch (err: any) {
      alert(`Download failed: ${err.message || "Resource unavailable"}`);
    }
  }

  // Copy clip timestamps to clipboard
  async function handleCopyTimestamps(clip: ClipperClipItem) {
    if (!clip.cuts || clip.cuts.length === 0) return;
    const start = clip.cuts[0].start_second.toFixed(1);
    const end = clip.cuts[clip.cuts.length - 1].end_second.toFixed(1);
    const text = `Clip: ${clip.title} | ${start}s - ${end}s (Source: ${clip.video_id || "VOD"})`;
    try {
      await navigator.clipboard.writeText(text);
      setCopiedClipId(clip.clip_id);
      setTimeout(() => setCopiedClipId(null), 2000);
    } catch {
      // Fallback
    }
  }

  function formatDuration(sec: number): string {
    const m = Math.floor(sec / 60);
    const s = Math.round(sec % 60);
    if (m > 0) {
      return `${m}m ${s}s`;
    }
    return `${sec.toFixed(1)}s`;
  }

  function getConfidenceBadge(score: number) {
    const pct = Math.round(score * 100);
    if (pct >= 75) {
      return "bg-green-100 text-green-800 border-green-300";
    }
    if (pct >= 50) {
      return "bg-amber-100 text-amber-800 border-amber-300";
    }
    return "bg-rose-100 text-rose-800 border-rose-300";
  }

  // Human-friendly stage label mapping
  function getStageLabel(stage?: string, completed = 0, total = 0): string {
    if (!stage) return "Processing video...";
    const s = stage.toLowerCase();
    if (s === "downloading" || s === "ingesting") {
      return "Downloading video & captions from YouTube...";
    }
    if (s === "transcribing") {
      if (total > 0) {
        return `Batch ${Math.min(completed + 1, total)} of ${total} — Transcribing audio segments...`;
      }
      return "Transcribing audio segments...";
    }
    if (s === "batch_processing" || s.includes("batch")) {
      if (total > 0) {
        return `Batch ${Math.min(completed + 1, total)} of ${total} — Extracting audio & visual signals...`;
      }
      return "Extracting audio & visual signals...";
    }
    if (s === "chunking") {
      if (total > 0) {
        return `Batch ${Math.min(completed + 1, total)} of ${total} — Chunking narrative arcs...`;
      }
      return "Chunking narrative arcs...";
    }
    if (s === "indexing") {
      return "Indexing chunks into Video RAG store...";
    }
    if (s === "scoring" || s === "ranking") {
      return "Retrieving & ranking top moments...";
    }
    if (s === "completed") {
      return "Moments ranked & ready!";
    }
    if (s === "failed") {
      return "Processing stopped due to an error";
    }
    return stage.charAt(0).toUpperCase() + stage.slice(1);
  }

  // Render Telemetry Reaction Pills
  function renderReactionPills(reaction?: ReactionSummary | null) {
    if (!reaction) return null;
    const pills: React.ReactNode[] = [];

    // Audio Spike
    if (reaction.rms_zscore != null && reaction.rms_zscore >= 1.0) {
      pills.push(
        <span
          key="rms"
          className="inline-flex items-center space-x-1 text-[11px] font-semibold bg-rose-50 text-rose-700 border border-rose-200 px-2 py-0.5 rounded-full"
          title={`RMS Audio Energy Z-Score: +${reaction.rms_zscore.toFixed(2)}σ above background noise`}
        >
          <Volume2 className="w-3 h-3 text-rose-600" />
          <span>Audio Spike +{reaction.rms_zscore.toFixed(1)}σ</span>
        </span>
      );
    }

    // Most Replayed
    if (reaction.youtube_heatmap_peak != null) {
      const peakPct = Math.round(
        reaction.youtube_heatmap_peak <= 1.0
          ? reaction.youtube_heatmap_peak * 100
          : reaction.youtube_heatmap_peak
      );
      pills.push(
        <span
          key="heatmap"
          className="inline-flex items-center space-x-1 text-[11px] font-semibold bg-purple-50 text-purple-700 border border-purple-200 px-2 py-0.5 rounded-full"
          title="Most replayed moment based on viewer retention heatmap"
        >
          <Sparkles className="w-3 h-3 text-purple-600" />
          <span>Replay Peak {peakPct}%</span>
        </span>
      );
    }

    // Fast Cuts
    if (reaction.scene_cuts_per_min != null && reaction.scene_cuts_per_min > 0) {
      pills.push(
        <span
          key="cuts"
          className="inline-flex items-center space-x-1 text-[11px] font-semibold bg-blue-50 text-blue-700 border border-blue-200 px-2 py-0.5 rounded-full"
          title="Visual scene cut density per minute"
        >
          <Zap className="w-3 h-3 text-blue-600" />
          <span>{Math.round(reaction.scene_cuts_per_min)} cuts/min</span>
        </span>
      );
    }

    // Energy
    if (reaction.composite_energy_score != null) {
      const energyPct = Math.round(
        reaction.composite_energy_score <= 1.0
          ? reaction.composite_energy_score * 100
          : reaction.composite_energy_score
      );
      pills.push(
        <span
          key="energy"
          className="inline-flex items-center space-x-1 text-[11px] font-semibold bg-amber-50 text-amber-800 border border-amber-200 px-2 py-0.5 rounded-full"
          title="Composite audiovisual energy score"
        >
          <span>Energy {energyPct}%</span>
        </span>
      );
    }

    return pills.length > 0 ? (
      <div className="flex flex-wrap items-center gap-1.5 pt-1">{pills}</div>
    ) : null;
  }

  // Render Overlay Guardrail Badge
  function renderOverlayGuardrailBadge(guardrail?: OverlayGuardrail | null) {
    if (!guardrail) return null;

    if (guardrail.passed) {
      return (
        <span
          className="inline-flex items-center space-x-1 text-[11px] font-semibold bg-emerald-50 text-emerald-700 border border-emerald-300 px-2 py-0.5 rounded-full cursor-help shadow-2xs"
          title="All stats and numbers in captions match the spoken transcript"
        >
          <CheckCircle2 className="w-3 h-3 text-emerald-600" />
          <span>Numbers Verified</span>
        </span>
      );
    }

    const unverified = guardrail.unverified_numbers || [];
    const listStr = unverified.length > 0 ? unverified.join(", ") : "mismatch detected";
    return (
      <span
        className="inline-flex items-center space-x-1 text-[11px] font-semibold bg-amber-50 text-amber-800 border border-amber-300 px-2 py-0.5 rounded-full cursor-help shadow-2xs"
        title={`Unverified caption numbers: ${listStr}. Please check caption numbers against transcript before rendering.`}
      >
        <AlertTriangle className="w-3 h-3 text-amber-600" />
        <span>Check Caption Numbers ({listStr})</span>
      </span>
    );
  }

  // Reusable Clip Card Renderer
  function renderClipCard(clip: ClipperClipItem, index: number, activeJobId?: string | null) {
    const clipId = clip.clip_id;
    const isRendering = !!renderingClips[clipId];
    const isRendered = clip.render_status === "ready";
    const renderError = clipErrors[clipId];
    const isExpanded = !!expandedCuts[clipId];

    const currentLayout = clipLayoutOverrides[clipId] || clip.layout_preset;
    const currentCorner = clipFacecamOverrides[clipId] || clip.facecam_corner;
    const currentBurn =
      burnCaptionsOverrides[clipId] !== undefined ? burnCaptionsOverrides[clipId] : true;

    // Supported active job id for rendering/downloading
    const supportedJobId = activeJobId || clip.job_id || (jobResponse?.job_id);

    return (
      <div
        key={clipId}
        className="bg-white/95 rounded-2xl border border-neutral-300 shadow-sm overflow-hidden p-6 md:p-8"
      >
        {/* Top Clip Header */}
        <div className="flex flex-col md:flex-row md:items-start justify-between gap-4 pb-4 border-b border-neutral-200">
          <div className="space-y-1 min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <span className="bg-[#1A1A1A] text-white text-xs font-extrabold px-2.5 py-1 rounded-md">
                #{index + 1}
              </span>
              {clip.video_id && (
                <span className="bg-neutral-100 border border-neutral-300 text-xs font-mono px-2 py-0.5 rounded text-neutral-600">
                  {clip.video_id}
                </span>
              )}
              <span className="bg-neutral-100 border border-neutral-300 text-xs font-mono px-2 py-0.5 rounded text-neutral-700">
                {formatDuration(clip.total_duration_seconds)}
              </span>
              <span
                className={`text-xs font-bold px-2.5 py-0.5 rounded-full border ${getConfidenceBadge(
                  clip.publish_confidence
                )}`}
              >
                {Math.round(clip.publish_confidence * 100)}% Hook Score
              </span>
              {clip.used_fallback && (
                <span
                  className="text-[11px] font-semibold bg-neutral-100 border border-neutral-300 text-neutral-600 px-2 py-0.5 rounded-full cursor-help"
                  title="Scored locally with heuristics without cloud LLM calls"
                >
                  Fast Local Scoring
                </span>
              )}
              {renderOverlayGuardrailBadge(clip.overlay_guardrail)}
            </div>

            {/* Reaction Telemetry Pills */}
            {renderReactionPills(clip.reaction_summary)}

            <h3 className="text-xl font-bold text-neutral-900 pt-1.5 break-words">{clip.title}</h3>
            {clip.hook_reason && (
              <p className="text-xs text-neutral-600 italic">
                Hook: &ldquo;{clip.hook_reason}&rdquo;
              </p>
            )}
            {clip.publish_confidence < 0.4 && (
              <p className="text-[11px] text-neutral-500 italic">
                Calm/conversational segment &mdash; still renders cleanly if you want this clip.
              </p>
            )}
          </div>

          {/* Quick EDL Download Button (when active job supported) or Timestamp Copy Button */}
          <div className="flex items-center space-x-2 self-start flex-shrink-0">
            {supportedJobId ? (
              <button
                type="button"
                onClick={() => handleDownload(supportedJobId, clipId, "edl_json")}
                className="flex items-center space-x-1.5 px-3 py-1.5 rounded-lg border border-neutral-300 bg-white hover:bg-neutral-50 text-neutral-700 text-xs font-medium transition cursor-pointer shadow-sm"
                title="Timestamped edit decision list for external video editors"
              >
                <FileJson className="w-4 h-4 text-neutral-500" />
                <span>Download Cut List (.json)</span>
              </button>
            ) : (
              <button
                type="button"
                onClick={() => handleCopyTimestamps(clip)}
                className="flex items-center space-x-1.5 px-3 py-1.5 rounded-lg border border-neutral-300 bg-white hover:bg-neutral-50 text-neutral-700 text-xs font-medium transition cursor-pointer shadow-sm"
                title="Copy clip start and end timestamps to clipboard"
              >
                {copiedClipId === clipId ? (
                  <>
                    <Check className="w-4 h-4 text-green-600" />
                    <span className="text-green-700 font-semibold">Timestamps Copied</span>
                  </>
                ) : (
                  <>
                    <Copy className="w-4 h-4 text-neutral-500" />
                    <span>Copy Timestamps</span>
                  </>
                )}
              </button>
            )}
          </div>
        </div>

        {/* Expandable Verified Cuts Timeline */}
        <div className="py-4 border-b border-neutral-200">
          <button
            type="button"
            onClick={() =>
              setExpandedCuts((prev) => ({ ...prev, [clipId]: !prev[clipId] }))
            }
            className="flex items-center space-x-2 text-xs font-bold text-neutral-700 hover:text-neutral-900 uppercase tracking-wider cursor-pointer"
          >
            <Layers className="w-3.5 h-3.5" />
            <span>
              Verified Cuts Timeline ({clip.cuts.length} {clip.cuts.length === 1 ? "cut" : "cuts"})
            </span>
            {isExpanded ? <ChevronUp className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}
          </button>

          {isExpanded && (
            <div className="mt-3 space-y-2 bg-neutral-50 p-3.5 rounded-xl border border-neutral-200">
              {clip.cuts.map((cut: ClipCutRange, cIdx: number) => (
                <div
                  key={cIdx}
                  className="text-xs bg-white p-2.5 rounded-lg border border-neutral-200 shadow-2xs flex flex-col md:flex-row md:items-center justify-between gap-2"
                >
                  <div className="flex items-center space-x-2 min-w-0">
                    <span className="font-mono text-neutral-500 font-semibold flex-shrink-0">
                      Cut {cIdx + 1}:
                    </span>
                    <span className="font-mono bg-neutral-100 px-1.5 py-0.5 rounded text-neutral-700 font-bold flex-shrink-0">
                      {cut.start_second.toFixed(1)}s - {cut.end_second.toFixed(1)}s
                    </span>
                    <span className="text-neutral-800 line-clamp-1 italic">
                      &ldquo;{cut.spoken_text}&rdquo;
                    </span>
                  </div>
                  {cut.overlay_text && (
                    <span className="text-lime-800 font-semibold bg-lime-50 border border-lime-200 px-2 py-0.5 rounded text-[11px] whitespace-nowrap flex-shrink-0">
                      Tag: {cut.overlay_text}
                    </span>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Render Controls & Preview Section */}
        {supportedJobId ? (
          <div className="pt-4 flex flex-col lg:flex-row gap-6 items-start">
            {/* Left: Render Settings & Action */}
            <div className="w-full lg:w-1/2 space-y-4">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block text-[11px] font-bold uppercase tracking-wider text-neutral-600 mb-1">
                    Render Layout
                  </label>
                  <select
                    value={currentLayout}
                    onChange={(e) =>
                      setClipLayoutOverrides((prev) => ({
                        ...prev,
                        [clipId]: e.target.value as ClipLayoutPreset,
                      }))
                    }
                    className="w-full px-3 py-1.5 bg-neutral-50 border border-neutral-300 rounded-lg text-xs"
                  >
                    <option value="center_9_16">Center 9:16</option>
                    <option value="split_30_70_gaming">30/70 Gaming Split</option>
                    <option value="smoothed_speaker_lock">Speaker Lock (Blurred Pad)</option>
                  </select>
                </div>

                <div>
                  <label className="block text-[11px] font-bold uppercase tracking-wider text-neutral-600 mb-1">
                    Facecam Corner
                  </label>
                  <select
                    disabled={currentLayout !== "split_30_70_gaming"}
                    value={currentCorner}
                    onChange={(e) =>
                      setClipFacecamOverrides((prev) => ({
                        ...prev,
                        [clipId]: e.target.value as FacecamCorner,
                      }))
                    }
                    className="w-full px-3 py-1.5 bg-neutral-50 border border-neutral-300 rounded-lg text-xs disabled:opacity-40"
                  >
                    <option value="top_right">Top Right</option>
                    <option value="top_left">Top Left</option>
                    <option value="bottom_right">Bottom Right</option>
                    <option value="bottom_left">Bottom Left</option>
                  </select>
                </div>
              </div>

              <div className="flex items-center space-x-2">
                <input
                  type="checkbox"
                  id={`burn_${clipId}`}
                  checked={currentBurn}
                  onChange={(e) =>
                    setBurnCaptionsOverrides((prev) => ({
                      ...prev,
                      [clipId]: e.target.checked,
                    }))
                  }
                  className="accent-[#C2C944] w-4 h-4 cursor-pointer"
                />
                <label
                  htmlFor={`burn_${clipId}`}
                  className="text-xs font-semibold text-neutral-700 cursor-pointer"
                >
                  Burn Animated Captions
                </label>
              </div>

              {renderError && (
                <div className="p-3 bg-rose-50 border border-rose-200 rounded-lg text-rose-800 text-xs">
                  <p className="font-semibold">Render Warning</p>
                  <p>{renderError}</p>
                </div>
              )}

              <div className="flex flex-wrap items-center gap-3 pt-1">
                <button
                  type="button"
                  disabled={isRendering}
                  onClick={() => handleRenderClip(clip, supportedJobId)}
                  className="px-5 py-2.5 bg-[#C2C944] hover:bg-[#B5BC38] text-white rounded-xl text-xs font-bold transition flex items-center space-x-2 cursor-pointer shadow-sm disabled:opacity-50"
                >
                  {isRendering ? (
                    <>
                      <Loader2 className="w-4 h-4 animate-spin" />
                      <span>Cropping to 9:16 & burning captions (typically 5–15s)...</span>
                    </>
                  ) : (
                    <>
                      <Film className="w-4 h-4" />
                      <span>{isRendered ? "Re-Render 9:16 MP4" : "Render 9:16 MP4"}</span>
                    </>
                  )}
                </button>

                {isRendered && (
                  <button
                    type="button"
                    onClick={() => handleDownload(supportedJobId, clipId, "mp4")}
                    className="px-4 py-2.5 bg-neutral-900 hover:bg-neutral-800 text-white rounded-xl text-xs font-bold transition flex items-center space-x-1.5 cursor-pointer shadow-sm"
                  >
                    <Download className="w-4 h-4" />
                    <span>Download MP4</span>
                  </button>
                )}
              </div>
            </div>

            {/* Right: Inline Video Preview Player (when rendered) */}
            <div className="w-full lg:w-1/2 flex flex-col items-center justify-center min-h-[160px] bg-neutral-100 rounded-xl border border-neutral-200 p-4">
              {isRendered ? (
                <div className="w-full flex flex-col items-center">
                  <video
                    controls
                    playsInline
                    className="rounded-lg shadow-md max-h-[360px] w-auto border border-neutral-300"
                    src={getClipperDownloadUrl(supportedJobId, clipId, "mp4")}
                  >
                    Your browser does not support HTML5 video preview.
                  </video>
                  <span className="text-[11px] text-neutral-500 mt-2 font-mono">
                    Rendered: {currentLayout} (9:16 Vertical)
                  </span>
                </div>
              ) : (
                <div className="text-center text-neutral-400 py-6">
                  <Monitor className="w-10 h-10 mx-auto mb-2 text-neutral-300" />
                  <p className="text-xs font-semibold text-neutral-500">
                    No 9:16 MP4 Rendered Yet
                  </p>
                  <p className="text-[11px] text-neutral-400 mt-0.5">
                    Click &ldquo;Render 9:16 MP4&rdquo; above to preview video.
                  </p>
                </div>
              )}
            </div>
          </div>
        ) : (
          /* Search Result Reference Information when no active job exists */
          <div className="pt-4 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3 bg-neutral-50 p-4 rounded-xl border border-neutral-200 text-xs">
            <div className="space-y-0.5">
              <span className="font-semibold text-neutral-800 flex items-center space-x-1">
                <Archive className="w-3.5 h-3.5 text-neutral-500 mr-1" />
                Archived Library Match &bull; {clip.video_id || "VOD"}
              </span>
              <p className="text-neutral-500">
                To render this highlight to 9:16 MP4, load the source video path in &ldquo;Clip a Video&rdquo;.
              </p>
            </div>
            <button
              type="button"
              onClick={() => handleCopyTimestamps(clip)}
              className="px-3 py-1.5 rounded-lg border border-neutral-300 bg-white hover:bg-neutral-100 text-neutral-700 font-semibold transition cursor-pointer flex items-center space-x-1.5 flex-shrink-0"
            >
              {copiedClipId === clipId ? (
                <>
                  <Check className="w-3.5 h-3.5 text-green-600" />
                  <span className="text-green-700">Copied!</span>
                </>
              ) : (
                <>
                  <Copy className="w-3.5 h-3.5 text-neutral-500" />
                  <span>Copy Timestamp Range</span>
                </>
              )}
            </button>
          </div>
        )}
      </div>
    );
  }

  // Calculate Progress Percent
  const completedBatches = jobResponse?.completed_batches ?? 0;
  const totalBatches = jobResponse?.total_batches ?? 0;
  const isJobProcessing = isSubmitting || jobResponse?.status === "processing" || jobResponse?.status === "pending";
  const progressPct =
    totalBatches > 0
      ? Math.min(100, Math.round((completedBatches / totalBatches) * 100))
      : 0;

  return (
    <div className="w-full max-w-6xl mx-auto px-4 py-8 select-none">
      {/* Header Banner */}
      <div className="text-center mb-8">
        <span className="text-xs font-bold uppercase tracking-wider text-neutral-700 bg-white/80 px-3.5 py-1.5 rounded-full border border-neutral-300 shadow-sm inline-block mb-3">
          Video RAG &bull; Tier 3 / Tier 4 Pipeline
        </span>
        <h1 className="text-3xl md:text-5xl font-normal text-[#1A1A1A] tracking-tight">
          YouTube & Video Clipper
        </h1>
        <p className="text-neutral-700 text-sm md:text-base mt-2 max-w-2xl mx-auto">
          Ingest long-form YouTube videos or local recordings, detect high-energy narrative moments,
          verify overlay numbers, and render studio-grade 9:16 vertical Shorts.
        </p>

        {/* Workspace Mode Switcher (Clip a Video vs Search Past Videos) */}
        <div className="inline-flex p-1 bg-neutral-200/80 rounded-xl border border-neutral-300 shadow-inner mt-6 max-w-full">
          <button
            type="button"
            onClick={() => handleWorkspaceModeChange("clip")}
            className={`flex items-center space-x-2 py-2 px-5 rounded-lg text-xs md:text-sm font-semibold transition cursor-pointer ${
              workspaceMode === "clip"
                ? "bg-white text-neutral-900 shadow-sm"
                : "text-neutral-600 hover:text-neutral-900"
            }`}
          >
            <Scissors className="w-4 h-4 text-[#C2C944]" />
            <span>Clip a Video</span>
          </button>

          <button
            type="button"
            onClick={() => handleWorkspaceModeChange("search")}
            className={`flex items-center space-x-2 py-2 px-5 rounded-lg text-xs md:text-sm font-semibold transition cursor-pointer ${
              workspaceMode === "search"
                ? "bg-white text-neutral-900 shadow-sm"
                : "text-neutral-600 hover:text-neutral-900"
            }`}
          >
            <Search className="w-4 h-4 text-[#C2C944]" />
            <span>Search Past Videos</span>
          </button>
        </div>
      </div>

      {/* Mode 1: Clip a Video Form Card */}
      {workspaceMode === "clip" && (
        <div className="bg-white/95 rounded-2xl border border-neutral-300 shadow-sm p-6 md:p-8 mb-8">
          <form onSubmit={handleFindClips} className="space-y-6">
            {/* Source Mode Toggle */}
            <div>
              <label className="block text-xs font-bold uppercase tracking-wider text-neutral-600 mb-2">
                Video Source
              </label>
              <div className="grid grid-cols-2 gap-3 max-w-md">
                <button
                  type="button"
                  onClick={() => handleSourceModeChange("youtube")}
                  className={`flex items-center justify-center space-x-2 py-2.5 px-4 rounded-xl border text-sm font-semibold transition cursor-pointer ${
                    sourceMode === "youtube"
                      ? "bg-[#C2C944] text-white border-[#B5BC38] shadow-sm"
                      : "bg-neutral-50 text-neutral-700 border-neutral-200 hover:bg-neutral-100"
                  }`}
                >
                  <Video className="w-4 h-4 text-red-500" />
                  <span>YouTube URL</span>
                </button>

                <button
                  type="button"
                  onClick={() => handleSourceModeChange("local")}
                  className={`flex items-center justify-center space-x-2 py-2.5 px-4 rounded-xl border text-sm font-semibold transition cursor-pointer ${
                    sourceMode === "local"
                      ? "bg-[#C2C944] text-white border-[#B5BC38] shadow-sm"
                      : "bg-neutral-50 text-neutral-700 border-neutral-200 hover:bg-neutral-100"
                  }`}
                >
                  <FileVideo className="w-4 h-4 text-neutral-600" />
                  <span>Local Recording</span>
                </button>
              </div>
            </div>

            {/* YouTube Input Mode */}
            {sourceMode === "youtube" ? (
              <div>
                <label className="block text-xs font-semibold text-neutral-700 mb-1.5">
                  YouTube Video or Shorts URL
                </label>
                <input
                  type="text"
                  placeholder="https://www.youtube.com/watch?v=..."
                  value={youtubeUrl}
                  onChange={(e) => {
                    setYoutubeUrl(e.target.value);
                    setErrorMessage(null);
                  }}
                  className="w-full px-4 py-2.5 bg-neutral-50 border border-neutral-300 rounded-xl text-sm focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#C2C944]"
                />
                <p className="text-xs text-neutral-500 mt-1">
                  Pulls video & captions automatically from YouTube.
                </p>
              </div>
            ) : (
              /* Local Input Mode */
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div>
                  <label className="block text-xs font-semibold text-neutral-700 mb-1.5">
                    Local Video File Path (.mp4 / .mkv)
                  </label>
                  <input
                    type="text"
                    placeholder="C:\Recordings\OBS\2026-11-23.mp4"
                    value={localVideoPath}
                    onChange={(e) => {
                      setLocalVideoPath(e.target.value);
                      setErrorMessage(null);
                    }}
                    className="w-full px-4 py-2.5 bg-neutral-50 border border-neutral-300 rounded-xl text-sm focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#C2C944]"
                  />
                  <p className="text-xs text-neutral-500 mt-1">
                    Tip: In Windows File Explorer, hold Shift + Right-Click your video and choose &lsquo;Copy as path&rsquo; (quotes stripped automatically).
                  </p>
                </div>

                <div>
                  <label className="block text-xs font-semibold text-neutral-700 mb-1.5">
                    Subtitle Sidecar Path (.vtt, .srt, .json3) (Optional)
                  </label>
                  <input
                    type="text"
                    placeholder="C:\Recordings\OBS\2026-11-23.vtt"
                    value={subtitlePath}
                    onChange={(e) => {
                      setSubtitlePath(e.target.value);
                      setErrorMessage(null);
                    }}
                    className="w-full px-4 py-2.5 bg-neutral-50 border border-neutral-300 rounded-xl text-sm focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#C2C944]"
                  />
                  <p className="text-xs text-neutral-500 mt-1">
                    Optional sidecar transcript file if captions are not embedded in the video.
                  </p>
                </div>
              </div>
            )}

            {/* Target Track & Clip Goal / Focus Prompt */}
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4 pt-1">
              {/* Content Track */}
              <div>
                <label className="block text-xs font-semibold text-neutral-700 mb-1.5">
                  Content Track
                </label>
                <select
                  value={track}
                  onChange={(e) => setTrack(e.target.value as RagTrackLabel)}
                  className="w-full px-3.5 py-2.5 bg-neutral-50 border border-neutral-300 rounded-xl text-sm focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#C2C944]"
                >
                  <option value="general">General</option>
                  <option value="ai_tech_edu">AI & Tech Education</option>
                  <option value="gaming_esports">Gaming & Esports</option>
                </select>
                <p className="text-[11px] text-neutral-400 mt-1">
                  Tunes chunking and highlight priors for the genre.
                </p>
              </div>

              {/* Clip Goal / Focus Prompt */}
              <div className="md:col-span-2">
                <label className="block text-xs font-semibold text-neutral-700 mb-1.5">
                  Clip Goal / Focus Prompt (Optional)
                </label>
                <input
                  type="text"
                  placeholder="e.g. Find the funniest reaction, clutch play, or benchmarks explained..."
                  value={focusPrompt}
                  onChange={(e) => setFocusPrompt(e.target.value)}
                  className="w-full px-4 py-2.5 bg-neutral-50 border border-neutral-300 rounded-xl text-sm focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#C2C944]"
                />
                <p className="text-[11px] text-neutral-400 mt-1">
                  Leave blank for automatic multi-modal highlight discovery (energy, heatmaps, cuts).
                </p>
              </div>
            </div>

            {/* Configuration Grid */}
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4 pt-1">
              {/* Layout Preset */}
              <div>
                <label className="block text-xs font-semibold text-neutral-700 mb-1.5">
                  Default Layout Preset
                </label>
                <select
                  value={layoutPreset}
                  onChange={(e) => setLayoutPreset(e.target.value as ClipLayoutPreset)}
                  className="w-full px-3.5 py-2.5 bg-neutral-50 border border-neutral-300 rounded-xl text-sm focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#C2C944]"
                >
                  <option value="center_9_16">Center 9:16</option>
                  <option value="split_30_70_gaming">30/70 Gaming Split</option>
                  <option value="smoothed_speaker_lock">Speaker Lock (Blurred Pad)</option>
                </select>
              </div>

              {/* Conditional Facecam Corner */}
              <div>
                <label className="block text-xs font-semibold text-neutral-700 mb-1.5">
                  Facecam Corner {layoutPreset !== "split_30_70_gaming" && "(Gaming Split Only)"}
                </label>
                <select
                  disabled={layoutPreset !== "split_30_70_gaming"}
                  value={facecamCorner}
                  onChange={(e) => setFacecamCorner(e.target.value as FacecamCorner)}
                  className="w-full px-3.5 py-2.5 bg-neutral-50 border border-neutral-300 rounded-xl text-sm focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#C2C944] disabled:opacity-40"
                >
                  <option value="top_right">Top Right</option>
                  <option value="top_left">Top Left</option>
                  <option value="bottom_right">Bottom Right</option>
                  <option value="bottom_left">Bottom Left</option>
                </select>
              </div>

              {/* Top K */}
              <div>
                <label className="block text-xs font-semibold text-neutral-700 mb-1.5">
                  Max Clips to Generate
                </label>
                <select
                  value={topK}
                  onChange={(e) => setTopK(Number(e.target.value))}
                  className="w-full px-3.5 py-2.5 bg-neutral-50 border border-neutral-300 rounded-xl text-sm focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#C2C944]"
                >
                  <option value={3}>Top 3 Clips</option>
                  <option value={5}>Top 5 Clips (Recommended)</option>
                  <option value={8}>Top 8 Clips</option>
                </select>
              </div>
            </div>

            {/* Collapsible Rubric Sliders */}
            <div className="pt-2 border-t border-neutral-200">
              <button
                type="button"
                onClick={() => setShowWeights(!showWeights)}
                className="flex items-center space-x-2 text-xs font-bold uppercase tracking-wider text-neutral-700 hover:text-neutral-900 transition cursor-pointer"
              >
                <Sliders className="w-3.5 h-3.5" />
                <span>Agency Rubric Weighting (Advanced)</span>
                {showWeights ? <ChevronUp className="w-4 h-4 ml-1" /> : <ChevronDown className="w-4 h-4 ml-1" />}
              </button>

              {showWeights && (
                <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-4 gap-4 mt-4 p-4 bg-neutral-50 rounded-xl border border-neutral-200">
                  <div>
                    <div className="flex justify-between text-xs text-neutral-700 mb-0.5">
                      <span className="font-semibold">Hook Tension</span>
                      <span className="font-mono">{Math.round(weights.hook_tension * 100)}%</span>
                    </div>
                    <span className="text-[11px] text-neutral-400 block mb-1">
                      Strength of opening 3s
                    </span>
                    <input
                      type="range"
                      min="0"
                      max="1"
                      step="0.05"
                      value={weights.hook_tension}
                      onChange={(e) =>
                        setWeights((prev) => ({ ...prev, hook_tension: parseFloat(e.target.value) }))
                      }
                      className="w-full accent-[#C2C944]"
                    />
                  </div>

                  <div>
                    <div className="flex justify-between text-xs text-neutral-700 mb-0.5">
                      <span className="font-semibold">Info Density</span>
                      <span className="font-mono">{Math.round(weights.info_density * 100)}%</span>
                    </div>
                    <span className="text-[11px] text-neutral-400 block mb-1">
                      Information per second
                    </span>
                    <input
                      type="range"
                      min="0"
                      max="1"
                      step="0.05"
                      value={weights.info_density}
                      onChange={(e) =>
                        setWeights((prev) => ({ ...prev, info_density: parseFloat(e.target.value) }))
                      }
                      className="w-full accent-[#C2C944]"
                    />
                  </div>

                  <div>
                    <div className="flex justify-between text-xs text-neutral-700 mb-0.5">
                      <span className="font-semibold">Value Delta</span>
                      <span className="font-mono">{Math.round(weights.value_delta * 100)}%</span>
                    </div>
                    <span className="text-[11px] text-neutral-400 block mb-1">
                      Actionable takeaway
                    </span>
                    <input
                      type="range"
                      min="0"
                      max="1"
                      step="0.05"
                      value={weights.value_delta}
                      onChange={(e) =>
                        setWeights((prev) => ({ ...prev, value_delta: parseFloat(e.target.value) }))
                      }
                      className="w-full accent-[#C2C944]"
                    />
                  </div>

                  <div>
                    <div className="flex justify-between text-xs text-neutral-700 mb-0.5">
                      <span className="font-semibold">Technical Precision</span>
                      <span className="font-mono">{Math.round(weights.technical_precision * 100)}%</span>
                    </div>
                    <span className="text-[11px] text-neutral-400 block mb-1">
                      Accuracy of claims/stats
                    </span>
                    <input
                      type="range"
                      min="0"
                      max="1"
                      step="0.05"
                      value={weights.technical_precision}
                      onChange={(e) =>
                        setWeights((prev) => ({ ...prev, technical_precision: parseFloat(e.target.value) }))
                      }
                      className="w-full accent-[#C2C944]"
                    />
                  </div>
                </div>
              )}
            </div>

            {/* Error Banner */}
            {errorMessage && (
              <div className="p-4 bg-rose-50 border border-rose-200 rounded-xl flex items-start space-x-3 text-rose-800 text-sm">
                <AlertCircle className="w-5 h-5 text-rose-600 flex-shrink-0 mt-0.5" />
                <div>
                  <p className="font-semibold">Notice</p>
                  <p>{errorMessage}</p>
                </div>
              </div>
            )}

            {/* Submit Action */}
            <button
              type="submit"
              disabled={isJobProcessing}
              className="w-full py-3.5 bg-[#C2C944] hover:bg-[#B5BC38] text-white font-semibold text-base rounded-xl shadow-sm transition flex items-center justify-center space-x-2 cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed"
            >
              {isJobProcessing ? (
                <>
                  <Loader2 className="w-5 h-5 animate-spin" />
                  <span>Processing video in background...</span>
                </>
              ) : (
                <>
                  <Scissors className="w-5 h-5" />
                  <span>Find Best Clips</span>
                </>
              )}
            </button>
          </form>
        </div>
      )}

      {/* Mode 2: Search Past Videos Form Card */}
      {workspaceMode === "search" && (
        <div className="bg-white/95 rounded-2xl border border-neutral-300 shadow-sm p-6 md:p-8 mb-8">
          <form onSubmit={handleSearchPastVideos} className="space-y-6">
            <div>
              <label className="block text-xs font-bold uppercase tracking-wider text-neutral-600 mb-2">
                Semantic & Keyword Search across Video RAG Library
              </label>
              <div className="relative">
                <input
                  type="text"
                  placeholder="e.g. Transformer attention mechanisms, clutch victory, or latency drop..."
                  value={searchQuery}
                  onChange={(e) => {
                    setSearchQuery(e.target.value);
                    setErrorMessage(null);
                  }}
                  className="w-full pl-11 pr-4 py-3 bg-neutral-50 border border-neutral-300 rounded-xl text-sm focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#C2C944]"
                />
                <Search className="w-5 h-5 text-neutral-400 absolute left-3.5 top-3.5" />
              </div>
              <p className="text-xs text-neutral-500 mt-1">
                Searches across indexed VOD chunks with reciprocal rank fusion (BM25 + vector similarity).
              </p>
            </div>

            {/* Search Filters Grid */}
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
              {/* Domain Track */}
              <div>
                <label className="block text-xs font-semibold text-neutral-700 mb-1.5">
                  Track Filter
                </label>
                <select
                  value={searchTrack}
                  onChange={(e) => setSearchTrack(e.target.value as RagTrackLabel | "all")}
                  className="w-full px-3.5 py-2.5 bg-neutral-50 border border-neutral-300 rounded-xl text-sm focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#C2C944]"
                >
                  <option value="all">All Tracks</option>
                  <option value="general">General</option>
                  <option value="ai_tech_edu">AI & Tech Education</option>
                  <option value="gaming_esports">Gaming & Esports</option>
                </select>
              </div>

              {/* Min Audio Energy / Spike */}
              <div>
                <label className="block text-xs font-semibold text-neutral-700 mb-1.5">
                  Min Hype / Audio Spike
                </label>
                <select
                  value={searchMinRms === null ? "none" : String(searchMinRms)}
                  onChange={(e) =>
                    setSearchMinRms(e.target.value === "none" ? null : parseFloat(e.target.value))
                  }
                  className="w-full px-3.5 py-2.5 bg-neutral-50 border border-neutral-300 rounded-xl text-sm focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#C2C944]"
                >
                  <option value="none">No Minimum (All Moments)</option>
                  <option value="1.0">Audio Spike +1.0σ (High Reaction)</option>
                  <option value="1.5">Audio Spike +1.5σ (Intense Hype)</option>
                  <option value="2.0">Audio Spike +2.0σ (Peak Scream/Clutch)</option>
                </select>
              </div>

              {/* Top K */}
              <div>
                <label className="block text-xs font-semibold text-neutral-700 mb-1.5">
                  Max Results
                </label>
                <select
                  value={searchTopK}
                  onChange={(e) => setSearchTopK(Number(e.target.value))}
                  className="w-full px-3.5 py-2.5 bg-neutral-50 border border-neutral-300 rounded-xl text-sm focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#C2C944]"
                >
                  <option value={3}>Top 3 Moments</option>
                  <option value={5}>Top 5 Moments (Recommended)</option>
                  <option value={8}>Top 8 Moments</option>
                  <option value={12}>Top 12 Moments</option>
                </select>
              </div>
            </div>

            {/* Error Banner */}
            {errorMessage && (
              <div className="p-4 bg-rose-50 border border-rose-200 rounded-xl flex items-start space-x-3 text-rose-800 text-sm">
                <AlertCircle className="w-5 h-5 text-rose-600 flex-shrink-0 mt-0.5" />
                <div>
                  <p className="font-semibold">Notice</p>
                  <p>{errorMessage}</p>
                </div>
              </div>
            )}

            {/* Search Submit Button */}
            <button
              type="submit"
              disabled={isSearching}
              className="w-full py-3.5 bg-[#C2C944] hover:bg-[#B5BC38] text-white font-semibold text-base rounded-xl shadow-sm transition flex items-center justify-center space-x-2 cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed"
            >
              {isSearching ? (
                <>
                  <Loader2 className="w-5 h-5 animate-spin" />
                  <span>Searching indexed Video RAG store...</span>
                </>
              ) : (
                <>
                  <Search className="w-5 h-5" />
                  <span>Search Video Library</span>
                </>
              )}
            </button>
          </form>
        </div>
      )}

      {/* Live 5-Min Batch Progress Card (Async Polling) */}
      {isJobProcessing && jobResponse && (
        <div className="bg-white/95 rounded-2xl border border-neutral-300 shadow-sm p-6 mb-8">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 mb-3">
            <div className="flex items-center space-x-2.5">
              <Loader2 className="w-5 h-5 animate-spin text-[#C2C944]" />
              <span className="font-bold text-neutral-900 text-sm sm:text-base">
                {getStageLabel(jobResponse.stage, completedBatches, totalBatches)}
              </span>
            </div>
            {totalBatches > 0 && (
              <span className="text-xs font-mono font-semibold bg-neutral-100 border border-neutral-200 px-2.5 py-1 rounded-md text-neutral-700">
                Batch {completedBatches} of {totalBatches} ({progressPct}%)
              </span>
            )}
          </div>

          {/* Visual Progress Bar */}
          <div className="w-full bg-neutral-100 rounded-full h-2.5 overflow-hidden border border-neutral-200">
            {totalBatches > 0 ? (
              <div
                className="bg-[#C2C944] h-2.5 rounded-full transition-all duration-500 ease-out"
                style={{ width: `${Math.max(8, progressPct)}%` }}
              />
            ) : (
              <div className="bg-[#C2C944] h-2.5 rounded-full animate-pulse w-full" />
            )}
          </div>

          <div className="flex justify-between items-center text-[11px] text-neutral-500 mt-2">
            <span>
              Processing VOD in 5-minute batches with 15s seam stitching and energy normalization.
            </span>
            <span className="font-mono">Job: {jobResponse.job_id.slice(0, 8)}...</span>
          </div>
        </div>
      )}

      {/* Mode 1: Completed with zero clips — indexing ran but no moments met the thresholds */}
      {workspaceMode === "clip" && !isJobProcessing && jobResponse && jobResponse.status === "completed" && jobResponse.clips.length === 0 && (
        <div className="bg-white/95 rounded-2xl border border-amber-200 shadow-sm p-8 text-center">
          <AlertTriangle className="w-10 h-10 mx-auto mb-3 text-amber-400" />
          <h3 className="text-lg font-bold text-neutral-900 mb-1">No Clip Moments Found</h3>
          <p className="text-sm text-neutral-600 max-w-lg mx-auto mb-4">
            The video was processed but no segments scored above the minimum energy threshold.
            This can happen with low-energy content, very short or mostly silent videos, or if
            the RAG store is still empty for this video&apos;s chunks.
          </p>
          <div className="text-xs font-mono bg-neutral-50 border border-neutral-200 rounded-lg px-4 py-3 inline-block text-left mb-5">
            <p className="text-neutral-500 mb-1">Job ID</p>
            <p className="text-neutral-800 font-semibold">{jobResponse.job_id}</p>
            <p className="text-neutral-500 mt-2 mb-1">Workspace artifacts</p>
            <p className="text-neutral-700">%TEMP%\content_creation_clipper\{jobResponse.job_id}\</p>
          </div>
          <div className="flex flex-col sm:flex-row items-center justify-center gap-3">
            <button
              type="button"
              onClick={() => {
                setJobResponse(null);
                setErrorMessage(null);
              }}
              className="px-5 py-2.5 bg-[#C2C944] hover:bg-[#B5BC38] text-white rounded-xl text-sm font-semibold transition flex items-center space-x-2 cursor-pointer shadow-sm"
            >
              <Scissors className="w-4 h-4" />
              <span>Re-run with Different Settings</span>
            </button>
            <button
              type="button"
              onClick={() => handleWorkspaceModeChange("search")}
              className="px-5 py-2.5 bg-white border border-neutral-300 hover:bg-neutral-50 text-neutral-800 rounded-xl text-sm font-semibold transition flex items-center space-x-2 cursor-pointer shadow-sm"
            >
              <Search className="w-4 h-4" />
              <span>Search Previously Indexed Videos</span>
            </button>
          </div>
        </div>
      )}

      {/* Mode 1 Results: Ranked Clips from Ingestion */}
      {workspaceMode === "clip" && jobResponse && jobResponse.clips && jobResponse.clips.length > 0 && (
        <div className="space-y-6">
          {/* Source Video Summary Header */}
          <div className="bg-white/95 rounded-2xl border border-neutral-300 shadow-sm p-6 flex flex-col md:flex-row md:items-center justify-between gap-4">
            <div className="min-w-0">
              <span className="text-xs font-semibold text-neutral-500 uppercase tracking-wider">
                Source Video
              </span>
              <h2 className="text-xl md:text-2xl font-bold text-neutral-900 mt-0.5 truncate">
                {jobResponse.source_title}
              </h2>
              <div className="flex flex-wrap items-center gap-2 mt-2 text-xs text-neutral-600">
                <span className="bg-neutral-100 border border-neutral-300 px-2.5 py-1 rounded-md font-mono flex items-center space-x-1">
                  <Clock className="w-3.5 h-3.5 mr-1" />
                  {formatDuration(jobResponse.source_duration_seconds)}
                </span>
                <span className="bg-neutral-100 border border-neutral-300 px-2.5 py-1 rounded-md capitalize">
                  Job: {jobResponse.job_id}
                </span>
                <span className="bg-lime-50 text-lime-800 border border-lime-200 px-2.5 py-1 rounded-md font-semibold">
                  {jobResponse.clips.length} Ranked Moments Found
                </span>
              </div>
              {/* Rendered output location */}
              <p className="text-[11px] text-neutral-400 mt-2 font-mono">
                Rendered MP4s saved to: %TEMP%\content_creation_clipper\{jobResponse.job_id}\
              </p>
            </div>
          </div>

          {/* Ranked Clip Cards */}
          <div className="space-y-6">
            {jobResponse.clips.map((clip, index) => renderClipCard(clip, index, jobResponse.job_id))}
          </div>
        </div>
      )}

      {/* Mode 2 Results: Search Past Videos Results */}
      {workspaceMode === "search" && searchResults && (
        <div className="space-y-6">
          <div className="bg-white/95 rounded-2xl border border-neutral-300 shadow-sm p-6 flex flex-col md:flex-row md:items-center justify-between gap-4">
            <div>
              <span className="text-xs font-semibold text-neutral-500 uppercase tracking-wider">
                Video RAG Library Search
              </span>
              <h2 className="text-xl md:text-2xl font-bold text-neutral-900 mt-0.5">
                Results for &ldquo;{searchQuery}&rdquo;
              </h2>
              <div className="flex flex-wrap items-center gap-2 mt-2 text-xs text-neutral-600">
                <span className="bg-lime-50 text-lime-800 border border-lime-200 px-2.5 py-1 rounded-md font-semibold">
                  {searchResults.length} Moments Found
                </span>
                {searchTrack !== "all" && (
                  <span className="bg-neutral-100 border border-neutral-300 px-2.5 py-1 rounded-md capitalize">
                    Track: {searchTrack}
                  </span>
                )}
                {searchMinRms !== null && (
                  <span className="bg-neutral-100 border border-neutral-300 px-2.5 py-1 rounded-md">
                    Min Audio: +{searchMinRms}σ
                  </span>
                )}
              </div>
            </div>
          </div>

          {searchResults.length === 0 ? (
            <div className="bg-white/95 rounded-2xl border border-neutral-300 shadow-sm p-12 text-center text-neutral-500">
              <Search className="w-10 h-10 mx-auto mb-3 text-neutral-300" />
              <p className="font-semibold text-base text-neutral-700">No Matching Moments Found</p>
              <p className="text-xs text-neutral-500 mt-1 max-w-md mx-auto">
                Try broadening your query keywords or adjusting the audio spike filter.
              </p>
            </div>
          ) : (
            <div className="space-y-6">
              {searchResults.map((clip, index) => renderClipCard(clip, index, clip.job_id || null))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
