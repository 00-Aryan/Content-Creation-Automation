"use client";

import React, { useState } from "react";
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
} from "lucide-react";
import {
  ClipCutRange,
  ClipLayoutPreset,
  ClipperClipItem,
  ClipperJobCreateRequest,
  ClipperJobResponse,
  EvaluationWeights,
  FacecamCorner,
  createClipperJob,
  downloadClipperAsset,
  getClipperDownloadUrl,
  renderClipperClip,
} from "../lib/api";

export function YouTubeClipperWorkspace() {
  // Source input state
  const [sourceMode, setSourceMode] = useState<"youtube" | "local">("youtube");
  const [youtubeUrl, setYoutubeUrl] = useState<string>("");
  const [localVideoPath, setLocalVideoPath] = useState<string>("");
  const [subtitlePath, setSubtitlePath] = useState<string>("");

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

  // Per-clip render state
  const [renderingClips, setRenderingClips] = useState<Record<string, boolean>>({});
  const [clipErrors, setClipErrors] = useState<Record<string, string | null>>({});
  const [expandedCuts, setExpandedCuts] = useState<Record<string, boolean>>({});
  const [clipLayoutOverrides, setClipLayoutOverrides] = useState<Record<string, ClipLayoutPreset>>({});
  const [clipFacecamOverrides, setClipFacecamOverrides] = useState<Record<string, FacecamCorner>>({});
  const [burnCaptionsOverrides, setBurnCaptionsOverrides] = useState<Record<string, boolean>>({});

  // Trigger intake & moment scoring
  async function handleFindClips(e: React.FormEvent) {
    e.preventDefault();
    setErrorMessage(null);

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
      };

      const res = await createClipperJob(payload);
      setJobResponse(res);
    } catch (err: any) {
      setErrorMessage(err.message || "Failed to create clipper job. Ensure backend is running.");
    } finally {
      setIsSubmitting(false);
    }
  }

  // Trigger per-clip FFmpeg render
  async function handleRenderClip(clip: ClipperClipItem) {
    if (!jobResponse) return;
    const clipId = clip.clip_id;

    setRenderingClips((prev) => ({ ...prev, [clipId]: true }));
    setClipErrors((prev) => ({ ...prev, [clipId]: null }));

    try {
      const chosenLayout = clipLayoutOverrides[clipId] || clip.layout_preset;
      const chosenCorner = clipFacecamOverrides[clipId] || clip.facecam_corner;
      const burn = burnCaptionsOverrides[clipId] !== undefined ? burnCaptionsOverrides[clipId] : true;

      const renderRes = await renderClipperClip(jobResponse.job_id, clipId, {
        layout_preset: chosenLayout,
        facecam_corner: chosenCorner,
        burn_captions: burn,
      });

      // Update clip render status in state
      setJobResponse((prev) => {
        if (!prev) return prev;
        const updatedClips = prev.clips.map((c) =>
          c.clip_id === clipId
            ? { ...c, render_status: "ready" as const, download_url: renderRes.download_url }
            : c
        );
        return { ...prev, clips: updatedClips };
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
  async function handleDownload(clipId: string, format: "mp4" | "edl_json") {
    if (!jobResponse) return;
    try {
      await downloadClipperAsset(jobResponse.job_id, clipId, format);
    } catch (err: any) {
      alert(`Download failed: ${err.message || "Resource unavailable"}`);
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

  return (
    <div className="w-full max-w-6xl mx-auto px-4 py-8 select-none">
      {/* Header Banner */}
      <div className="text-center mb-8">
        <span className="text-xs font-bold uppercase tracking-wider text-neutral-700 bg-white/80 px-3.5 py-1.5 rounded-full border border-neutral-300 shadow-sm inline-block mb-3">
          Auto 9:16 Short-Form Generator
        </span>
        <h1 className="text-3xl md:text-5xl font-normal text-[#1A1A1A] tracking-tight">
          YouTube & Video Clipper
        </h1>
        <p className="text-neutral-700 text-sm md:text-base mt-2 max-w-2xl mx-auto">
          Ingest long-form YouTube videos or local OBS recordings, extract peak viral retention moments,
          and render studio-grade 9:16 vertical Shorts with burned-in animated captions.
        </p>
      </div>

      {/* Main Intake Form Card */}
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
                onClick={() => {
                  setSourceMode("youtube");
                  setErrorMessage(null);
                }}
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
                onClick={() => {
                  setSourceMode("local");
                  setErrorMessage(null);
                }}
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
                  Tip: In Windows File Explorer, hold Shift + Right-Click your video and choose &lsquo;Copy as path&rsquo; (quotes are stripped automatically).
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

          {/* Configuration Grid */}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4 pt-2">
            {/* Layout Preset */}
            <div>
              <label className="block text-xs font-semibold text-neutral-700 mb-1.5">
                Default Layout Preset
              </label>
              <select
                value={layoutPreset}
                onChange={(e) => {
                  setLayoutPreset(e.target.value as ClipLayoutPreset);
                  setErrorMessage(null);
                }}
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
                    Strength of the opening 3 seconds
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
                    Facts and insights per second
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
                    Actionable takeaway for the viewer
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
                    Accuracy of claims and numbers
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
            disabled={isSubmitting}
            className="w-full py-3.5 bg-[#C2C944] hover:bg-[#B5BC38] text-white font-semibold text-base rounded-xl shadow-sm transition flex items-center justify-center space-x-2 cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed"
          >
            {isSubmitting ? (
              <>
                <Loader2 className="w-5 h-5 animate-spin" />
                <span>Analyzing transcript & ranking best moments (typically 10–25s)...</span>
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

      {/* Results Section */}
      {jobResponse && (
        <div className="space-y-6">
          {/* Source Video Summary Header */}
          <div className="bg-white/95 rounded-2xl border border-neutral-300 shadow-sm p-6 flex flex-col md:flex-row md:items-center justify-between gap-4">
            <div>
              <span className="text-xs font-semibold text-neutral-500 uppercase tracking-wider">
                Source Video
              </span>
              <h2 className="text-xl md:text-2xl font-bold text-neutral-900 mt-0.5">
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
            </div>
          </div>

          {/* Ranked Clip Cards */}
          <div className="space-y-6">
            {jobResponse.clips.map((clip, index) => {
              const clipId = clip.clip_id;
              const isRendering = !!renderingClips[clipId];
              const isRendered = clip.render_status === "ready";
              const renderError = clipErrors[clipId];
              const isExpanded = !!expandedCuts[clipId];

              const currentLayout = clipLayoutOverrides[clipId] || clip.layout_preset;
              const currentCorner = clipFacecamOverrides[clipId] || clip.facecam_corner;
              const currentBurn =
                burnCaptionsOverrides[clipId] !== undefined ? burnCaptionsOverrides[clipId] : true;

              return (
                <div
                  key={clipId}
                  className="bg-white/95 rounded-2xl border border-neutral-300 shadow-sm overflow-hidden p-6 md:p-8"
                >
                  {/* Top Clip Header */}
                  <div className="flex flex-col md:flex-row md:items-start justify-between gap-4 pb-4 border-b border-neutral-200">
                    <div className="space-y-1">
                      <div className="flex items-center space-x-2">
                        <span className="bg-[#1A1A1A] text-white text-xs font-extrabold px-2.5 py-1 rounded-md">
                          #{index + 1}
                        </span>
                        <span className="bg-neutral-100 border border-neutral-300 text-xs font-mono px-2 py-0.5 rounded">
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
                      </div>
                      <h3 className="text-xl font-bold text-neutral-900 pt-1">{clip.title}</h3>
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

                    {/* Quick EDL Download Button */}
                    <div className="flex items-center space-x-2 self-start">
                      <button
                        type="button"
                        onClick={() => handleDownload(clipId, "edl_json")}
                        className="flex items-center space-x-1.5 px-3 py-1.5 rounded-lg border border-neutral-300 bg-white hover:bg-neutral-50 text-neutral-700 text-xs font-medium transition cursor-pointer shadow-sm"
                        title="Timestamped edit decision list for external editors"
                      >
                        <FileJson className="w-4 h-4 text-neutral-500" />
                        <span>Download Cut List (.json)</span>
                      </button>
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
                            <div className="flex items-center space-x-2">
                              <span className="font-mono text-neutral-500 font-semibold">
                                Cut {cIdx + 1}:
                              </span>
                              <span className="font-mono bg-neutral-100 px-1.5 py-0.5 rounded text-neutral-700 font-bold">
                                {cut.start_second.toFixed(1)}s - {cut.end_second.toFixed(1)}s
                              </span>
                              <span className="text-neutral-800 line-clamp-1 italic">
                                &ldquo;{cut.spoken_text}&rdquo;
                              </span>
                            </div>
                            {cut.overlay_text && (
                              <span className="text-lime-800 font-semibold bg-lime-50 border border-lime-200 px-2 py-0.5 rounded text-[11px] whitespace-nowrap">
                                Tag: {cut.overlay_text}
                              </span>
                            )}
                          </div>
                        ))}
                      </div>
                    )}
                  </div>

                  {/* Render Controls & Preview Section */}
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

                      <div className="flex items-center space-x-3 pt-1">
                        <button
                          type="button"
                          disabled={isRendering}
                          onClick={() => handleRenderClip(clip)}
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
                            onClick={() => handleDownload(clipId, "mp4")}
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
                      {isRendered && jobResponse ? (
                        <div className="w-full flex flex-col items-center">
                          <video
                            controls
                            playsInline
                            className="rounded-lg shadow-md max-h-[360px] w-auto border border-neutral-300"
                            src={getClipperDownloadUrl(jobResponse.job_id, clipId, "mp4")}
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
                </div>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}
