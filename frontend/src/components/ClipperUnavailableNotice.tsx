"use client";

import React from "react";
import { Scissors, Terminal, ArrowLeft } from "lucide-react";

interface ClipperUnavailableNoticeProps {
  onBack: () => void;
}

export function ClipperUnavailableNotice({ onBack }: ClipperUnavailableNoticeProps) {
  return (
    <div className="min-h-[70vh] flex flex-col items-center justify-center p-6 md:p-12 text-center">
      <div className="w-14 h-14 rounded-xl bg-[#4F5D75] flex items-center justify-center mb-6">
        <Scissors className="w-7 h-7 text-white" />
      </div>

      <h2 className="text-2xl md:text-3xl font-semibold text-neutral-900 tracking-tight mb-3">
        YouTube Clipper isn&apos;t available here
      </h2>

      <p className="text-neutral-600 text-sm md:text-base max-w-lg mb-6">
        This deployment runs on a free-tier host that skips ffmpeg, faster-whisper, and
        ChromaDB, so the clipper pipeline isn&apos;t installed. Run the project locally to
        use it.
      </p>

      <div className="bg-white border border-neutral-200 rounded-xl px-5 py-4 mb-8 text-left shadow-sm">
        <div className="flex items-center space-x-2 text-xs font-bold uppercase tracking-wider text-neutral-500 mb-2">
          <Terminal className="w-3.5 h-3.5" />
          <span>Run locally</span>
        </div>
        <code className="text-xs md:text-sm text-neutral-800 font-mono whitespace-pre-wrap">
          uv run uvicorn content_creation.api.app:app --reload
        </code>
      </div>

      <button
        type="button"
        onClick={onBack}
        className="flex items-center space-x-2 px-5 py-2.5 bg-[#C2C944] hover:bg-[#B5BC38] text-white font-medium text-sm rounded-lg shadow-sm transition cursor-pointer"
      >
        <ArrowLeft className="w-4 h-4" />
        <span>Back to AI & Tech Education</span>
      </button>
    </div>
  );
}
