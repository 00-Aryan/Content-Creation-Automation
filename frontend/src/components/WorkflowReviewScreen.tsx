"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  ChevronLeft,
  CheckCircle2,
  XCircle,
  AlertCircle,
  Clock,
  RotateCcw,
  Shield,
  FileCheck,
} from "lucide-react";
import {
  TopicItem,
  ScriptGenerateResponse,
  WorkflowRunResponse,
  WorkflowStateResponse,
  WorkflowResumeResponse,
  runWorkflow,
  getWorkflowState,
  resumeWorkflow,
} from "../lib/api";

interface WorkflowReviewScreenProps {
  topic: TopicItem;
  scriptData: ScriptGenerateResponse;
  onReset: () => void;
  onBack: () => void;
}

export function WorkflowReviewScreen({
  topic,
  scriptData,
  onReset,
  onBack,
}: WorkflowReviewScreenProps) {
  const [threadId] = useState<string>(`topic_${topic.id}`);
  const [loading, setLoading] = useState(false);
  const [resuming, setResuming] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [workflowState, setWorkflowState] = useState<WorkflowRunResponse | WorkflowResumeResponse | null>(null);
  const [currentState, setCurrentState] = useState<WorkflowStateResponse | null>(null);

  // Revision feedback input
  const [feedback, setFeedback] = useState("");
  const [showFeedbackInput, setShowFeedbackInput] = useState(false);

  const initWorkflow = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      // Initiate Stages 3-7 LangGraph execution up to first interrupt gate
      const res = await runWorkflow(topic.id, threadId, ["short_video"]);
      setWorkflowState(res);

      const stateInfo = await getWorkflowState(threadId);
      setCurrentState(stateInfo);
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : String(err);
      setError(msg || "Failed to initiate workflow");
    } finally {
      setLoading(false);
    }
  }, [topic.id, threadId]);

  useEffect(() => {
    initWorkflow();
  }, [initWorkflow]);

  async function handleDecision(decisionPayload: Record<string, unknown>) {
    setResuming(true);
    setError(null);
    try {
      const res = await resumeWorkflow(
        threadId,
        decisionPayload,
        feedback.trim() || undefined,
        topic.id
      );
      setWorkflowState(res);
      setFeedback("");
      setShowFeedbackInput(false);

      const stateInfo = await getWorkflowState(threadId);
      setCurrentState(stateInfo);
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : String(err);
      setError(msg || "Failed to resume workflow review gate");
    } finally {
      setResuming(false);
    }
  }

  const isStage5 =
    workflowState?.interrupted &&
    (workflowState?.pending_interrupt?.gate === "stage5_approval" ||
      workflowState?.current_stage === "stage5_storyboard");

  const isStage7 =
    workflowState?.interrupted &&
    (workflowState?.pending_interrupt?.gate === "stage7_review" ||
      workflowState?.current_stage === "stage6_collected" ||
      workflowState?.current_stage === "stage7_review");

  const isComplete =
    workflowState?.manifest_ready ||
    workflowState?.current_stage === "complete" ||
    currentState?.manifest_ready;

  return (
    <div className="min-h-screen bg-[#D9D9D9] p-6 md:p-12">
      {/* Header Bar */}
      <div className="max-w-4xl mx-auto flex items-center justify-between mb-8 pb-4 border-b border-neutral-300">
        <button
          onClick={onBack}
          className="flex items-center text-sm font-medium text-neutral-600 hover:text-neutral-900 transition-colors"
        >
          <ChevronLeft className="w-4 h-4 mr-1" />
          Back to Script Studio
        </button>

        <div className="flex items-center space-x-2 text-xs font-semibold uppercase tracking-wider text-neutral-500">
          <Shield className="w-4 h-4 text-lime-700" />
          <span>Stages 3–7 Human-in-the-Loop Review</span>
        </div>
      </div>

      <div className="max-w-4xl mx-auto">
        <div className="text-center mb-8">
          <h2 className="text-2xl md:text-3xl font-normal text-[#1A1A1A]">
            Workflow Review & Approval
          </h2>
          <p className="text-neutral-600 text-sm mt-1">
            Grounded educational video asset synthesis governed by immutable review contracts.
          </p>
        </div>

        {error && (
          <div className="mb-6 p-4 bg-red-50 border border-red-200 rounded-lg flex items-start space-x-3 text-red-800 text-sm">
            <AlertCircle className="w-5 h-5 text-red-500 flex-shrink-0 mt-0.5" />
            <div>
              <p className="font-medium">Workflow Error</p>
              <p>{error}</p>
            </div>
          </div>
        )}

        {loading ? (
          <div className="bg-white p-12 rounded-lg text-center border border-neutral-200">
            <Clock className="w-8 h-8 animate-spin mx-auto text-lime-600 mb-3" />
            <p className="text-sm font-medium text-neutral-800">
              Initializing Stages 3–7 LangGraph pipeline...
            </p>
          </div>
        ) : isComplete ? (
          /* Manifest Ready Screen */
          <div className="bg-white rounded-lg p-8 md:p-10 border border-green-200 shadow-sm text-center">
            <div className="w-16 h-16 bg-green-100 rounded-full flex items-center justify-center mx-auto mb-4 text-green-600">
              <FileCheck className="w-8 h-8" />
            </div>

            <h3 className="text-2xl font-bold text-neutral-900 mb-2">
              Video Script Manifest Ready!
            </h3>
            <p className="text-sm text-neutral-600 max-w-md mx-auto mb-6">
              All editorial and production gates have been satisfied. Video script manifest is compiled and verified.
            </p>

            <div className="bg-neutral-50 rounded-lg p-4 max-w-lg mx-auto mb-8 text-left text-xs text-neutral-700 space-y-2">
              <div className="flex justify-between">
                <span className="text-neutral-500">Thread ID:</span>
                <span className="font-mono font-medium">{threadId}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-neutral-500">Target Topic:</span>
                <span className="font-medium truncate max-w-xs">{topic.title}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-neutral-500">Active Format:</span>
                <span className="font-semibold text-lime-800">Video Script (short_video)</span>
              </div>
              <div className="flex justify-between">
                <span className="text-neutral-500">Status:</span>
                <span className="font-semibold text-green-700">COMPLETED</span>
              </div>
            </div>

            <button
              onClick={onReset}
              className="px-8 py-3 bg-[#C2C944] hover:bg-[#B5BC38] text-white font-medium text-sm rounded shadow transition inline-flex items-center space-x-2"
            >
              <RotateCcw className="w-4 h-4" />
              <span>Create Another Script</span>
            </button>
          </div>
        ) : isStage5 ? (
          /* Stage 5 Storyboard Approval Gate */
          <div className="bg-white rounded-lg p-6 md:p-8 border border-neutral-200 shadow-sm">
            <div className="flex items-center space-x-2 text-xs font-bold text-lime-700 uppercase tracking-wider mb-2">
              <span className="bg-lime-100 px-2 py-0.5 rounded">Gate 1</span>
              <span>Stage 5: Storyboard & Script Approval</span>
            </div>
            <h3 className="text-xl font-medium text-neutral-900 mb-2">
              Review Storyboard & Spoken Structure
            </h3>
            <p className="text-xs text-neutral-500 mb-6">
              Verify opening visual hook, audio-visual alignment, and that no carousel CTA was introduced.
            </p>

            {/* Quick summary preview */}
            <div className="bg-neutral-50 p-4 rounded mb-6 text-xs text-neutral-700 space-y-2">
              <div>
                <span className="font-semibold text-neutral-900">Hook:</span>{" "}
                {scriptData.hook}
              </div>
              <div>
                <span className="font-semibold text-neutral-900">Visual Cue:</span>{" "}
                &ldquo;{scriptData.opening_visual_hook}&rdquo;
              </div>
              <div>
                <span className="font-semibold text-neutral-900">CTA:</span>{" "}
                &ldquo;{scriptData.cta}&rdquo;
              </div>
            </div>

            {showFeedbackInput && (
              <div className="mb-6">
                <label className="block text-xs font-semibold text-neutral-700 uppercase mb-1">
                  Revision Feedback / Directives
                </label>
                <textarea
                  rows={3}
                  placeholder="Detail any necessary script or pacing adjustments..."
                  value={feedback}
                  onChange={(e) => setFeedback(e.target.value)}
                  className="w-full p-3 text-sm bg-neutral-50 border border-neutral-300 rounded focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#C2C944]"
                />
              </div>
            )}

            <div className="flex flex-col sm:flex-row items-center gap-4">
              <button
                onClick={() => handleDecision({ approved: true })}
                disabled={resuming}
                className="w-full sm:w-1/2 py-3 bg-[#C2C944] hover:bg-[#B5BC38] text-white font-medium text-sm rounded shadow transition flex items-center justify-center space-x-2 disabled:opacity-50"
              >
                <CheckCircle2 className="w-4 h-4" />
                <span>{resuming ? "Advancing..." : "Approve Storyboard"}</span>
              </button>

              <button
                onClick={() => {
                  if (!showFeedbackInput) {
                    setShowFeedbackInput(true);
                  } else {
                    handleDecision({ approved: false });
                  }
                }}
                disabled={resuming}
                className="w-full sm:w-1/2 py-3 bg-neutral-200 hover:bg-neutral-300 text-neutral-800 font-medium text-sm rounded transition flex items-center justify-center space-x-2 disabled:opacity-50"
              >
                <XCircle className="w-4 h-4 text-red-500" />
                <span>{showFeedbackInput ? "Submit Revision" : "Request Revision"}</span>
              </button>
            </div>
          </div>
        ) : isStage7 ? (
          /* Stage 7 Final Asset Review Gate */
          <div className="bg-white rounded-lg p-6 md:p-8 border border-neutral-200 shadow-sm">
            <div className="flex items-center space-x-2 text-xs font-bold text-rose-700 uppercase tracking-wider mb-2">
              <span className="bg-rose-100 px-2 py-0.5 rounded">Gate 2</span>
              <span>Stage 7: Final Video Asset Review</span>
            </div>
            <h3 className="text-xl font-medium text-neutral-900 mb-2">
              Approve Final Video Asset Synthesis
            </h3>
            <p className="text-xs text-neutral-500 mb-6">
              Final verification of short video script and delivery readiness before compiling the production manifest.
            </p>

            {showFeedbackInput && (
              <div className="mb-6">
                <label className="block text-xs font-semibold text-neutral-700 uppercase mb-1">
                  Rejection Reason / Adjustment Instructions
                </label>
                <textarea
                  rows={3}
                  placeholder="Detail why this asset requires revision..."
                  value={feedback}
                  onChange={(e) => setFeedback(e.target.value)}
                  className="w-full p-3 text-sm bg-neutral-50 border border-neutral-300 rounded focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#C69A9A]"
                />
              </div>
            )}

            <div className="flex flex-col sm:flex-row items-center gap-4">
              <button
                onClick={() => handleDecision({ action: "approve" })}
                disabled={resuming}
                className="w-full sm:w-1/2 py-3 bg-[#C2C944] hover:bg-[#B5BC38] text-white font-medium text-sm rounded shadow transition flex items-center justify-center space-x-2 disabled:opacity-50"
              >
                <CheckCircle2 className="w-4 h-4" />
                <span>{resuming ? "Finalizing..." : "Approve Final Video Asset"}</span>
              </button>

              <button
                onClick={() => {
                  if (!showFeedbackInput) {
                    setShowFeedbackInput(true);
                  } else {
                    handleDecision({ action: "reject" });
                  }
                }}
                disabled={resuming}
                className="w-full sm:w-1/2 py-3 bg-[#C69A9A] hover:bg-[#B88C8C] text-white font-medium text-sm rounded transition flex items-center justify-center space-x-2 disabled:opacity-50"
              >
                <XCircle className="w-4 h-4" />
                <span>{showFeedbackInput ? "Confirm Rejection" : "Reject / Revise"}</span>
              </button>
            </div>
          </div>
        ) : (
          /* Active Execution Progress */
          <div className="bg-white p-8 rounded-lg text-center border border-neutral-200">
            <Clock className="w-8 h-8 animate-spin mx-auto text-neutral-400 mb-3" />
            <p className="text-sm font-medium text-neutral-700">
              Current Stage: {workflowState?.current_stage || "Processing"}
            </p>
            <p className="text-xs text-neutral-500 mt-1">
              Evaluating pipeline contracts and node state...
            </p>
          </div>
        )}
      </div>
    </div>
  );
}
