"use client";

import React, { useState } from "react";
import { ContentStrategyScreen } from "../components/ContentStrategyScreen";
import { TopicSelectionScreen } from "../components/TopicSelectionScreen";
import { UnifiedScriptReviewScreen } from "../components/UnifiedScriptReviewScreen";
import { TopicItem } from "../lib/api";

type FlowStep = "strategy" | "topic_selection" | "script_review";

export default function ContentHubPage() {
  const [currentStep, setCurrentStep] = useState<FlowStep>("strategy");
  const [contentStrategy, setContentStrategy] = useState<"education" | "gaming">(
    "education"
  );
  const [selectedTopic, setSelectedTopic] = useState<TopicItem | null>(null);

  return (
    <main className="min-h-screen bg-[#D9D9D9]">
      {/* Step 1: Content Strategy First */}
      {currentStep === "strategy" && (
        <ContentStrategyScreen
          onSelectStrategy={(strategy) => {
            setContentStrategy(strategy);
            setCurrentStep("topic_selection");
          }}
        />
      )}

      {/* Step 2: Topic Selection (Write My Own vs Browse Feeds with Pagination & Strategy Filter) */}
      {currentStep === "topic_selection" && (
        <TopicSelectionScreen
          contentStrategy={contentStrategy}
          onProceed={(topic) => {
            setSelectedTopic(topic);
            setCurrentStep("script_review");
          }}
          onBack={() => setCurrentStep("strategy")}
        />
      )}

      {/* Step 3: Unified Script Studio & Single Review (Manual + AI Edit + Live Quality + 1-Click Finalize) */}
      {currentStep === "script_review" && selectedTopic && (
        <UnifiedScriptReviewScreen
          topic={selectedTopic}
          contentStrategy={contentStrategy}
          onReset={() => {
            setSelectedTopic(null);
            setCurrentStep("strategy");
          }}
          onBack={() => setCurrentStep("topic_selection")}
        />
      )}
    </main>
  );
}
