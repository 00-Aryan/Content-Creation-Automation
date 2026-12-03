"use client";

import React from "react";
import { ChevronLeft } from "lucide-react";

interface IngestionModeScreenProps {
  onSelectMode: (mode: "manual" | "automatic") => void;
  onBack: () => void;
}

export function IngestionModeScreen({
  onSelectMode,
  onBack,
}: IngestionModeScreenProps) {
  return (
    <div className="min-h-screen bg-[#D9D9D9] flex flex-col items-center justify-center p-6 relative">
      <button
        onClick={onBack}
        className="absolute top-8 left-8 flex items-center text-sm font-medium text-neutral-600 hover:text-neutral-900 transition-colors"
      >
        <ChevronLeft className="w-4 h-4 mr-1" />
        Back
      </button>

      <div className="w-full max-w-2xl flex flex-col items-center">
        <h2 className="text-3xl md:text-4xl font-normal text-[#1A1A1A] mb-12 text-center tracking-tight">
          Choose Ingestion Mode
        </h2>

        <div className="flex flex-col sm:flex-row items-center justify-center gap-8 md:gap-12 w-full">
          {/* Manual Card */}
          <button
            type="button"
            onClick={() => onSelectMode("manual")}
            className="w-48 h-48 md:w-56 md:h-56 bg-[#C2C944] hover:bg-[#B5BC38] transition-all transform hover:-translate-y-1 hover:shadow-lg flex items-center justify-center text-white text-2xl md:text-3xl font-normal focus:outline-none focus:ring-4 focus:ring-lime-600/30 active:scale-95 cursor-pointer"
          >
            Manual
          </button>

          {/* Automatic Card */}
          <button
            type="button"
            onClick={() => onSelectMode("automatic")}
            className="w-48 h-48 md:w-56 md:h-56 bg-[#C69A9A] hover:bg-[#B88C8C] transition-all transform hover:-translate-y-1 hover:shadow-lg flex items-center justify-center text-white text-2xl md:text-3xl font-normal focus:outline-none focus:ring-4 focus:ring-rose-400/30 active:scale-95 cursor-pointer"
          >
            Automatic
          </button>
        </div>
      </div>
    </div>
  );
}
