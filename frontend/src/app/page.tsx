"use client";

import React, { Suspense, useState, useEffect, useCallback } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { Sparkles, Scissors } from "lucide-react";
import { ContentStrategyScreen } from "../components/ContentStrategyScreen";
import { TopicSelectionScreen } from "../components/TopicSelectionScreen";
import { UnifiedScriptReviewScreen } from "../components/UnifiedScriptReviewScreen";
import { YouTubeClipperWorkspace } from "../components/YouTubeClipperWorkspace";
import { ClipperUnavailableNotice } from "../components/ClipperUnavailableNotice";
import { TopicItem, GamingInputs, fetchHealth } from "../lib/api";

type FlowStep = "strategy" | "topic_selection" | "script_review";
type ActiveMode = "education" | "clipper";

function parseMode(value: string | null): ActiveMode {
  return value === "clipper" ? "clipper" : "education";
}

function parseStep(value: string | null): FlowStep {
  return value === "topic_selection" || value === "script_review"
    ? value
    : "strategy";
}

export default function ContentHubPage() {
  return (
    <Suspense fallback={null}>
      <ContentHub />
    </Suspense>
  );
}

function ContentHub() {
  const router = useRouter();
  const searchParams = useSearchParams();
  // The wizard's step/mode live in the URL (?mode=&step=) rather than local
  // state, so Next's router handles Back/Forward through the flow natively
  // instead of raw window.history fighting the App Router's own history patch.
  const activeMode = parseMode(searchParams.get("mode"));
  const currentStep = parseStep(searchParams.get("step"));

  const [selectedTopic, setSelectedTopic] = useState<TopicItem | null>(null);
  const [gamingInputs, setGamingInputs] = useState<GamingInputs | null>(null);
  const [clipperAvailable, setClipperAvailable] = useState<boolean>(true);

  // Probe once whether this deployment's backend has the clipper router
  // mounted (it's skipped on the free-tier cloud build).
  useEffect(() => {
    fetchHealth()
      .then((res) => setClipperAvailable(res.clipper_available))
      .catch(() => {
        // Health probe failed for an unrelated reason; don't gate on it.
      });
  }, []);

  const navigate = useCallback(
    (mode: ActiveMode, step: FlowStep) => {
      router.push(`/?mode=${mode}&step=${step}`, { scroll: false });
    },
    [router]
  );

  // Landing on script_review without a selected topic (e.g. via Back/Forward,
  // or a bookmarked/pasted URL) has nothing to render it with — send back a step.
  useEffect(() => {
    if (
      activeMode === "education" &&
      currentStep === "script_review" &&
      !selectedTopic
    ) {
      router.replace("/?mode=education&step=topic_selection", {
        scroll: false,
      });
    }
  }, [activeMode, currentStep, selectedTopic, router]);

  return (
    <main className="min-h-screen bg-[#D9D9D9]">
      {/* Top Segmented Mode Switcher Header */}
      <header className="bg-white/90 backdrop-blur-sm border-b border-neutral-300 py-2.5 px-3 sm:px-6 sticky top-0 z-50 shadow-sm select-none">
        <div className="max-w-6xl mx-auto flex items-center justify-between gap-2">
          <div className="flex items-center space-x-2 sm:space-x-3 min-w-0">
            <div className="w-7 h-7 sm:w-8 sm:h-8 rounded-lg bg-[#C2C944] flex items-center justify-center font-bold text-white text-sm sm:text-base shadow-sm flex-shrink-0">
              C
            </div>
            <div className="min-w-0">
              <h1 className="text-xs sm:text-base font-bold text-neutral-900 leading-tight truncate">
                Content Automation Studio
              </h1>
              <p className="text-[10px] sm:text-[11px] text-neutral-500 hidden sm:block">
                Autonomous Video & Script Engine
              </p>
            </div>
          </div>

          {/* Segmented Mode Switcher */}
          <div className="bg-neutral-200/90 p-1 rounded-xl flex items-center space-x-1 border border-neutral-300 flex-shrink-0">
            <button
              type="button"
              data-testid="mode-switcher-education"
              onClick={() => navigate("education", currentStep)}
              className={`flex items-center space-x-1.5 sm:space-x-2 px-2.5 py-1.5 sm:px-4 sm:py-2 rounded-lg text-xs sm:text-sm font-semibold transition cursor-pointer ${
                activeMode === "education"
                  ? "bg-[#C2C944] text-white shadow-sm"
                  : "text-neutral-700 hover:text-neutral-900 hover:bg-white/50"
              }`}
            >
              <Sparkles className="w-3.5 h-3.5 sm:w-4 sm:h-4 flex-shrink-0" />
              <span className="hidden sm:inline">AI & Tech Education</span>
              <span className="sm:hidden">Education</span>
            </button>

            <button
              type="button"
              data-testid="mode-switcher-clipper"
              onClick={() => navigate("clipper", currentStep)}
              title={clipperAvailable ? undefined : "Needs ffmpeg/faster-whisper/ChromaDB — run the project locally to use it"}
              className={`flex items-center space-x-1.5 sm:space-x-2 px-2.5 py-1.5 sm:px-4 sm:py-2 rounded-lg text-xs sm:text-sm font-semibold transition cursor-pointer ${
                activeMode === "clipper"
                  ? "bg-[#C2C944] text-white shadow-sm"
                  : "text-neutral-700 hover:text-neutral-900 hover:bg-white/50"
              }`}
            >
              <Scissors className="w-3.5 h-3.5 sm:w-4 sm:h-4 flex-shrink-0" />
              <span className="hidden sm:inline">YouTube Clipper</span>
              <span className="sm:hidden">Clipper</span>
              {!clipperAvailable && (
                <span className="text-[9px] font-bold uppercase tracking-wider bg-black/10 px-1.5 py-0.5 rounded-full">
                  Local
                </span>
              )}
            </button>
          </div>
        </div>
      </header>

      {/* Mode 1: YouTube Clipper Workspace */}
      {activeMode === "clipper" && (
        <div className="py-6">
          {clipperAvailable ? (
            <YouTubeClipperWorkspace />
          ) : (
            <ClipperUnavailableNotice
              onBack={() => navigate("education", currentStep)}
            />
          )}
        </div>
      )}

      {/* Mode 2: AI & Tech Education Flow */}
      {activeMode === "education" && (
        <>
          {/* Step 1: Content Strategy */}
          {currentStep === "strategy" && (
            <ContentStrategyScreen
              clipperAvailable={clipperAvailable}
              onSelectStrategy={(strategy) => {
                if (strategy === "clipper") {
                  navigate("clipper", currentStep);
                } else {
                  navigate("education", "topic_selection");
                }
              }}
            />
          )}

          {/* Step 2: Topic Selection */}
          {currentStep === "topic_selection" && (
            <TopicSelectionScreen
              contentStrategy="education"
              onProceed={(topic, gInputs) => {
                setSelectedTopic(topic);
                if (gInputs) {
                  setGamingInputs(gInputs);
                }
                navigate("education", "script_review");
              }}
              onBack={() => navigate("education", "strategy")}
            />
          )}

          {/* Step 3: Unified Script Studio & Single Review */}
          {currentStep === "script_review" && selectedTopic && (
            <UnifiedScriptReviewScreen
              topic={selectedTopic}
              contentStrategy="education"
              gamingInputs={gamingInputs}
              onReset={() => {
                setSelectedTopic(null);
                setGamingInputs(null);
                navigate("education", "strategy");
              }}
              onBack={() => navigate("education", "topic_selection")}
            />
          )}
        </>
      )}
    </main>
  );
}
