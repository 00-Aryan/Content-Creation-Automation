"use client";

import React, { useState } from "react";
import { Scissors, Terminal, ArrowLeft, Copy, Check } from "lucide-react";

interface ClipperUnavailableNoticeProps {
  onBack: () => void;
}

const LOCAL_COMMAND = "uv run uvicorn content_creation.api.app:app --reload";

export function ClipperUnavailableNotice({ onBack }: ClipperUnavailableNoticeProps) {
  const [copied, setCopied] = useState(false);

  async function handleCopy() {
    try {
      await navigator.clipboard.writeText(LOCAL_COMMAND);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      // Clipboard API unavailable; ignore gracefully
    }
  }

  return (
    <div className="min-h-[70vh] flex flex-col items-center justify-center p-6 md:p-12 text-center">
      <div className="w-14 h-14 rounded-xl bg-[#4F5D75] flex items-center justify-center mb-6">
        <Scissors className="w-7 h-7 text-white" />
      </div>

      <h1 className="text-2xl md:text-3xl font-semibold text-neutral-900 tracking-tight mb-3">
        YouTube Clipper isn&apos;t available here
      </h1>

      <p className="text-neutral-600 text-sm md:text-base max-w-lg mb-6">
        This deployment runs on a free-tier host that skips ffmpeg, faster-whisper, and
        ChromaDB, so the clipper pipeline isn&apos;t installed. Run the project locally to
        use it.
      </p>

      <div className="bg-white border border-neutral-200 rounded-xl px-5 py-4 mb-8 text-left shadow-sm max-w-full">
        <div className="flex items-center justify-between gap-4 mb-2">
          <div className="flex items-center space-x-2 text-xs font-bold uppercase tracking-wider text-neutral-500">
            <Terminal className="w-3.5 h-3.5" />
            <span>Run locally</span>
          </div>
          <button
            type="button"
            onClick={handleCopy}
            className="inline-flex items-center space-x-1 text-xs font-semibold text-neutral-600 hover:text-neutral-900 px-2 py-1 rounded border border-neutral-200 hover:bg-neutral-50 transition cursor-pointer"
          >
            {copied ? <Check className="w-3.5 h-3.5 text-emerald-600" /> : <Copy className="w-3.5 h-3.5" />}
            <span>{copied ? "Copied" : "Copy"}</span>
          </button>
        </div>
        <code className="text-xs md:text-sm text-neutral-800 font-mono break-all">
          {LOCAL_COMMAND}
        </code>
      </div>

      <button
        type="button"
        onClick={onBack}
        className="flex items-center space-x-2 px-5 py-2.5 bg-[#C2C944] hover:bg-[#B5BC38] text-[#1A1A1A] font-semibold text-sm rounded-lg shadow-sm transition cursor-pointer"
      >
        <ArrowLeft className="w-4 h-4" />
        <span>Back to AI &amp; Tech Education</span>
      </button>
    </div>
  );
}
