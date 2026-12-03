"use client";

import React from "react";
import { ArrowRight } from "lucide-react";

interface WelcomeScreenProps {
  onProceed: () => void;
}

export function WelcomeScreen({ onProceed }: WelcomeScreenProps) {
  return (
    <div
      onClick={onProceed}
      className="min-h-screen bg-[#D9D9D9] flex flex-col items-center justify-center cursor-pointer select-none px-6 transition-colors duration-200 hover:bg-[#D3D3D3]"
      title="Click anywhere to enter"
    >
      <div className="text-center max-w-xl mx-auto flex flex-col items-center">
        <h1 className="text-3xl md:text-4xl font-normal text-[#1A1A1A] tracking-tight">
          Welcome to content hub
        </h1>
        <div className="mt-8 flex items-center space-x-2 text-sm text-neutral-600 bg-white/60 px-5 py-2.5 rounded-full border border-neutral-300 shadow-sm transition hover:bg-white hover:text-neutral-900">
          <span>Click anywhere to start</span>
          <ArrowRight className="w-4 h-4 ml-1" />
        </div>
      </div>
    </div>
  );
}
