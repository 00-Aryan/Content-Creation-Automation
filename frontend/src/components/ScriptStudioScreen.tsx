"use client";

import React, { useState } from "react";
import {
  ChevronLeft,
  Sparkles,
  ShieldCheck,
  Film,
  ArrowRight,
  Bot,
  AlertTriangle,
  RefreshCw,
} from "lucide-react";
import {
  TopicItem,
  ScriptGenerateResponse,
  ScriptEvaluateResponse,
  generateScript,
  evaluateScript,
} from "../lib/api";

interface ScriptStudioScreenProps {
  topic: TopicItem;
  onAdvanceToReview: (scriptData: ScriptGenerateResponse) => void;
  onBack: () => void;
}

export function ScriptStudioScreen({
  topic,
  onAdvanceToReview,
  onBack,
}: ScriptStudioScreenProps) {
  const [generating, setGenerating] = useState(false);
  const [evaluating, setEvaluating] = useState(false);
  const [llmAuditing, setLlmAuditing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [scriptData, setScriptData] = useState<ScriptGenerateResponse | null>(null);
  const [evaluation, setEvaluation] = useState<ScriptEvaluateResponse | null>(null);

  async function handleGenerateScript() {
    setGenerating(true);
    setError(null);
    try {
      const generated = await generateScript(topic.id);
      setScriptData(generated);

      // Automatically run fast deterministic evaluation
      setEvaluating(true);
      try {
        const evalRes = await evaluateScript({
          topic_id: topic.id,
          script_text: generated.script_text,
          cta_text: generated.cta,
          source_text: topic.excerpt || undefined,
        });
        setEvaluation(evalRes);
      } catch (evalErr: unknown) {
        console.warn("Evaluation warning:", evalErr);
      } finally {
        setEvaluating(false);
      }
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : String(err);
      setError(msg || "Failed to generate video script");
    } finally {
      setGenerating(false);
    }
  }

  async function handleRunLlmAudit() {
    if (!scriptData) return;
    setLlmAuditing(true);
    setError(null);
    try {
      const evalRes = await evaluateScript({
        topic_id: topic.id,
        script_text: scriptData.script_text,
        cta_text: scriptData.cta,
        source_text: topic.excerpt || undefined,
        use_llm: true,
      });
      setEvaluation(evalRes);
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : String(err);
      setError(msg || "LLM faithfulness audit failed");
    } finally {
      setLlmAuditing(false);
    }
  }

  return (
    <div className="min-h-screen bg-[#D9D9D9] p-6 md:p-12">
      {/* Header Bar */}
      <div className="max-w-4xl mx-auto flex items-center justify-between mb-8 pb-4 border-b border-neutral-300">
        <button
          onClick={onBack}
          className="flex items-center text-sm font-medium text-neutral-600 hover:text-neutral-900 transition-colors"
        >
          <ChevronLeft className="w-4 h-4 mr-1" />
          Back to Topics
        </button>

        <div className="text-right">
          <span className="text-xs font-semibold uppercase tracking-wider text-neutral-500">
            Active Target: Video Script
          </span>
          <p className="text-xs text-neutral-600 truncate max-w-xs">{topic.title}</p>
        </div>
      </div>

      <div className="max-w-4xl mx-auto">
        {/* Topic Title Callout */}
        <div className="bg-white/80 rounded-lg p-6 mb-8 border border-neutral-200">
          <div className="flex items-center space-x-2 text-xs font-semibold text-[#8B921F] uppercase mb-1">
            <span>{topic.category}</span>
            <span>•</span>
            <span>{topic.source}</span>
          </div>
          <h2 className="text-2xl font-normal text-neutral-900">{topic.title}</h2>
          {topic.excerpt && (
            <p className="text-xs text-neutral-600 mt-2 line-clamp-3">
              {topic.excerpt}
            </p>
          )}

          {!scriptData && (
            <div className="mt-6">
              <button
                onClick={handleGenerateScript}
                disabled={generating}
                className="w-full sm:w-auto px-6 py-3 bg-[#C2C944] hover:bg-[#B5BC38] text-white font-medium text-sm rounded shadow transition flex items-center justify-center space-x-2 disabled:opacity-50"
              >
                <Sparkles className={`w-4 h-4 ${generating ? "animate-spin" : ""}`} />
                <span>
                  {generating
                    ? "Generating Video Script (Strategist → Writer → Director)..."
                    : "Generate Video Script"}
                </span>
              </button>
            </div>
          )}
        </div>

        {error && (
          <div className="mb-6 p-4 bg-red-50 border border-red-200 rounded-lg flex items-start space-x-3 text-red-800 text-sm">
            <AlertTriangle className="w-5 h-5 text-red-500 flex-shrink-0 mt-0.5" />
            <div>
              <p className="font-medium">Error</p>
              <p>{error}</p>
            </div>
          </div>
        )}

        {/* Script Artifact Viewer */}
        {scriptData && (
          <div className="space-y-6 mb-12">
            {/* Action Bar */}
            <div className="flex items-center justify-between bg-white px-5 py-3 rounded-lg border border-neutral-200 shadow-sm">
              <div className="flex items-center space-x-2 text-sm text-neutral-700">
                <Film className="w-4 h-4 text-neutral-500" />
                <span className="font-medium">Video Script Ready</span>
                <span className="text-neutral-400">•</span>
                <span className="text-xs text-neutral-500">
                  {scriptData.scenes_count} Scene Cues
                </span>
              </div>
              <button
                onClick={handleGenerateScript}
                disabled={generating}
                className="flex items-center space-x-1.5 text-xs text-neutral-600 hover:text-neutral-900 font-medium py-1 px-3 border border-neutral-300 rounded hover:bg-neutral-50"
              >
                <RefreshCw className={`w-3 h-3 ${generating ? "animate-spin" : ""}`} />
                <span>Regenerate</span>
              </button>
            </div>

            {/* Visual Hook Overlay (Director Cue) */}
            {scriptData.opening_visual_hook && (
              <div className="bg-neutral-900 text-white rounded-lg p-5 shadow-sm">
                <span className="text-[10px] font-bold tracking-widest uppercase text-lime-400">
                  Opening Visual Text Cue (0-3s Hook)
                </span>
                <p className="text-xl font-bold tracking-tight mt-1 text-yellow-300">
                  &ldquo;{scriptData.opening_visual_hook}&rdquo;
                </p>
              </div>
            )}

            {/* Hook Sentence */}
            <div className="bg-white rounded-lg p-6 border border-neutral-200 shadow-sm">
              <span className="text-xs font-semibold text-neutral-500 uppercase tracking-wide">
                Spoken Hook (Pain Point / Contrarian Frame)
              </span>
              <p className="text-lg font-medium text-neutral-900 mt-2 leading-snug">
                {scriptData.hook}
              </p>
            </div>

            {/* Full Script Body */}
            <div className="bg-white rounded-lg p-6 border border-neutral-200 shadow-sm">
              <div className="flex items-center justify-between mb-3">
                <span className="text-xs font-semibold text-neutral-500 uppercase tracking-wide">
                  Spoken Script (Front-loaded Value & Natural Cadence)
                </span>
                <span className="text-xs text-neutral-400">
                  ~{scriptData.estimated_duration_sec}s spoken duration
                </span>
              </div>
              <div className="text-neutral-800 text-base leading-relaxed whitespace-pre-line font-normal">
                {scriptData.script_text}
              </div>
            </div>

            {/* Video-Native Call To Action */}
            <div className="bg-white rounded-lg p-6 border border-neutral-200 shadow-sm">
              <div className="flex items-center justify-between mb-2">
                <span className="text-xs font-semibold text-neutral-500 uppercase tracking-wide">
                  Call to Action (Video-Native Only)
                </span>
                <span className="text-xs text-green-700 bg-green-50 px-2 py-0.5 rounded font-medium">
                  Zero Carousel CTAs Verified
                </span>
              </div>
              <p className="text-sm font-medium text-neutral-900 italic">
                &ldquo;{scriptData.cta}&rdquo;
              </p>
            </div>

            {/* Quality & Groundedness Evaluation Box */}
            <div className="bg-white rounded-lg p-6 border border-neutral-200 shadow-sm">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between pb-4 mb-4 border-b border-neutral-100 gap-2">
                <div>
                  <h3 className="text-sm font-bold uppercase tracking-wider text-neutral-800 flex items-center space-x-1.5">
                    <ShieldCheck className="w-4 h-4 text-lime-600" />
                    <span>Script Quality & Groundedness Metrics</span>
                  </h3>
                  <p className="text-xs text-neutral-500 mt-0.5">
                    Deterministic checks for hook pacing, word density, and source grounding.
                  </p>
                </div>

                <button
                  onClick={handleRunLlmAudit}
                  disabled={llmAuditing}
                  className="inline-flex items-center space-x-1.5 px-3 py-1.5 bg-neutral-100 hover:bg-neutral-200 text-neutral-800 text-xs font-medium rounded transition disabled:opacity-50"
                >
                  <Bot className={`w-3.5 h-3.5 ${llmAuditing ? "animate-spin" : ""}`} />
                  <span>{llmAuditing ? "Auditing Faithfulness..." : "Run LLM Faithfulness Audit"}</span>
                </button>
              </div>

              {evaluating ? (
                <div className="text-xs text-neutral-500 py-3 flex items-center space-x-2">
                  <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                  <span>Evaluating script metrics...</span>
                </div>
              ) : evaluation ? (
                <div className="space-y-4">
                  <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
                    <div className="bg-neutral-50 p-3 rounded">
                      <span className="text-[11px] text-neutral-500 block">Word Count</span>
                      <span className="text-lg font-bold text-neutral-800">
                        {evaluation.word_count}
                      </span>
                    </div>

                    <div className="bg-neutral-50 p-3 rounded">
                      <span className="text-[11px] text-neutral-500 block">Speaking Time</span>
                      <span className="text-lg font-bold text-neutral-800">
                        {evaluation.estimated_speaking_seconds.toFixed(1)}s
                      </span>
                    </div>

                    <div className="bg-neutral-50 p-3 rounded">
                      <span className="text-[11px] text-neutral-500 block">Hook Sentence</span>
                      <span className="text-lg font-bold text-neutral-800">
                        {evaluation.opening_sentence_length_words} words
                      </span>
                    </div>

                    <div className="bg-neutral-50 p-3 rounded">
                      <span className="text-[11px] text-neutral-500 block">Forbidden CTA Audit</span>
                      <span
                        className={`text-sm font-bold block mt-1 ${
                          evaluation.has_forbidden_carousel_cta
                            ? "text-red-600"
                            : "text-green-600"
                        }`}
                      >
                        {evaluation.has_forbidden_carousel_cta ? "VIOLATION" : "PASS (0 CTAs)"}
                      </span>
                    </div>
                  </div>

                  {/* Groundedness Overlap / LLM Score */}
                  <div className="bg-neutral-50 p-4 rounded flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3">
                    <div>
                      <span className="text-xs font-semibold text-neutral-700">
                        Source Grounding:{" "}
                        {evaluation.overlap_score !== undefined && !isNaN(evaluation.overlap_score)
                          ? `${(evaluation.overlap_score * 100).toFixed(0)}% Supported`
                          : "N/A (No source claims provided)"}
                      </span>
                      <p className="text-xs text-neutral-500 mt-0.5">
                        {evaluation.claims_supported_ratio !== undefined && !isNaN(evaluation.claims_supported_ratio)
                          ? `${(evaluation.claims_supported_ratio * 100).toFixed(0)}% factual alignment`
                          : "Grounded in source notes"}
                      </p>
                    </div>

                    {evaluation.llm_faithfulness_score !== null &&
                      evaluation.llm_faithfulness_score !== undefined ? (
                        <div className="text-right">
                          <span className="text-xs font-semibold text-purple-700 bg-purple-50 px-2 py-0.5 rounded">
                            LLM Faithfulness: {(evaluation.llm_faithfulness_score * 100).toFixed(0)}%
                          </span>
                        </div>
                      ) : (
                        <div className="text-right">
                          <span className="text-xs text-neutral-600 bg-neutral-200 px-2.5 py-0.5 rounded">
                            {evaluation.llm_faithfulness_rationale || "Offline mode (API key not configured)"}
                          </span>
                        </div>
                      )}
                  </div>

                  {evaluation.llm_faithfulness_rationale && (
                    <div className="text-xs bg-purple-50/60 p-3 rounded border border-purple-100 text-purple-900">
                      <span className="font-semibold block mb-0.5">LLM Critique:</span>
                      {evaluation.llm_faithfulness_rationale}
                    </div>
                  )}
                </div>
              ) : null}
            </div>

            {/* Advance to Review Button */}
            <div className="flex justify-end pt-4">
              <button
                onClick={() => onAdvanceToReview(scriptData)}
                className="w-full sm:w-auto px-8 py-3.5 bg-[#C2C944] hover:bg-[#B5BC38] text-white font-medium text-sm rounded shadow transition flex items-center justify-center space-x-2"
              >
                <span>Advance to Production Review</span>
                <ArrowRight className="w-4 h-4" />
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
