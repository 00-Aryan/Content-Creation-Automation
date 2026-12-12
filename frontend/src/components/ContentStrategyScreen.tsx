"use client";

import React from "react";
import { Sparkles, Scissors, ArrowRight } from "lucide-react";

interface ContentStrategyScreenProps {
  onSelectStrategy: (strategy: "education" | "clipper") => void;
  clipperAvailable?: boolean | null;
}

export function ContentStrategyScreen({
  onSelectStrategy,
  clipperAvailable = true,
}: ContentStrategyScreenProps) {
  return (
    <div className="flex-1 bg-[#D9D9D9] flex flex-col items-center justify-center p-6 md:p-10 select-none">
      <div className="w-full max-w-4xl flex flex-col items-center">
        {/* Header */}
        <div className="text-center mb-10">
          <span className="text-xs font-bold uppercase tracking-wider text-neutral-700 bg-white/80 px-3.5 py-1.5 rounded-full border border-neutral-300 shadow-sm inline-block mb-3">
            Step 1 of 3: Content Strategy
          </span>
          <h1 className="text-3xl md:text-5xl font-normal text-[#1A1A1A] tracking-tight">
            Choose Your Content Strategy
          </h1>
          <p className="text-neutral-700 text-base md:text-lg mt-3 max-w-xl mx-auto">
            Select your creation mode to generate grounded educational scripts or auto-clip viral 9:16 Shorts.
          </p>
        </div>

        {/* Strategy Choice Cards */}
        <div className="grid grid-cols-1 md:grid-cols-2 gap-6 md:gap-8 w-full max-w-3xl">
          {/* AI & Tech Education Card */}
          <button
            type="button"
            onClick={() => onSelectStrategy("education")}
            className="group relative bg-[#C2C944] hover:bg-[#B5BC38] text-[#1A1A1A] p-7 md:p-9 rounded-xl transition-all transform hover:-translate-y-1 hover:shadow-xl text-left flex flex-col justify-between min-h-[260px] focus:outline-none focus:ring-4 focus:ring-lime-700/30 active:scale-98 cursor-pointer"
          >
            <div>
              <div className="flex items-center justify-between mb-4">
                <span className="bg-black/10 text-[#1A1A1A] text-xs font-bold px-3 py-1 rounded-full uppercase tracking-wider">
                  Trending ML &amp; ArXiv
                </span>
                <Sparkles className="w-6 h-6 text-[#1A1A1A]/80" />
              </div>
              <h2 className="text-2xl md:text-3xl font-semibold tracking-tight text-[#1A1A1A] mb-2">
                AI &amp; Tech Education
              </h2>
              <p className="text-neutral-900/85 text-sm md:text-base leading-relaxed">
                Explain complex AI breakthroughs, research papers, and developer tools in simple, front-loaded concepts.
              </p>
            </div>

            <div className="mt-6 pt-4 border-t border-black/15 flex items-center justify-between text-xs font-bold uppercase tracking-wider text-[#1A1A1A]">
              <span>Format: 35-55s Educational Video</span>
              <ArrowRight className="w-4 h-4 transform group-hover:translate-x-1 transition-transform" />
            </div>
          </button>

          {/* YouTube Clipper Card */}
          <button
            type="button"
            onClick={() => onSelectStrategy("clipper")}
            className="group relative bg-[#4F5D75] hover:bg-[#3D4A5E] text-white p-7 md:p-9 rounded-xl transition-all transform hover:-translate-y-1 hover:shadow-xl text-left flex flex-col justify-between min-h-[260px] focus:outline-none focus:ring-4 focus:ring-neutral-500/30 active:scale-98 cursor-pointer"
          >
            <div>
              <div className="flex items-center justify-between mb-4">
                <span className="bg-white/20 text-white text-xs font-semibold px-3 py-1 rounded-full uppercase tracking-wider">
                  Auto-Clip Long Videos
                </span>
                <Scissors className="w-6 h-6 text-white/90" />
              </div>
              <div className="flex flex-wrap items-center gap-2 mb-2">
                <h2 className="text-2xl md:text-3xl font-semibold tracking-tight text-white">
                  YouTube Clipper
                </h2>
                {clipperAvailable === false && (
                  <span
                    title="Needs ffmpeg, faster-whisper and ChromaDB — run the project locally to use it."
                    className="text-[10px] font-bold uppercase tracking-wider text-white bg-black/25 border border-white/30 px-2 py-0.5 rounded-full whitespace-nowrap flex-shrink-0"
                  >
                    Local only
                  </span>
                )}
              </div>
              <p className="text-white/90 text-sm md:text-base leading-relaxed">
                Ingest long-form YouTube videos or local footage, rank viral moments with AI agency rubrics, and export vertical 9:16 Shorts with burned-in captions.
              </p>
              {clipperAvailable === false && (
                <p className="text-white/75 text-xs mt-2.5">
                  Requires local setup (ffmpeg, faster-whisper, ChromaDB) — unavailable on cloud demo.
                </p>
              )}
            </div>

            <div className="mt-6 pt-4 border-t border-white/20 flex items-center justify-between text-xs font-semibold uppercase tracking-wider text-white/95">
              <span>Format: 9:16 Viral Shorts / Reels</span>
              <ArrowRight className="w-4 h-4 transform group-hover:translate-x-1 transition-transform" />
            </div>
          </button>
        </div>
      </div>
    </div>
  );
}
