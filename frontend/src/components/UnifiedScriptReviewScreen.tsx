"use client";

import React, { useState, useEffect, useMemo, useRef } from "react";
import {
  ChevronLeft,
  ChevronDown,
  ChevronUp,
  Sparkles,
  ShieldCheck,
  Film,
  Bot,
  AlertTriangle,
  RefreshCw,
  Copy,
  Download,
  RotateCcw,
  CheckCircle2,
  Sliders,
  Send,
  Eye,
  Edit3,
  ExternalLink,
  BookOpen,
  Undo2,
  Info,
  PanelRight,
} from "lucide-react";
import {
  TopicItem,
  EvidenceSourceItem,
  ScriptEvaluateResponse,
  EvaluationWeights,
  StrategistCritique,
  DirectorStoryboard,
  GamingInputs,
  RunTelemetrySummary,
  generateScript,
  evaluateScript,
  finalizeScriptWorkflow,
  exportScriptAsset,
  cleanTopicExcerpt,
} from "../lib/api";
import { RunTelemetryDrawer } from "./RunTelemetryDrawer";

interface ScriptSnapshot {
  visualHook: string;
  spokenHook: string;
  scriptBody: string;
  callToAction: string;
  scenesCount: number;
  label?: string;
}

interface UnifiedScriptReviewScreenProps {
  topic: TopicItem;
  contentStrategy: "education" | "gaming";
  gamingInputs?: GamingInputs | null;
  onReset: () => void;
  onBack: () => void;
}

export function UnifiedScriptReviewScreen({
  topic,
  contentStrategy,
  gamingInputs,
  onReset,
  onBack,
}: UnifiedScriptReviewScreenProps) {
  const isGaming = contentStrategy === "gaming";
  const pluginId = isGaming ? "gaming_esports" : "ai_engineering";

  // Dynamic Rubric default weights based on active track
  const defaultWeights = useMemo<EvaluationWeights>(() => {
    return isGaming
      ? { hook_tension: 0.35, info_density: 0.25, value_delta: 0.20, technical_precision: 0.20 }
      : { hook_tension: 0.30, info_density: 0.25, value_delta: 0.25, technical_precision: 0.20 };
  }, [isGaming]);

  // Generation & evaluation states
  const [generating, setGenerating] = useState(false);
  const [refining, setRefining] = useState(false);
  const [evaluating, setEvaluating] = useState(false);
  const [llmAuditing, setLlmAuditing] = useState(false);
  const [finalizing, setFinalizing] = useState(false);
  const [isFinalized, setIsFinalized] = useState(false);
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Asset export states
  const [exportingFormat, setExportingFormat] = useState<"shot_sheet_md" | "edl_json" | null>(null);
  const [exportError, setExportError] = useState<string | null>(null);

  // Editable script fields
  const [visualHook, setVisualHook] = useState("");
  const [spokenHook, setSpokenHook] = useState("");
  const [scriptBody, setScriptBody] = useState("");
  const [callToAction, setCallToAction] = useState("");
  const [scenesCount, setScenesCount] = useState(3);

  // Evidence sources attached from research
  const [evidenceSources, setEvidenceSources] = useState<EvidenceSourceItem[]>([]);
  const [expandedSourceId, setExpandedSourceId] = useState<string | null>(null);

  // Client-side revision history stack for 1-click Undo
  const [historyStack, setHistoryStack] = useState<ScriptSnapshot[]>([]);

  // AI Refinement input prompt
  const [refinePrompt, setRefinePrompt] = useState("");

  // Quality check results
  const [evaluation, setEvaluation] = useState<ScriptEvaluateResponse | null>(null);

  // Agency Rubric sliders
  const [weights, setWeights] = useState<EvaluationWeights>(defaultWeights);
  const [showRubricPanel, setShowRubricPanel] = useState(false);

  // Strategist quantitative critique
  const [critique, setCritique] = useState<StrategistCritique | null>(null);
  const [revisionCount, setRevisionCount] = useState<number>(0);

  // Multimodal Director storyboard
  const [storyboard, setStoryboard] = useState<DirectorStoryboard | null>(null);

  // Fallback transparency
  const [usedFallback, setUsedFallback] = useState<boolean>(false);
  const [fallbackReason, setFallbackReason] = useState<string | null>(null);

  // Run telemetry inspector (collapsed by default so main canvas stays uncluttered)
  const [telemetryRuns, setTelemetryRuns] = useState<RunTelemetrySummary[]>([]);
  const [showInspector, setShowInspector] = useState<boolean>(false);

  // Track-aware quick hook rewrite chips
  const hookChips = useMemo(() => {
    if (isGaming) {
      return [
        {
          id: "nerf_outrage",
          label: "Nerf Outrage",
          instruction:
            "Rewrite the opening 0-3s hook focusing on controversial patch nerfs, community outrage, and weapon stat penalties.",
        },
        {
          id: "rank_edge",
          label: "Rank Edge",
          instruction:
            "Rewrite the opening 0-3s hook front-loading an immediate game-winning micro-decision for ranked climbers.",
        },
        {
          id: "mid_clutch_freeze",
          label: "Mid-Clutch Freeze",
          instruction:
            "Rewrite the opening 0-3s hook starting mid-clutch with a tactical freeze-frame decision and crosshair placement.",
        },
      ];
    }
    return [
      {
        id: "contrarian_myth_bust",
        label: "Contrarian Myth-Bust",
        instruction:
          "Rewrite the opening 0-3s hook as a contrarian myth-bust that shatters a common industry misconception.",
      },
      {
        id: "stat_shock",
        label: "Stat Shock",
        instruction:
          "Rewrite the opening 0-3s hook front-loading an eye-opening quantitative statistic or benchmark.",
      },
      {
        id: "demo_first",
        label: "Demo First",
        instruction:
          "Rewrite the opening 0-3s hook with an immediate hands-on code or demo breakthrough.",
      },
    ];
  }, [isGaming]);

  const threadId = useMemo(() => `topic_${topic.id}`, [topic.id]);

  // Live word count and duration calculation (2.25 words/sec)
  const totalWords = useMemo(() => {
    // The generated body is the full script, so count the hook and CTA only when they are separate.
    const body = scriptBody.trim();
    const hook = spokenHook.trim();
    const cta = callToAction.trim();
    const combined = [body.includes(hook) ? "" : hook, body, body.includes(cta) ? "" : cta]
      .filter(Boolean)
      .join(" ");
    return combined ? combined.split(/\s+/).length : 0;
  }, [spokenHook, scriptBody, callToAction]);

  const estimatedSeconds = useMemo(() => {
    return Math.max(Math.round(totalWords / 2.25), 10);
  }, [totalWords]);

  const aiErrorKind: "quota" | "busy" | "invalid" | null = !error
    ? null
    : error.includes("invalid response")
      ? "invalid"
      : error.includes("AI is busy") || error.includes("AI providers are busy")
        ? "busy"
        : /limit reached|budget|429/i.test(error)
          ? "quota"
          : null;
  const isBudgetCapped = aiErrorKind !== null;
  const aiErrorTitle =
    aiErrorKind === "invalid" ? "Script Not Finished" : aiErrorKind === "busy" ? "AI Temporarily Unavailable" : "AI Limit Reached";
  const aiDisabledPlaceholder =
    aiErrorKind === "invalid"
      ? "The AI reply was invalid. Edit manually below, or try again."
      : aiErrorKind === "busy"
        ? "AI is busy. Edit manually below, or try again."
        : "AI limit reached. Edit manually below, or try after it resets.";

  const autoGeneratedTopicId = useRef<string | null>(null);
  const lastManualSnapshotAtRef = useRef<number>(0);

  useEffect(() => {
    // React dev mode runs effects twice; each generation spends real model quota.
    if (autoGeneratedTopicId.current === topic.id) return;
    autoGeneratedTopicId.current = topic.id;
    // Automatically generate initial draft on mount
    handleInitialGenerate();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [topic.id]);

  function pushSnapshot(label?: string) {
    if (!spokenHook && !scriptBody) return;
    if (!label) {
      const now = Date.now();
      // Group rapid keystrokes into a single undo checkpoint every 4 seconds
      if (now - lastManualSnapshotAtRef.current < 4000) return;
      lastManualSnapshotAtRef.current = now;
    } else {
      lastManualSnapshotAtRef.current = 0;
    }
    setHistoryStack((prev) => [
      ...prev,
      {
        visualHook,
        spokenHook,
        scriptBody,
        callToAction,
        scenesCount,
        label: label || "Manual Edit",
      },
    ]);
  }

  function handleUndoLastEdit() {
    if (historyStack.length === 0) return;
    const previous = historyStack[historyStack.length - 1];
    setHistoryStack((prev) => prev.slice(0, -1));

    setVisualHook(previous.visualHook);
    setSpokenHook(previous.spokenHook);
    setScriptBody(previous.scriptBody);
    setCallToAction(previous.callToAction);
    setScenesCount(previous.scenesCount);

    runQualityCheck(previous.scriptBody, previous.callToAction);
  }

  async function handleInitialGenerate() {
    setGenerating(true);
    setError(null);
    try {
      const generated = await generateScript(topic.id, {
        weights,
        plugin_id: pluginId,
        gaming_inputs: isGaming ? gamingInputs : undefined,
      });
      setVisualHook(generated.opening_visual_hook);
      setSpokenHook(generated.hook);
      setScriptBody(generated.script_text);
      setCallToAction(generated.cta);
      setScenesCount(generated.scenes_count || 3);
      if (generated.evidence_sources && generated.evidence_sources.length > 0) {
        setEvidenceSources(generated.evidence_sources);
      }
      if (generated.critique) {
        setCritique(generated.critique);
      }
      setRevisionCount(generated.revision_count ?? 0);
      if (generated.storyboard) {
        setStoryboard(generated.storyboard);
      }
      setUsedFallback(Boolean(generated.used_fallback));
      setFallbackReason(generated.fallback_reason || null);
      if (generated.telemetry) {
        setTelemetryRuns([generated.telemetry]);
      } else {
        setTelemetryRuns([]);
      }

      // Fast deterministic quality evaluation
      runQualityCheck(generated.script_text, generated.cta);
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : String(err);
      setError(msg || "Failed to generate video script");
    } finally {
      setGenerating(false);
    }
  }

  async function runQualityCheck(currentScript: string, currentCta: string) {
    setEvaluating(true);
    try {
      const evalRes = await evaluateScript({
        topic_id: topic.id,
        script_text: currentScript,
        cta_text: currentCta,
        source_text: topic.excerpt || undefined,
      });
      setEvaluation(evalRes);
      if (evalRes.evidence_sources && evalRes.evidence_sources.length > 0) {
        setEvidenceSources(evalRes.evidence_sources);
      }
    } catch (err: unknown) {
      console.warn("Quality evaluation warning:", err);
    } finally {
      setEvaluating(false);
    }
  }

  async function handleRefineWithAi(e: React.FormEvent) {
    e.preventDefault();
    if (!refinePrompt.trim() || isBudgetCapped) return;

    // Save snapshot before AI modification
    pushSnapshot(`Before: ${refinePrompt.trim()}`);

    setRefining(true);
    setError(null);
    try {
      const refined = await generateScript(topic.id, {
        instruction: refinePrompt.trim(),
        current_script: scriptBody,
        current_hook: spokenHook,
        current_cta: callToAction,
        current_visual_hook: visualHook,
        plugin_id: pluginId,
        weights,
        gaming_inputs: isGaming ? gamingInputs : undefined,
      });

      setVisualHook(refined.opening_visual_hook);
      setSpokenHook(refined.hook);
      setScriptBody(refined.script_text);
      setCallToAction(refined.cta);
      setRefinePrompt("");
      if (refined.evidence_sources && refined.evidence_sources.length > 0) {
        setEvidenceSources(refined.evidence_sources);
      }
      if (refined.critique) {
        setCritique(refined.critique);
      }
      setRevisionCount(refined.revision_count ?? 0);
      if (refined.storyboard) {
        setStoryboard(refined.storyboard);
      }
      setUsedFallback(Boolean(refined.used_fallback));
      setFallbackReason(refined.fallback_reason || null);
      if (refined.telemetry) {
        setTelemetryRuns((prev) => [...prev, refined.telemetry!]);
      }

      runQualityCheck(refined.script_text, refined.cta);
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : String(err);
      setError(msg || "Failed to refine script with AI");
    } finally {
      setRefining(false);
    }
  }

  async function handleQuickHookRewrite(chipLabel: string, promptInstruction: string) {
    if (isBudgetCapped || refining || generating) return;
    pushSnapshot(`Quick Hook: ${chipLabel}`);
    setRefining(true);
    setError(null);
    try {
      const refined = await generateScript(topic.id, {
        instruction: promptInstruction,
        current_script: scriptBody,
        current_hook: spokenHook,
        current_cta: callToAction,
        current_visual_hook: visualHook,
        plugin_id: pluginId,
        weights,
        gaming_inputs: isGaming ? gamingInputs : undefined,
      });
      setVisualHook(refined.opening_visual_hook);
      setSpokenHook(refined.hook);
      setScriptBody(refined.script_text);
      setCallToAction(refined.cta);
      if (refined.evidence_sources && refined.evidence_sources.length > 0) {
        setEvidenceSources(refined.evidence_sources);
      }
      if (refined.critique) setCritique(refined.critique);
      setRevisionCount(refined.revision_count ?? 0);
      if (refined.storyboard) setStoryboard(refined.storyboard);
      setUsedFallback(Boolean(refined.used_fallback));
      setFallbackReason(refined.fallback_reason || null);
      if (refined.telemetry) {
        setTelemetryRuns((prev) => [...prev, refined.telemetry!]);
      }
      runQualityCheck(refined.script_text, refined.cta);
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : String(err);
      setError(msg || "Failed to rewrite hook");
    } finally {
      setRefining(false);
    }
  }

  async function handleExportAsset(format: "shot_sheet_md" | "edl_json") {
    setExportingFormat(format);
    setExportError(null);
    try {
      await exportScriptAsset(topic.id, format);
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : String(err);
      setExportError(msg || `Failed to export ${format}`);
    } finally {
      setExportingFormat(null);
    }
  }

  async function handleRunLlmFactCheck() {
    setLlmAuditing(true);
    setError(null);
    try {
      const evalRes = await evaluateScript({
        topic_id: topic.id,
        script_text: scriptBody,
        cta_text: callToAction,
        source_text: topic.excerpt || undefined,
        use_llm: true,
      });
      setEvaluation(evalRes);
      if (evalRes.evidence_sources && evalRes.evidence_sources.length > 0) {
        setEvidenceSources(evalRes.evidence_sources);
      }
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : String(err);
      setError(msg || "AI fact check failed");
    } finally {
      setLlmAuditing(false);
    }
  }

  async function handleApproveAndFinalize() {
    setFinalizing(true);
    setError(null);
    try {
      // Executes Stages 3-7 LangGraph gates under the hood
      await finalizeScriptWorkflow(topic.id, threadId);
      setIsFinalized(true);
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : String(err);
      setError(msg || "Failed to finalize script workflow");
    } finally {
      setFinalizing(false);
    }
  }

  function handleCopyScript() {
    const fullText = [
      `TOPIC: ${topic.title}`,
      isGaming ? `FORMAT: 60s Short Video (${contentStrategy})` : `FORMAT: 35-55 second video (${contentStrategy})`,
      `ESTIMATED DURATION: ~${estimatedSeconds}s (${totalWords} words)`,
      "",
      `[0-3s VISUAL TEXT OVERLAY]`,
      `"${visualHook}"`,
      "",
      `[SPOKEN HOOK]`,
      spokenHook,
      "",
      `[MAIN SCRIPT BODY]`,
      scriptBody,
      "",
      `[CALL TO ACTION]`,
      callToAction,
    ].join("\n");

    navigator.clipboard.writeText(fullText);
    setCopied(true);
    setTimeout(() => setCopied(false), 2500);
  }

  function handleDownloadTxt() {
    const fullText = [
      `TITLE: ${topic.title}`,
      `STRATEGY: ${contentStrategy === "education" ? "AI & Tech Education" : "Gaming & Esports"}`,
      `ESTIMATED DURATION: ${estimatedSeconds}s (${totalWords} words)`,
      "=".repeat(50),
      "",
      "[VISUAL HOOK CUE - 0-3s]",
      `"${visualHook}"`,
      "",
      "[SPOKEN HOOK]",
      spokenHook,
      "",
      "[SCRIPT BODY]",
      scriptBody,
      "",
      "[CALL TO ACTION]",
      callToAction,
      "",
      "=".repeat(50),
      `Verified with Content Creation Automation Studio`,
    ].join("\n");

    const blob = new Blob([fullText], { type: "text/plain;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `script_${topic.id.slice(0, 12)}.txt`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
  }

  const strategyLabel =
    contentStrategy === "education" ? "AI & Tech Education" : "Gaming & Esports";

  // Plain language quality gate checks
  const qg = evaluation?.quality_gate;
  const clicheList = qg?.cliche_warnings || evaluation?.banned_cliches_found || [];
  const invalidCits = qg?.invalid_citations || evaluation?.invalid_evidence_citations || [];
  const pacingStatus = qg?.pacing_status || (estimatedSeconds <= 60 && estimatedSeconds >= 20 ? "Good" : "Adjust Pacing");
  // Education never shows a check result for a script that does not exist yet.
  const eduEmpty = !isGaming && totalWords === 0;
  const durationLabel = eduEmpty ? "No script yet" : `~${estimatedSeconds}s spoken duration (${totalWords} words)`;

  const displayTopicExcerpt = useMemo(
    () => cleanTopicExcerpt(topic.excerpt),
    [topic.excerpt]
  );

  const totalRunTokens = useMemo(
    () => telemetryRuns.reduce((acc, r) => acc + r.total_tokens, 0),
    [telemetryRuns]
  );

  const hasStoryboard = Boolean(storyboard && storyboard.cues && storyboard.cues.length > 0);
  const hasLlmAudit = Boolean(
    evaluation?.llm_faithfulness_score !== null &&
      evaluation?.llm_faithfulness_score !== undefined
  );

  return (
    <div className={`flex-1 bg-[#D9D9D9] p-4 sm:p-6 md:p-12 pb-32 ${isGaming ? "" : "edu-review"}`}>
      {/* Top Navigation Bar */}
      <div
        className={`${showInspector ? "max-w-6xl" : "max-w-4xl"} mx-auto flex flex-wrap items-center justify-between gap-2 mb-6 sm:mb-8 pb-4 border-b border-neutral-300 transition-all`}
      >
        <button
          type="button"
          onClick={onBack}
          className="flex items-center text-sm font-medium text-neutral-700 hover:text-neutral-900 transition-colors cursor-pointer"
        >
          <ChevronLeft className="w-4 h-4 mr-1" />
          Back to Topics
        </button>

        <div className="flex flex-wrap items-center gap-2 text-xs font-semibold uppercase tracking-wider text-neutral-600">
          <span className="bg-white/80 px-3 py-1 rounded-full border border-neutral-300 shadow-sm">
            {strategyLabel}
          </span>
          <span className="bg-white/80 px-3 py-1 rounded-full border border-neutral-300 shadow-sm">
            {isGaming ? "Format: 60s Short Video" : "35-55s Video"}
          </span>
          <button
            type="button"
            data-testid="toggle-telemetry-btn"
            onClick={() => setShowInspector((v) => !v)}
            aria-expanded={showInspector}
            title="Inspect token usage, stage timing, models, and checks"
            className={`inline-flex items-center space-x-1.5 px-3 py-1 rounded-full border shadow-sm transition cursor-pointer normal-case tracking-normal ${
              showInspector
                ? "bg-neutral-900 text-white border-neutral-900"
                : "bg-white/90 text-neutral-700 border-neutral-300 hover:bg-white hover:text-neutral-950"
            }`}
          >
            <PanelRight className="w-3.5 h-3.5" />
            <span>Context</span>
            {totalRunTokens > 0 && (
              <span
                className={`font-mono text-[10px] px-1.5 py-0.5 rounded-full ${
                  showInspector ? "bg-white/20 text-white" : "bg-neutral-100 text-neutral-600"
                }`}
              >
                {totalRunTokens >= 1000
                  ? `${(totalRunTokens / 1000).toFixed(1)}K`
                  : totalRunTokens}
              </span>
            )}
          </button>
        </div>
      </div>

      <div
        className={`${
          showInspector ? "max-w-6xl lg:flex lg:items-start lg:gap-6" : "max-w-4xl"
        } mx-auto transition-all`}
      >
      <div className="flex-1 min-w-0">
        {/* Step Indicator */}
        <div className="text-center mb-6">
          <span className="text-xs font-bold uppercase tracking-wider text-neutral-600 bg-white/70 px-3.5 py-1.5 rounded-full border border-neutral-300 shadow-sm inline-block mb-2">
            Step 3 of 3: Script &amp; Review Studio
          </span>
          <h1 className="text-2xl md:text-3xl font-semibold text-neutral-900 tracking-tight">
            {topic.title}
          </h1>
          <p className="text-xs text-neutral-600 mt-1 max-w-xl mx-auto line-clamp-2">
            {displayTopicExcerpt || "Review, edit manually or refine with AI, and finalize your video script."}
          </p>
        </div>

        {/* Calm Budget Banner */}
        {isBudgetCapped && (
          <div className="mb-6 p-4 bg-amber-50 border border-amber-200 rounded-xl flex items-start space-x-3 text-amber-900 text-xs shadow-sm">
            <Info className="w-4 h-4 text-amber-600 flex-shrink-0 mt-0.5" />
            <div>
              <p className="font-bold text-sm">{aiErrorTitle}</p>
              <p className="mt-0.5 text-amber-800">
                {error}
                {aiErrorKind === "quota" ? " You can edit manually or try after it resets." : ""}
              </p>
              {!generating && (
                <button
                  type="button"
                  onClick={scriptBody.trim() ? () => setError(null) : handleInitialGenerate}
                  className="mt-2 px-3 py-1.5 bg-white border border-amber-300 rounded-lg font-semibold text-amber-900 hover:bg-amber-100 cursor-pointer"
                >
                  {scriptBody.trim() ? "Dismiss" : "Try Again"}
                </button>
              )}
            </div>
          </div>
        )}

        {/* Transparency Banner */}
        {usedFallback && (
          <div className="mb-6 p-4 bg-sky-50 border border-sky-200 rounded-xl flex items-start space-x-3 text-sky-900 text-xs shadow-sm">
            <Info className="w-4 h-4 text-sky-600 flex-shrink-0 mt-0.5" />
            <div>
              <div className="flex items-center space-x-2">
                <span className="font-bold text-sm">Offline Fallback Mode — live LLM bypassed</span>
                <span className="bg-sky-200/80 text-sky-800 text-[10px] font-semibold px-2 py-0.5 rounded-full">
                  Deterministic Engine
                </span>
              </div>
              <p className="mt-0.5 text-sky-800">
                Running in deterministic offline mode with zero external API calls. Live inference keys are not required.
                {fallbackReason ? ` (Reason: ${fallbackReason})` : ""}
              </p>
            </div>
          </div>
        )}

        {error && !isBudgetCapped && (
          <div className="mb-6 p-4 bg-red-50 border border-red-200 rounded-lg flex items-start space-x-3 text-red-800 text-sm">
            <AlertTriangle className="w-5 h-5 text-red-500 flex-shrink-0 mt-0.5" />
            <div>
              <p className="font-semibold">Notice</p>
              <p>{error}</p>
            </div>
          </div>
        )}

        {generating ? (
          <div className="bg-white p-12 rounded-xl text-center border border-neutral-200 shadow-sm">
            <Sparkles className="w-8 h-8 animate-spin mx-auto text-lime-600 mb-3" />
            <p className="text-base font-semibold text-neutral-900">
              {isGaming ? "Generating High-Retention Video Script..." : "Writing your script. This usually takes 15-90 seconds."}
            </p>
            <p className="text-xs text-neutral-500 mt-1">
              {isGaming
                ? "Framing 0-3s visual hook, spoken value body, and video-native CTA."
                : "The Strategist plans it, the Writer drafts it, and the Director builds the shot plan."}
            </p>
          </div>
        ) : isFinalized ? (
          /* Finalized Success Screen */
          <div className="bg-white rounded-xl p-8 md:p-12 border border-green-200 shadow-md text-center">
            <div className="w-16 h-16 bg-green-100 rounded-full flex items-center justify-center mx-auto mb-4 text-green-600">
              <CheckCircle2 className="w-9 h-9" />
            </div>

            <h3 className="text-2xl md:text-3xl font-bold text-neutral-900 mb-2">
              Your Video Script is Ready!
            </h3>
            <p className="text-sm text-neutral-600 max-w-md mx-auto mb-8">
              {critique?.approved && !usedFallback
                ? "The Strategist approved this script. It is ready for recording or video synthesis."
                : "You finalized this draft without Strategist approval. Review its facts before recording."}
            </p>

            {/* Quick Script Summary Box */}
            <div className="bg-neutral-50 rounded-xl p-5 max-w-xl mx-auto mb-8 text-left border border-neutral-200 space-y-3 text-sm">
              <div>
                <span className="text-xs font-bold uppercase tracking-wider text-neutral-500 block mb-0.5">
                  Visual Cue
                </span>
                <p className="font-semibold text-neutral-900">&ldquo;{visualHook}&rdquo;</p>
              </div>

              <div>
                <span className="text-xs font-bold uppercase tracking-wider text-neutral-500 block mb-0.5">
                  Spoken Hook
                </span>
                <p className="text-neutral-800">{spokenHook}</p>
              </div>

              <div>
                <span className="text-xs font-bold uppercase tracking-wider text-neutral-500 block mb-0.5">
                  Estimated Timing
                </span>
                <p className="text-neutral-700 font-medium">
                  {eduEmpty ? "No script yet" : `~${estimatedSeconds}s duration (${totalWords} words)`}
                </p>
              </div>
            </div>

            {exportError && (
              <div className="max-w-xl mx-auto mb-6 p-3 bg-red-50 border border-red-200 rounded-lg text-xs text-red-800 flex items-center justify-between text-left">
                <span>Export notice: {exportError}</span>
                <button type="button" onClick={() => setExportError(null)} className="font-bold underline ml-2 cursor-pointer">
                  Dismiss
                </button>
              </div>
            )}

            {/* Export Actions */}
            <div className="flex flex-col sm:flex-row flex-wrap items-center justify-center gap-3 sm:gap-4">
              <button
                type="button"
                onClick={handleCopyScript}
                className="w-full sm:w-auto px-6 py-3 bg-[#C2C944] hover:bg-[#B5BC38] text-[#1A1A1A] font-semibold text-sm rounded-lg shadow transition flex items-center justify-center space-x-2 cursor-pointer"
              >
                <Copy className="w-4 h-4" />
                <span>{copied ? "Copied to Clipboard!" : "Copy Full Script"}</span>
              </button>

              <button
                type="button"
                onClick={handleDownloadTxt}
                className="w-full sm:w-auto px-6 py-3 bg-neutral-100 hover:bg-neutral-200 text-neutral-800 font-semibold text-sm rounded-lg border border-neutral-300 transition flex items-center justify-center space-x-2 cursor-pointer"
              >
                <Download className="w-4 h-4" />
                <span>Download .txt</span>
              </button>

              {storyboard && storyboard.cues && storyboard.cues.length > 0 && (
                <>
                  <button
                    type="button"
                    data-testid="final-export-shot-sheet-btn"
                    disabled={exportingFormat !== null}
                    onClick={() => handleExportAsset("shot_sheet_md")}
                    className="w-full sm:w-auto px-6 py-3 bg-neutral-900 hover:bg-neutral-800 text-white font-semibold text-sm rounded-lg shadow transition flex items-center justify-center space-x-2 cursor-pointer disabled:opacity-50"
                  >
                    <Download className="w-4 h-4" />
                    <span>{exportingFormat === "shot_sheet_md" ? "Exporting..." : "Download Shot Sheet (.md)"}</span>
                  </button>

                  <button
                    type="button"
                    data-testid="final-export-edl-json-btn"
                    disabled={exportingFormat !== null}
                    onClick={() => handleExportAsset("edl_json")}
                    className="w-full sm:w-auto px-6 py-3 bg-neutral-100 hover:bg-neutral-200 text-neutral-800 font-semibold text-sm rounded-lg border border-neutral-300 transition flex items-center justify-center space-x-2 cursor-pointer disabled:opacity-50"
                  >
                    <Download className="w-4 h-4" />
                    <span>{exportingFormat === "edl_json" ? "Exporting..." : "Download Edit JSON (.json)"}</span>
                  </button>
                </>
              )}

              <button
                type="button"
                onClick={onReset}
                className="w-full sm:w-auto px-6 py-3 bg-white hover:bg-neutral-50 text-neutral-700 font-semibold text-sm rounded-lg border border-neutral-300 transition flex items-center justify-center space-x-2 cursor-pointer"
              >
                <RotateCcw className="w-4 h-4" />
                <span>Create Another Script</span>
              </button>
            </div>
          </div>
        ) : (
          /* Unified Script Editor & Live Review Workspace */
          <div className="space-y-6">
            {/* Top Workspace Header Bar */}
            <div className="flex flex-wrap items-center justify-between gap-2 bg-white px-4 sm:px-5 py-3 rounded-xl border border-neutral-200 shadow-sm">
              <div className="flex items-center space-x-2 text-sm text-neutral-800">
                <Film className="w-4 h-4 text-neutral-500 flex-shrink-0" />
                <span className="font-semibold">Interactive Script Editor</span>
                <span className="text-neutral-400">•</span>
                <span className="text-xs text-neutral-500">
                  {isGaming ? `${scenesCount} Director Scenes` : eduEmpty ? "No script yet" : `${scenesCount} shots`}
                </span>
              </div>

              <div className="flex items-center space-x-2">
                {/* 1-Click Undo to Previous Version Button */}
                <button
                  type="button"
                  onClick={handleUndoLastEdit}
                  disabled={historyStack.length === 0}
                  className="flex items-center space-x-1.5 text-xs text-neutral-700 hover:text-neutral-900 font-semibold py-1.5 px-3 border border-neutral-300 rounded-lg hover:bg-neutral-50 transition cursor-pointer disabled:opacity-30 disabled:cursor-not-allowed"
                  title={historyStack.length > 0 ? "Undo to previous version" : "No previous edits"}
                >
                  <Undo2 className="w-3.5 h-3.5" />
                  <span>Undo Edit {historyStack.length > 0 ? `(${historyStack.length})` : ""}</span>
                </button>

                <button
                  type="button"
                  onClick={handleInitialGenerate}
                  disabled={generating || refining}
                  className="flex items-center space-x-1.5 text-xs text-neutral-700 hover:text-neutral-900 font-semibold py-1.5 px-3 border border-neutral-300 rounded-lg hover:bg-neutral-50 transition cursor-pointer disabled:opacity-50"
                >
                  <RefreshCw className={`w-3.5 h-3.5 ${generating ? "animate-spin" : ""}`} />
                  <span>{scriptBody.trim() ? "Reset to Original" : "Generate Script"}</span>
                </button>
              </div>
            </div>

            {/* Agency Rubric Panel (Collapsible Weightage Sliders) */}
            <div className="bg-white rounded-xl border border-neutral-200 shadow-sm overflow-hidden">
              <button
                type="button"
                onClick={() => setShowRubricPanel((v) => !v)}
                className="w-full px-4 sm:px-5 py-3.5 flex flex-col sm:flex-row sm:items-center justify-between gap-2 text-left hover:bg-neutral-50 transition cursor-pointer"
              >
                <div className="flex items-center space-x-2 text-sm text-neutral-800 font-semibold">
                  <Sliders className="w-4 h-4 text-neutral-600 flex-shrink-0" />
                  <span>{isGaming ? "Agency Rubric Weightage Sliders" : "What should this script prioritize?"}</span>
                  <span className="text-xs font-normal text-neutral-400 hidden lg:inline">
                    {isGaming
                      ? "(Curiosity / Fluff-Zero / Before-After / Technical Depth)"
                      : "(Hook / Keep it tight / Clear takeaway / Technical detail)"}
                  </span>
                </div>
                <div className="flex items-center justify-between sm:justify-end space-x-2 text-xs font-medium text-neutral-600">
                  <span className="bg-neutral-100 px-2.5 py-1 rounded-md border border-neutral-200 font-mono text-[11px] whitespace-nowrap">
                    Hook: {(weights.hook_tension * 100).toFixed(0)}% • Info: {(weights.info_density * 100).toFixed(0)}% • Value: {(weights.value_delta * 100).toFixed(0)}% • Tech: {(weights.technical_precision * 100).toFixed(0)}%
                  </span>
                  {showRubricPanel ? <ChevronUp className="w-4 h-4 text-neutral-500 flex-shrink-0" /> : <ChevronDown className="w-4 h-4 text-neutral-500 flex-shrink-0" />}
                </div>
              </button>

              {showRubricPanel && (
                <div className="p-5 pt-2 border-t border-neutral-100 space-y-4 bg-neutral-50/50">
                  <p className="text-xs text-neutral-500">
                    Dynamically steer the Content Strategist grading rubric and revision thresholds. These weights guide the writer and critique loop.
                  </p>

                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                    {/* Hook Tension */}
                    <div className="bg-white p-3.5 rounded-lg border border-neutral-200 space-y-1.5">
                      <div className="flex items-center justify-between text-xs">
                        <span className="font-bold text-neutral-800">Hook Tension</span>
                        <span className="font-mono text-xs font-bold text-neutral-600">
                          {weights.hook_tension.toFixed(2)} ({(weights.hook_tension * 100).toFixed(0)}%)
                        </span>
                      </div>
                      <input
                        type="range"
                        min="0"
                        max="1"
                        step="0.05"
                        value={weights.hook_tension}
                        onChange={(e) =>
                          setWeights((w) => ({ ...w, hook_tension: parseFloat(e.target.value) || 0 }))
                        }
                        className="w-full accent-[#C2C944] cursor-pointer"
                      />
                      <span className="text-[11px] text-neutral-400 block">
                        Strength of the opening 3 seconds
                      </span>
                    </div>

                    {/* Info Density */}
                    <div className="bg-white p-3.5 rounded-lg border border-neutral-200 space-y-1.5">
                      <div className="flex items-center justify-between text-xs">
                        <span className="font-bold text-neutral-800">Info Density</span>
                        <span className="font-mono text-xs font-bold text-neutral-600">
                          {weights.info_density.toFixed(2)} ({(weights.info_density * 100).toFixed(0)}%)
                        </span>
                      </div>
                      <input
                        type="range"
                        min="0"
                        max="1"
                        step="0.05"
                        value={weights.info_density}
                        onChange={(e) =>
                          setWeights((w) => ({ ...w, info_density: parseFloat(e.target.value) || 0 }))
                        }
                        className="w-full accent-[#C2C944] cursor-pointer"
                      />
                      <span className="text-[11px] text-neutral-400 block">
                        Facts and insights per second
                      </span>
                    </div>

                    {/* Value Delta */}
                    <div className="bg-white p-3.5 rounded-lg border border-neutral-200 space-y-1.5">
                      <div className="flex items-center justify-between text-xs">
                        <span className="font-bold text-neutral-800">Value Delta</span>
                        <span className="font-mono text-xs font-bold text-neutral-600">
                          {weights.value_delta.toFixed(2)} ({(weights.value_delta * 100).toFixed(0)}%)
                        </span>
                      </div>
                      <input
                        type="range"
                        min="0"
                        max="1"
                        step="0.05"
                        value={weights.value_delta}
                        onChange={(e) =>
                          setWeights((w) => ({ ...w, value_delta: parseFloat(e.target.value) || 0 }))
                        }
                        className="w-full accent-[#C2C944] cursor-pointer"
                      />
                      <span className="text-[11px] text-neutral-400 block">
                        Actionable takeaway for the viewer
                      </span>
                    </div>

                    {/* Technical Precision */}
                    <div className="bg-white p-3.5 rounded-lg border border-neutral-200 space-y-1.5">
                      <div className="flex items-center justify-between text-xs">
                        <span className="font-bold text-neutral-800">Technical Precision</span>
                        <span className="font-mono text-xs font-bold text-neutral-600">
                          {weights.technical_precision.toFixed(2)} ({(weights.technical_precision * 100).toFixed(0)}%)
                        </span>
                      </div>
                      <input
                        type="range"
                        min="0"
                        max="1"
                        step="0.05"
                        value={weights.technical_precision}
                        onChange={(e) =>
                          setWeights((w) => ({ ...w, technical_precision: parseFloat(e.target.value) || 0 }))
                        }
                        className="w-full accent-[#C2C944] cursor-pointer"
                      />
                      <span className="text-[11px] text-neutral-400 block">
                        Accuracy of claims and numbers
                      </span>
                    </div>
                  </div>

                  <div className="flex items-center justify-between pt-2">
                    <button
                      type="button"
                      data-testid="rubric-reset-btn"
                      onClick={() => setWeights(defaultWeights)}
                      className="text-xs text-neutral-600 hover:text-neutral-900 underline font-medium cursor-pointer"
                    >
                      Reset to {isGaming ? "Gaming & Esports Defaults (0.35 / 0.25 / 0.20 / 0.20)" : "AI Engineering Defaults (0.30 / 0.25 / 0.25 / 0.20)"}
                    </button>

                    <button
                      type="button"
                      onClick={handleInitialGenerate}
                      disabled={generating || refining}
                      className="px-4 py-1.5 bg-neutral-900 hover:bg-neutral-800 text-white text-xs font-semibold rounded-lg shadow-sm transition cursor-pointer disabled:opacity-50"
                    >
                      {scriptBody.trim() ? "Regenerate with Rubric" : "Generate with Rubric"}
                    </button>
                  </div>
                </div>
              )}
            </div>

            {/* Strategist Quantitative Audit Card */}
            {critique && (
              <div className="bg-white rounded-xl p-6 border border-neutral-200 shadow-sm space-y-4">
                <div className="flex flex-col sm:flex-row sm:items-center justify-between pb-3 border-b border-neutral-100 gap-2">
                  <div className="flex items-center space-x-2">
                    <ShieldCheck className="w-5 h-5 text-lime-600" />
                    <div>
                      <h3 className="text-sm font-bold uppercase tracking-wider text-neutral-900">
                        Strategist Quantitative Audit
                      </h3>
                      <p className="text-xs text-neutral-500">
                        Graded by Content Strategist against active evaluation weights
                      </p>
                    </div>
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    {critique.publish_confidence !== undefined && (
                      <span
                        className={`text-xs font-bold px-3 py-1 rounded-full border ${
                          critique.publish_confidence >= 0.85
                            ? "bg-emerald-50 text-emerald-700 border-emerald-200"
                            : critique.publish_confidence >= 0.50
                            ? "bg-amber-50 text-amber-700 border-amber-200"
                            : "bg-red-50 text-red-700 border-red-200"
                        }`}
                        title={`Deterministic publish confidence: ${(critique.publish_confidence * 100).toFixed(1)}%`}
                      >
                        Confidence: {(critique.publish_confidence * 100).toFixed(0)}%
                      </span>
                    )}

                    <span
                      className={`text-xs font-bold px-3 py-1 rounded-full border ${
                        critique.approved
                          ? "bg-green-50 text-green-700 border-green-200"
                          : "bg-amber-50 text-amber-700 border-amber-200"
                      }`}
                    >
                      {critique.approved ? (isGaming ? "Approved" : "Passed AI review") : "Needs Revision"}
                    </span>

                    <span className="text-xs font-semibold bg-neutral-100 text-neutral-700 px-2.5 py-1 rounded-md border border-neutral-200 font-mono">
                      {critique.penalty_total && critique.penalty_total > 0
                        ? `Effective: ${(critique.effective_score ?? (critique.weighted_score - critique.penalty_total)).toFixed(1)} / 10.0 (Raw: ${critique.weighted_score.toFixed(1)})`
                        : `Score: ${critique.weighted_score.toFixed(1)} / 10.0`}
                    </span>
                  </div>
                </div>

                {/* Gaming Faithfulness Badges (inside Strategist Quantitative Audit card) */}
                {(isGaming ||
                  critique.unverified_numbers !== undefined ||
                  critique.clip_cue_coverage !== undefined) && (
                  <div className="flex flex-wrap items-center gap-2 pt-1 pb-1 border-b border-neutral-100">
                    {/* Numbers Verified Badge */}
                    {critique.numeric_delta_verified !== false ? (
                      <span
                        data-testid="gaming-numbers-verified-badge"
                        className="text-xs font-bold px-2.5 py-0.5 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200 flex items-center space-x-1"
                      >
                        <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600" />
                        <span>{isGaming ? "Numbers Verified" : "Numbers match source"}</span>
                      </span>
                    ) : (
                      <span
                        data-testid="gaming-numbers-unverified-badge"
                        className="text-xs font-bold px-2.5 py-0.5 rounded-full bg-red-50 text-red-700 border border-red-200 flex items-center space-x-1"
                      >
                        <AlertTriangle className="w-3.5 h-3.5 text-red-600" />
                        <span>
                          Unverified:{" "}
                          {critique.unverified_numbers && critique.unverified_numbers.length > 0
                            ? critique.unverified_numbers.join(", ")
                            : "Flagged"}
                        </span>
                      </span>
                    )}

                    {/* Education fact-check badge from the independent Verifier */}
                    {!isGaming && (() => {
                      const failing = critique.failing_sections || [];
                      const unchecked =
                        (critique.sentiment_summary || "").startsWith("Strategist evaluation unavailable") ||
                        failing.some((f) => f.issue.startsWith("Not fact-checked"));
                      const flagged = failing.filter((f) => f.issue.startsWith("Fact check:")).length;
                      const tone = unchecked
                        ? "bg-neutral-100 text-neutral-700 border-neutral-300"
                        : flagged
                          ? "bg-red-50 text-red-700 border-red-200"
                          : "bg-emerald-50 text-emerald-700 border-emerald-200";
                      return (
                        <span className={`text-xs font-bold px-2.5 py-0.5 rounded-full border ${tone}`}>
                          {unchecked
                            ? "Not fact-checked"
                            : flagged
                              ? `${flagged} claim${flagged > 1 ? "s" : ""} need fixing`
                              : "Facts match source"}
                        </span>
                      );
                    })()}

                    {/* Clip Cue Coverage Badge */}
                    {isGaming && critique.clip_cue_coverage !== undefined && (
                      <span
                        data-testid="gaming-clip-coverage-badge"
                        className={`text-xs font-bold px-2.5 py-0.5 rounded-full border ${
                          critique.clip_cue_coverage >= 0.85
                            ? "bg-emerald-50 text-emerald-700 border-emerald-200"
                            : "bg-red-50 text-red-700 border-red-200"
                        }`}
                      >
                        Clip Cue Coverage: {Math.round(critique.clip_cue_coverage * 100)}%
                      </span>
                    )}
                  </div>
                )}

                {/* Revision & Loss status row */}
                <div className="flex flex-wrap items-center justify-between text-xs text-neutral-600 gap-2">
                  <span className="font-medium">
                    {!isGaming && !critique.approved
                      ? `Not passed after ${revisionCount} revision${revisionCount === 1 ? "" : "s"}`
                      : revisionCount === 0
                        ? "Approved on initial pass (0 revisions)"
                        : `Approved after ${revisionCount} targeted revision cycle${revisionCount > 1 ? "s" : ""}`}
                  </span>
                  <div className="flex items-center space-x-3">
                    {isGaming && critique.total_loss !== undefined && (
                      <span className="bg-neutral-100 px-2 py-0.5 rounded border border-neutral-200 font-mono text-[11px] text-neutral-600">
                        Loss: {critique.total_loss.toFixed(2)}
                      </span>
                    )}
                    <span className="text-neutral-400">
                      Threshold: {critique.approval_threshold.toFixed(1)} / 10.0
                    </span>
                  </div>
                </div>

                {/* Penalty deduction breakdown if any */}
                {critique.penalty_total && critique.penalty_total > 0 ? (
                  <div className="flex flex-wrap items-center gap-2 text-xs bg-red-50/70 p-2.5 rounded-lg border border-red-200 text-red-800">
                    <span className="font-bold">Deterministic Deductions (-{critique.penalty_total.toFixed(2)}):</span>
                    {critique.penalty_breakdown?.cliche_penalty ? (
                      <span className="bg-red-100 px-2 py-0.5 rounded text-[11px] font-mono">
                        Cliché: -{critique.penalty_breakdown.cliche_penalty.toFixed(2)}
                      </span>
                    ) : null}
                    {critique.penalty_breakdown?.pacing_penalty ? (
                      <span className="bg-red-100 px-2 py-0.5 rounded text-[11px] font-mono">
                        Pacing: -{critique.penalty_breakdown.pacing_penalty.toFixed(2)}
                      </span>
                    ) : null}
                    {critique.penalty_breakdown?.ungrounded_penalty ? (
                      <span className="bg-red-100 px-2 py-0.5 rounded text-[11px] font-mono">
                        Ungrounded: -{critique.penalty_breakdown.ungrounded_penalty.toFixed(2)}
                      </span>
                    ) : null}
                  </div>
                ) : null}

                {/* 4 Dimension Score Bars */}
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
                  {/* Hook Tension */}
                  <div className="p-3 bg-neutral-50 rounded-lg border border-neutral-100 space-y-1.5">
                    <div className="flex justify-between font-semibold">
                      <span className="text-neutral-700">Hook Tension</span>
                      <span className="font-mono text-neutral-900">{critique.hook_tension_score.toFixed(1)}/10</span>
                    </div>
                    <div className="w-full bg-neutral-200 h-2 rounded-full overflow-hidden">
                      <div
                        className="bg-lime-500 h-2 rounded-full"
                        style={{ width: `${Math.min(critique.hook_tension_score * 10, 100)}%` }}
                      />
                    </div>
                  </div>

                  {/* Info Density */}
                  <div className="p-3 bg-neutral-50 rounded-lg border border-neutral-100 space-y-1.5">
                    <div className="flex justify-between font-semibold">
                      <span className="text-neutral-700">Info Density</span>
                      <span className="font-mono text-neutral-900">{critique.info_density_score.toFixed(1)}/10</span>
                    </div>
                    <div className="w-full bg-neutral-200 h-2 rounded-full overflow-hidden">
                      <div
                        className="bg-lime-500 h-2 rounded-full"
                        style={{ width: `${Math.min(critique.info_density_score * 10, 100)}%` }}
                      />
                    </div>
                  </div>

                  {/* Value Delta */}
                  <div className="p-3 bg-neutral-50 rounded-lg border border-neutral-100 space-y-1.5">
                    <div className="flex justify-between font-semibold">
                      <span className="text-neutral-700">Value Delta</span>
                      <span className="font-mono text-neutral-900">{critique.value_delta_score.toFixed(1)}/10</span>
                    </div>
                    <div className="w-full bg-neutral-200 h-2 rounded-full overflow-hidden">
                      <div
                        className="bg-lime-500 h-2 rounded-full"
                        style={{ width: `${Math.min(critique.value_delta_score * 10, 100)}%` }}
                      />
                    </div>
                  </div>

                  {/* Technical Precision */}
                  <div className="p-3 bg-neutral-50 rounded-lg border border-neutral-100 space-y-1.5">
                    <div className="flex justify-between font-semibold">
                      <span className="text-neutral-700">Technical Precision</span>
                      <span className="font-mono text-neutral-900">{critique.technical_precision_score.toFixed(1)}/10</span>
                    </div>
                    <div className="w-full bg-neutral-200 h-2 rounded-full overflow-hidden">
                      <div
                        className="bg-lime-500 h-2 rounded-full"
                        style={{ width: `${Math.min(critique.technical_precision_score * 10, 100)}%` }}
                      />
                    </div>
                  </div>
                </div>

                {critique.sentiment_summary && (
                  <p className="text-xs text-neutral-600 italic border-l-2 border-lime-400 pl-2 py-0.5">
                    &ldquo;{critique.sentiment_summary}&rdquo;
                  </p>
                )}

                {/* Failing Sections if Any */}
                {critique.failing_sections && critique.failing_sections.length > 0 && (
                  <div className="p-3 bg-amber-50 border border-amber-200 rounded-lg text-xs text-amber-900 space-y-1.5">
                    <span className="font-bold block">Failing Sections Feedback:</span>
                    {critique.failing_sections.map((item, idx) => (
                      <div key={idx} className="flex items-start space-x-1.5">
                        <span className="uppercase font-mono text-[10px] bg-amber-200 px-1.5 py-0.5 rounded font-bold">
                          {item.section}
                        </span>
                        <span>
                          <strong>Issue:</strong> {item.issue} &rarr; <strong>Fix:</strong> {item.concrete_fix}
                        </span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}

            {/* AI Refinement Bar */}
            <div className="bg-white rounded-xl p-4 border border-neutral-200 shadow-sm">
              <form onSubmit={handleRefineWithAi} className="flex flex-col sm:flex-row gap-3">
                <div className="relative flex-1">
                  <Sliders className="w-4 h-4 text-neutral-400 absolute left-3.5 top-3" />
                  <input
                    type="text"
                    disabled={isBudgetCapped}
                    placeholder={
                      isBudgetCapped
                        ? aiDisabledPlaceholder
                        : "Refine with AI: e.g. 'Make the hook punchier', 'Shorten to 35s', or 'Focus on memory saving'..."
                    }
                    value={refinePrompt}
                    onChange={(e) => setRefinePrompt(e.target.value)}
                    className="w-full pl-10 pr-4 py-2 text-sm bg-neutral-50 border border-neutral-200 rounded-lg focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#C2C944] disabled:opacity-50"
                  />
                </div>

                <button
                  type="submit"
                  disabled={refining || !refinePrompt.trim() || isBudgetCapped}
                  className="px-5 py-2 bg-[#C2C944] hover:bg-[#B5BC38] text-[#1A1A1A] font-semibold text-xs rounded-lg shadow-sm transition disabled:bg-neutral-200 disabled:text-neutral-500 disabled:shadow-none flex items-center justify-center space-x-1.5 cursor-pointer flex-shrink-0"
                >
                  <Send className={`w-3.5 h-3.5 ${refining ? "animate-spin" : ""}`} />
                  <span>{refining ? "Refining..." : "Refine with AI"}</span>
                </button>
              </form>
            </div>

            {/* Verified Evidence Source Pills */}
            {evidenceSources.length > 0 && (
              <div className="bg-white rounded-xl p-4 border border-neutral-200 shadow-sm">
                <div className="flex items-center justify-between mb-2">
                  <span className="text-xs font-bold text-neutral-700 uppercase tracking-wide flex items-center space-x-1.5">
                    <BookOpen className="w-3.5 h-3.5 text-neutral-500" />
                    <span>Verified Source Material ({evidenceSources.length} items)</span>
                  </span>
                  <span className="text-[11px] text-neutral-400">
                    Click any source pill to verify claims in 2s
                  </span>
                </div>

                <div className="flex flex-wrap gap-2">
                  {evidenceSources.map((source) => {
                    const isExpanded = expandedSourceId === source.evidence_id;
                    return (
                      <div key={source.evidence_id} className="inline-block">
                        <button
                          type="button"
                          onClick={() =>
                            setExpandedSourceId(isExpanded ? null : source.evidence_id)
                          }
                          className={`px-2.5 py-1 rounded-lg text-xs font-medium border flex items-center space-x-1.5 transition cursor-pointer ${
                            isExpanded
                              ? "bg-neutral-900 text-white border-neutral-900 shadow-sm"
                              : "bg-neutral-50 hover:bg-neutral-100 text-neutral-800 border-neutral-200"
                          }`}
                        >
                          <span className="font-mono text-[10px] bg-neutral-200 text-neutral-800 px-1 py-0.5 rounded">
                            [{source.evidence_id}]
                          </span>
                          <span className="max-w-[200px] truncate">
                            {source.title || source.angle_tag}
                          </span>
                          {source.url && <ExternalLink className="w-3 h-3 opacity-60 ml-0.5" />}
                        </button>
                      </div>
                    );
                  })}
                </div>

                {/* Expanded Source Details Card */}
                {expandedSourceId && (
                  <div className="mt-3 p-3.5 bg-neutral-50 border border-neutral-200 rounded-lg text-xs text-neutral-800 space-y-1.5">
                    {(() => {
                      const active = evidenceSources.find(
                        (s) => s.evidence_id === expandedSourceId
                      );
                      if (!active) return null;
                      return (
                        <>
                          <div className="flex items-center justify-between">
                            <span className="font-bold text-neutral-900">
                              [{active.evidence_id}] {active.title || "Research Evidence Excerpt"}
                            </span>
                            <span className="text-[10px] uppercase font-bold text-neutral-500 bg-neutral-200 px-2 py-0.5 rounded">
                              {active.angle_tag}
                            </span>
                          </div>
                          <p className="text-neutral-700 italic border-l-2 border-neutral-300 pl-2 py-0.5">
                            &ldquo;{active.snippet}&rdquo;
                          </p>
                          {active.url && (
                            <div className="pt-1">
                              <a
                                href={active.url}
                                target="_blank"
                                rel="noopener noreferrer"
                                className="text-blue-600 hover:text-blue-800 underline font-semibold flex items-center space-x-1"
                              >
                                <span>Verify Original Paper / Canonical Link</span>
                                <ExternalLink className="w-3 h-3" />
                              </a>
                            </div>
                          )}
                        </>
                      );
                    })()}
                  </div>
                )}
              </div>
            )}

            {/* Editable Field 1: Visual Hook Overlay */}
            <div className="bg-neutral-900 text-white rounded-xl p-5 shadow-sm">
              <div className="flex items-center justify-between mb-2">
                <span className="text-[11px] font-bold tracking-widest uppercase text-lime-400 flex items-center space-x-1.5">
                  <Eye className="w-3.5 h-3.5" />
                  <span>Opening Visual Text Overlay (0-3s Hook)</span>
                </span>
                <span className="text-[10px] text-neutral-400 uppercase tracking-wider">
                  Editable
                </span>
              </div>
              <input
                type="text"
                value={visualHook}
                onChange={(e) => {
                  pushSnapshot();
                  setVisualHook(e.target.value);
                }}
                placeholder="Short 3-5 word screen prompt..."
                className="w-full bg-neutral-800 text-yellow-300 font-bold text-lg md:text-xl px-3 py-2 rounded-lg border border-neutral-700 focus:outline-none focus:border-yellow-400"
              />
            </div>

            {/* Editable Field 2: Spoken Hook */}
            <div className="bg-white rounded-xl p-5 border border-neutral-200 shadow-sm">
              <div className="flex items-center justify-between mb-2">
                <span className="text-xs font-bold text-neutral-600 uppercase tracking-wide flex items-center space-x-1.5">
                  <Edit3 className="w-3.5 h-3.5 text-neutral-500" />
                  <span>Opening Spoken Hook (Pain Point & Contrarian Reality)</span>
                </span>
                <span className="text-xs text-neutral-400">
                  {spokenHook.split(/\s+/).filter(Boolean).length} words
                </span>
              </div>
              <textarea
                rows={2}
                placeholder="Write or generate your opening 0-3s spoken hook..."
                value={spokenHook}
                onChange={(e) => {
                  pushSnapshot();
                  setSpokenHook(e.target.value);
                }}
                className="w-full text-base font-medium text-neutral-900 p-3 bg-neutral-50 border border-neutral-200 rounded-lg focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#C2C944]"
              />

              {/* Track-Aware Quick Hook Rewrite Chips */}
              <div className="flex flex-wrap items-center gap-2 mt-3 pt-3 border-t border-neutral-100">
                <span className="text-[11px] font-bold text-neutral-500 uppercase tracking-wider flex items-center space-x-1">
                  <Sparkles className="w-3.5 h-3.5 text-[#C2C944]" />
                  <span>Quick Hook Angle:</span>
                </span>
                {hookChips.map((chip) => (
                  <button
                    key={chip.id}
                    type="button"
                    data-testid={`hook-chip-${chip.id}`}
                    disabled={refining || isBudgetCapped}
                    onClick={() => handleQuickHookRewrite(chip.label, chip.instruction)}
                    className="px-2.5 py-1 bg-neutral-100 hover:bg-neutral-200 text-neutral-800 text-xs font-semibold rounded-full border border-neutral-300 transition flex items-center space-x-1 cursor-pointer disabled:opacity-50"
                  >
                    <span>{chip.label}</span>
                  </button>
                ))}
              </div>
            </div>

            {/* Editable Field 3: Main Script Body */}
            <div className="bg-white rounded-xl p-5 border border-neutral-200 shadow-sm">
              <div className="flex items-center justify-between mb-2">
                <span className="text-xs font-bold text-neutral-600 uppercase tracking-wide flex items-center space-x-1.5">
                  <Edit3 className="w-3.5 h-3.5 text-neutral-500" />
                  <span>Main Spoken Script (Front-Loaded Concept Breakdown)</span>
                </span>
                <span className="text-xs text-neutral-500 font-medium">
                  {durationLabel}
                </span>
              </div>
              <textarea
                rows={7}
                placeholder="Write or generate the main spoken script body (aim for 80-130 words for a 35-55s video)..."
                value={scriptBody}
                onChange={(e) => {
                  pushSnapshot();
                  setScriptBody(e.target.value);
                }}
                className="w-full text-sm md:text-base leading-relaxed text-neutral-800 p-3 bg-neutral-50 border border-neutral-200 rounded-lg focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#C2C944]"
              />
            </div>

            {/* Editable Field 4: Video-Native Call To Action */}
            <div className="bg-white rounded-xl p-5 border border-neutral-200 shadow-sm">
              <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
                <span className="text-xs font-bold text-neutral-600 uppercase tracking-wide">
                  Ending Call to Action (CTA)
                </span>
                <span className="text-xs font-semibold text-green-700 bg-green-50 px-2.5 py-0.5 rounded-full">
                  Video-Native CTA (No swipe prompts)
                </span>
              </div>
              <input
                type="text"
                placeholder="e.g. Save this breakdown or drop a comment with your take."
                value={callToAction}
                onChange={(e) => {
                  pushSnapshot();
                  setCallToAction(e.target.value);
                }}
                className="w-full text-sm font-semibold text-neutral-900 p-3 bg-neutral-50 border border-neutral-200 rounded-lg focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#C2C944]"
              />
            </div>

            {/* Script Quality & Plain-Language Quality Checks Card */}
            <div className="bg-white rounded-xl p-6 border border-neutral-200 shadow-sm">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between pb-4 mb-4 border-b border-neutral-100 gap-3">
                <div>
                  <h3 className="text-sm font-bold uppercase tracking-wider text-neutral-800 flex items-center space-x-1.5">
                    <ShieldCheck className="w-4 h-4 text-lime-600" />
                    <span>Script Quality & Grounding Checks</span>
                  </h3>
                  <p className="text-xs text-neutral-500 mt-0.5">
                    {isGaming
                      ? "Deterministic zero-token validation: duration, rhythm, cliché rejection, and citation verification."
                      : "Instant checks: length, pacing, clichés, and citations."}
                  </p>
                </div>

                <button
                  type="button"
                  onClick={handleRunLlmFactCheck}
                  disabled={llmAuditing || isBudgetCapped}
                  className="inline-flex items-center space-x-1.5 px-3.5 py-1.5 bg-neutral-100 hover:bg-neutral-200 text-neutral-800 text-xs font-semibold rounded-lg transition disabled:opacity-50 cursor-pointer"
                >
                  <Bot className={`w-3.5 h-3.5 ${llmAuditing ? "animate-spin" : ""}`} />
                  <span>{llmAuditing ? "Auditing Faithfulness..." : "Fact-Check with AI"}</span>
                </button>
              </div>

              {evaluating ? (
                <div className="text-xs text-neutral-500 py-2 flex items-center space-x-2">
                  <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                  <span>Updating quality metrics...</span>
                </div>
              ) : (
                <div className="space-y-4">
                  {/* Plain Language Status Badges */}
                  <div className="grid grid-cols-2 md:grid-cols-4 gap-3 text-xs">
                    <div className="bg-neutral-50 p-3 rounded-lg border border-neutral-100">
                      <span className="text-[11px] font-bold text-neutral-500 uppercase tracking-wider block">
                        Pacing & Timing
                      </span>
                      <span className="text-sm font-bold text-neutral-900 block mt-1">
                        {eduEmpty ? "No script yet" : `~${estimatedSeconds}s (${pacingStatus})`}
                      </span>
                    </div>

                    <div className="bg-neutral-50 p-3 rounded-lg border border-neutral-100">
                      <span className="text-[11px] font-bold text-neutral-500 uppercase tracking-wider block">
                        Total Words
                      </span>
                      <span className="text-sm font-bold text-neutral-900 block mt-1">
                        {totalWords} words
                      </span>
                    </div>

                    <div className="bg-neutral-50 p-3 rounded-lg border border-neutral-100">
                      <span className="text-[11px] font-bold text-neutral-500 uppercase tracking-wider block">
                        AI Cliché Check
                      </span>
                      <span
                        className={`text-sm font-bold block mt-1 ${
                          eduEmpty ? "text-neutral-500" : clicheList.length > 0 ? "text-amber-600" : "text-green-700"
                        }`}
                      >
                        {eduEmpty ? "Not checked" : clicheList.length > 0 ? "Clichés Flagged" : "None Detected"}
                      </span>
                    </div>

                    <div className="bg-neutral-50 p-3 rounded-lg border border-neutral-100">
                      <span className="text-[11px] font-bold text-neutral-500 uppercase tracking-wider block">
                        Source Citations
                      </span>
                      <span
                        className={`text-sm font-bold block mt-1 ${
                          eduEmpty ? "text-neutral-500" : invalidCits.length > 0 ? "text-red-600" : "text-green-700"
                        }`}
                      >
                        {eduEmpty ? "Not checked" : invalidCits.length > 0 ? "Unverified" : "Verified"}
                      </span>
                    </div>
                  </div>

                  {/* Warning / Confirmation Alerts */}
                  {clicheList.length > 0 && (
                    <div className="p-3 bg-amber-50 border border-amber-200 rounded-lg flex items-start space-x-2 text-xs text-amber-900">
                      <AlertTriangle className="w-4 h-4 text-amber-600 flex-shrink-0 mt-0.5" />
                      <div>
                        <span className="font-bold">AI Clichés Flagged: </span>
                        <span>
                          Found hype phrases: <strong>{clicheList.join(", ")}</strong>. Simplify or replace with direct practitioner language.
                        </span>
                      </div>
                    </div>
                  )}

                  {invalidCits.length > 0 && (
                    <div className="p-3 bg-red-50 border border-red-200 rounded-lg flex items-start space-x-2 text-xs text-red-900">
                      <AlertTriangle className="w-4 h-4 text-red-600 flex-shrink-0 mt-0.5" />
                      <div>
                        <span className="font-bold">Citation Warning: </span>
                        <span>
                          Unverified citation tags: <strong>{invalidCits.join(", ")}</strong> not present in research bundle.
                        </span>
                      </div>
                    </div>
                  )}

                  {clicheList.length === 0 && invalidCits.length === 0 && !usedFallback && critique?.approved && (
                    <div className="p-2.5 bg-green-50 border border-green-200 rounded-lg flex items-center space-x-2 text-xs text-green-900">
                      <CheckCircle2 className="w-4 h-4 text-green-600 flex-shrink-0" />
                      <span className="font-semibold">
                        Ready for production: Video-native format, 0 AI clichés, and verified evidence grounding.
                      </span>
                    </div>
                  )}

                  {/* AI Faithfulness Display if Audited */}
                  {evaluation?.llm_faithfulness_score !== null &&
                    evaluation?.llm_faithfulness_score !== undefined && (
                      <div className="bg-neutral-50 p-3 rounded-lg border border-neutral-100 flex items-center justify-between text-xs">
                        <span className="font-bold text-neutral-700">
                          Deep AI Faithfulness Audit:
                        </span>
                        <span className="font-semibold text-purple-700 bg-purple-50 px-3 py-0.5 rounded-full border border-purple-200">
                          {(evaluation.llm_faithfulness_score * 100).toFixed(0)}% grounded in research
                        </span>
                      </div>
                    )}
                </div>
              )}
            </div>

            {/* Multimodal Director Storyboard Timeline */}
            {storyboard && storyboard.cues && storyboard.cues.length > 0 && (
              <div className="bg-white rounded-xl p-6 border border-neutral-200 shadow-sm space-y-4">
                <div className="flex flex-col sm:flex-row sm:items-center justify-between pb-3 border-b border-neutral-100 gap-2">
                  <div className="flex items-center space-x-2">
                    <Film className="w-5 h-5 text-indigo-600" />
                    <div>
                      <h3 className="text-sm font-bold uppercase tracking-wider text-neutral-900">
                        {isGaming ? "Multimodal Director Storyboard" : "Shot plan"}
                      </h3>
                      <p className="text-xs text-neutral-500">
                        Beat-by-beat visual direction paired to approved spoken script
                      </p>
                    </div>
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-xs font-semibold bg-indigo-50 text-indigo-700 px-3 py-1 rounded-full border border-indigo-200 font-mono">
                      Total: ~{storyboard.total_duration_seconds.toFixed(1)}s ({storyboard.cues.length} Cues)
                    </span>

                    {/* Export Action Bar (Available for Both Tracks when Storyboard Exists) */}
                    <button
                      type="button"
                      data-testid="export-shot-sheet-btn"
                      disabled={exportingFormat !== null}
                      onClick={() => handleExportAsset("shot_sheet_md")}
                      className="inline-flex items-center space-x-1.5 px-3 py-1 bg-neutral-900 hover:bg-neutral-800 text-white text-xs font-semibold rounded-lg shadow-sm transition disabled:opacity-50 cursor-pointer"
                    >
                      <Download className="w-3.5 h-3.5" />
                      <span>{exportingFormat === "shot_sheet_md" ? "Exporting..." : "Download Shot Sheet (.md)"}</span>
                    </button>

                    <button
                      type="button"
                      data-testid="export-edl-json-btn"
                      disabled={exportingFormat !== null}
                      onClick={() => handleExportAsset("edl_json")}
                      className="inline-flex items-center space-x-1.5 px-3 py-1 bg-neutral-100 hover:bg-neutral-200 text-neutral-800 text-xs font-semibold rounded-lg border border-neutral-300 transition disabled:opacity-50 cursor-pointer"
                    >
                      <Download className="w-3.5 h-3.5" />
                      <span>{exportingFormat === "edl_json" ? "Exporting..." : "Download Edit JSON (.json)"}</span>
                    </button>
                  </div>
                </div>

                {exportError && (
                  <div className="p-3 bg-red-50 border border-red-200 rounded-lg text-xs text-red-800 flex items-center justify-between">
                    <span>Export notice: {exportError}</span>
                    <button onClick={() => setExportError(null)} className="font-bold underline ml-2 cursor-pointer">Dismiss</button>
                  </div>
                )}

                {/* Opening Visual Hook Banner */}
                {storyboard.opening_visual_hook && (
                  <div className="p-3.5 bg-neutral-900 text-white rounded-lg text-xs space-y-1">
                    <span className="text-[10px] uppercase font-bold text-lime-400 tracking-wider flex items-center space-x-1">
                      <Eye className="w-3 h-3" />
                      <span>Opening Visual Direction (0-3s)</span>
                    </span>
                    <p className="text-neutral-200 font-medium">
                      {storyboard.opening_visual_hook}
                    </p>
                  </div>
                )}

                {/* Timeline Cue Cards */}
                <div className="space-y-3">
                  {storyboard.cues.map((cue, idx) => {
                    const visualTypeColor: Record<string, string> = {
                      terminal_output: "bg-emerald-50 text-emerald-800 border-emerald-200",
                      code_diff: "bg-blue-50 text-blue-800 border-blue-200",
                      diagram: "bg-purple-50 text-purple-800 border-purple-200",
                      architecture_flow: "bg-indigo-50 text-indigo-800 border-indigo-200",
                      benchmark_chart: "bg-amber-50 text-amber-800 border-amber-200",
                      text_overlay: "bg-yellow-50 text-yellow-900 border-yellow-200",
                      talking_head_callout: "bg-pink-50 text-pink-800 border-pink-200",
                    };
                    const badgeClass =
                      visualTypeColor[cue.visual_type] ||
                      "bg-neutral-100 text-neutral-800 border-neutral-200";

                    return (
                      <div
                        key={idx}
                        className="p-3.5 bg-neutral-50 rounded-lg border border-neutral-200 text-xs space-y-2 hover:bg-neutral-50/80 transition"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div className="flex items-center space-x-2">
                            <span className="font-mono text-xs font-bold text-neutral-600 bg-white px-2 py-0.5 rounded border border-neutral-200">
                              Beat #{cue.beat_index}
                            </span>
                            <span className="font-mono text-xs text-neutral-500">
                              {cue.start_second.toFixed(1)}s &ndash; {cue.end_second.toFixed(1)}s
                            </span>
                          </div>

                          <div className="flex flex-wrap items-center gap-1.5">
                            <span className={`text-[10px] font-bold uppercase px-2.5 py-0.5 rounded border ${badgeClass}`}>
                              {cue.visual_type.replace("_", " ")}
                            </span>

                            {/* Pacing Cue Pill (when != 'normal') */}
                            {cue.pacing_cue && cue.pacing_cue !== "normal" && (
                              <span
                                data-testid={`beat-${cue.beat_index}-pacing-cue`}
                                className="text-[10px] font-bold uppercase px-2 py-0.5 rounded bg-rose-50 text-rose-700 border border-rose-200"
                              >
                                ⚡ {cue.pacing_cue.replace(/_/g, " ")}
                              </span>
                            )}

                            {/* Source Clip Ref Pill (when present) */}
                            {cue.source_clip_ref && (
                              <span
                                data-testid={`beat-${cue.beat_index}-clip-ref`}
                                className="text-[10px] font-bold font-mono px-2 py-0.5 rounded bg-sky-50 text-sky-700 border border-sky-200"
                              >
                                🎬 {cue.source_clip_ref}
                              </span>
                            )}
                          </div>
                        </div>

                        {cue.on_screen_text && (
                          <div className="text-[11px] font-semibold text-neutral-800 bg-white px-2.5 py-1 rounded border border-neutral-200 inline-block">
                            Callout: &ldquo;{cue.on_screen_text}&rdquo;
                          </div>
                        )}

                        <p className="text-neutral-800 font-medium leading-relaxed">
                          <strong className="text-neutral-900">Visual:</strong> {cue.visual_description}
                        </p>

                        <p className="text-neutral-600 italic border-l-2 border-indigo-300 pl-2">
                          &ldquo;{cue.spoken_line}&rdquo;
                        </p>
                      </div>
                    );
                  })}
                </div>
              </div>
            )}

            {/* Primary Action: 1-Click Approve & Finalize Script */}
            <div className="flex justify-end pt-4">
              <button
                type="button"
                onClick={handleApproveAndFinalize}
                disabled={finalizing || generating || refining || !scriptBody.trim()}
                className="w-full sm:w-auto px-10 py-4 bg-[#C2C944] hover:bg-[#B5BC38] text-[#1A1A1A] font-bold text-base rounded-xl shadow-lg transition flex items-center justify-center space-x-2.5 cursor-pointer disabled:bg-neutral-300 disabled:text-neutral-500 disabled:shadow-none disabled:cursor-not-allowed"
              >
                <CheckCircle2 className="w-5 h-5" />
                <span>
                  {finalizing
                    ? "Finalizing & Verifying Script..."
                    : "Approve & Finalize Script"}
                </span>
              </button>
            </div>
          </div>
        )}
      </div>

      {showInspector && (
        <>
          {/* Desktop Docked Right-Side Context & Run Inspector */}
          <div className="hidden lg:block w-[320px] flex-shrink-0 sticky top-20">
            <RunTelemetryDrawer
              runs={telemetryRuns}
              wordCount={totalWords}
              scenesCount={scenesCount}
              hasStoryboard={hasStoryboard}
              llmAudited={hasLlmAudit}
              onExport={handleExportAsset}
              onClose={() => setShowInspector(false)}
            />
          </div>

          {/* Mobile / Tablet Slide-Over Drawer */}
          <div
            className="lg:hidden fixed inset-0 z-50 flex justify-end bg-black/30"
            onClick={() => setShowInspector(false)}
          >
            <div
              className="w-80 max-w-[90vw] h-full bg-[#F7F7F7] p-3 overflow-y-auto shadow-2xl"
              onClick={(e) => e.stopPropagation()}
            >
              <RunTelemetryDrawer
                runs={telemetryRuns}
                wordCount={totalWords}
                scenesCount={scenesCount}
                hasStoryboard={hasStoryboard}
                llmAudited={hasLlmAudit}
                onExport={handleExportAsset}
                onClose={() => setShowInspector(false)}
              />
            </div>
          </div>
        </>
      )}
      </div>
    </div>
  );
}
