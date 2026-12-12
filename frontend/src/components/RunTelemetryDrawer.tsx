"use client";

import React, { useMemo, useState } from "react";
import { ChevronDown, ChevronRight, FileText, X } from "lucide-react";
import { RunTelemetrySummary, StageTelemetryItem } from "../lib/api";

interface RunTelemetryDrawerProps {
  runs: RunTelemetrySummary[];
  wordCount: number;
  scenesCount: number;
  hasStoryboard: boolean;
  llmAudited: boolean;
  onExport?: (format: "shot_sheet_md" | "edl_json") => void;
  onClose: () => void;
}

interface RoleVisual {
  label: string;
  colorClass: string;
  order: number;
}

const ROLE_META: Record<string, RoleVisual> = {
  strategist: { label: "Strategist", colorClass: "bg-blue-600", order: 1 },
  writer: { label: "Writer", colorClass: "bg-orange-500", order: 2 },
  strategist_critique: { label: "Critique loop", colorClass: "bg-violet-600", order: 3 },
  verifier: { label: "Verifier", colorClass: "bg-emerald-600", order: 4 },
  director: { label: "Director", colorClass: "bg-indigo-600", order: 5 },
  research: { label: "Evidence research", colorClass: "bg-cyan-600", order: 6 },
  deterministic_fallback: { label: "Offline engine", colorClass: "bg-neutral-500", order: 7 },
};

function formatTokens(n: number): string {
  if (n >= 1000) {
    return `${(n / 1000).toFixed(1)}K`;
  }
  return String(n);
}

function formatRoleLabel(role: string): string {
  return ROLE_META[role]?.label || role.replace(/_/g, " ");
}

export function RunTelemetryDrawer({
  runs,
  wordCount,
  scenesCount,
  hasStoryboard,
  llmAudited,
  onExport,
  onClose,
}: RunTelemetryDrawerProps) {
  const [openStages, setOpenStages] = useState(true);
  const [openTools, setOpenTools] = useState(false);
  const [openOutputs, setOpenOutputs] = useState(true);

  const aggregated = useMemo(() => {
    const budget = runs[0]?.topic_token_budget ?? 0;
    const totalTokens = runs.reduce((acc, r) => acc + r.total_tokens, 0);
    const totalPrompt = runs.reduce((acc, r) => acc + r.total_prompt_tokens, 0);
    const totalCompletion = runs.reduce((acc, r) => acc + r.total_completion_tokens, 0);
    const totalDuration = runs.reduce((acc, r) => acc + r.total_duration_seconds, 0);
    const totalCost = runs.reduce((acc, r) => acc + r.est_cost_usd, 0);
    const costKnown = runs.length > 0 && runs.every((r) => r.cost_known !== false);
    const tokensEstimated = runs.some((r) => r.tokens_estimated);

    const allStages: StageTelemetryItem[] = runs.flatMap((r) => r.stages);
    const byRoleMap = new Map<string, number>();
    for (const s of allStages) {
      byRoleMap.set(s.role, (byRoleMap.get(s.role) || 0) + s.total_tokens);
    }

    const roleRows = Array.from(byRoleMap.entries())
      .map(([role, tokens]) => ({
        role,
        tokens,
        meta: ROLE_META[role] || {
          label: formatRoleLabel(role),
          colorClass: "bg-neutral-500",
          order: 99,
        },
      }))
      .sort((a, b) => a.meta.order - b.meta.order);

    const toolSet = new Set<string>();
    for (const r of runs) {
      for (const t of r.tools_used) toolSet.add(t);
    }
    if (llmAudited) {
      toolSet.add("AI faithfulness audit");
    }

    const usedPct = budget > 0 ? (totalTokens / budget) * 100 : 0;
    const barDenominator = Math.max(budget, totalTokens, 1);
    const remainingTokens = Math.max(0, budget - totalTokens);
    const remainingPct = budget > 0 ? Math.max(0, (remainingTokens / budget) * 100) : 0;

    return {
      budget,
      totalTokens,
      totalPrompt,
      totalCompletion,
      totalDuration,
      totalCost,
      costKnown,
      tokensEstimated,
      allStages,
      roleRows,
      tools: Array.from(toolSet),
      usedPct,
      barDenominator,
      remainingTokens,
      remainingPct,
    };
  }, [runs, llmAudited]);

  const outputs = useMemo(() => {
    const items: Array<{ label: string; detail?: string; format?: "shot_sheet_md" | "edl_json" }> = [];
    if (wordCount > 0) {
      items.push({ label: "spoken_script.txt", detail: `${wordCount} words` });
    }
    if (hasStoryboard) {
      items.push({
        label: "shot_sheet.md",
        detail: `${scenesCount} cues`,
        format: "shot_sheet_md",
      });
      items.push({
        label: "edit_decision_list.json",
        detail: "EDL",
        format: "edl_json",
      });
    }
    return items;
  }, [wordCount, scenesCount, hasStoryboard]);

  return (
    <aside
      aria-label="Run Context Inspector"
      data-testid="run-telemetry-drawer"
      className="bg-white border border-neutral-200 rounded-xl shadow-sm text-xs text-neutral-800 flex flex-col overflow-hidden"
    >
      {/* Header */}
      <div className="px-4 py-3 border-b border-neutral-100 flex items-center justify-between">
        <span className="font-semibold text-neutral-900 text-xs">Context &amp; Run</span>
        <button
          type="button"
          onClick={onClose}
          aria-label="Close Run Context"
          className="text-neutral-400 hover:text-neutral-700 p-0.5 rounded cursor-pointer"
        >
          <X className="w-3.5 h-3.5" />
        </button>
      </div>

      <div className="p-4 space-y-4">
        {/* Segmented Token Budget Bar */}
        <div>
          <div className="flex items-center justify-between text-[11px] mb-1.5">
            <span className="font-semibold text-neutral-800">
              {runs.length === 0
                ? "No run yet"
                : aggregated.usedPct < 1 && aggregated.totalTokens > 0
                  ? "<1% of cap"
                  : `${Math.round(aggregated.usedPct)}% of cap`}
            </span>
            <span
              className="font-mono text-neutral-500"
              title={
                runs.length > 0
                  ? `Prompt: ${aggregated.totalPrompt.toLocaleString()} • Completion: ${aggregated.totalCompletion.toLocaleString()}`
                  : undefined
              }
            >
              {runs.length === 0
                ? "—"
                : `${formatTokens(aggregated.totalTokens)} / ${formatTokens(aggregated.budget)}`}
            </span>
          </div>

          <div className="w-full h-2 bg-neutral-200 rounded-full overflow-hidden flex">
            {aggregated.roleRows.map((row) => {
              const widthPct =
                aggregated.barDenominator > 0
                  ? Math.max(0, (row.tokens / aggregated.barDenominator) * 100)
                  : 0;
              if (widthPct <= 0) return null;
              return (
                <div
                  key={row.role}
                  className={`${row.meta.colorClass} h-full`}
                  style={{ width: `${Math.max(widthPct, 1.5)}%` }}
                  title={`${row.meta.label}: ${row.tokens.toLocaleString()} tokens`}
                />
              );
            })}
          </div>

          <p className="text-[11px] text-neutral-500 mt-1.5 leading-snug">
            {runs.length === 0
              ? "Waiting for first generation run."
              : `${aggregated.totalDuration.toFixed(1)}s total • ${
                  aggregated.costKnown
                    ? `$${aggregated.totalCost.toFixed(4)} config rate`
                    : "rate N/A"
                }${aggregated.tokensEstimated ? " • est. tokens" : ""}`}
          </p>
          {runs.length > 0 && aggregated.totalTokens > 0 && (
            <p className="text-[10px] font-mono text-neutral-400 mt-0.5">
              In {aggregated.totalPrompt.toLocaleString()} • Out{" "}
              {aggregated.totalCompletion.toLocaleString()} tok
            </p>
          )}
        </div>

        {/* Role Token Breakdown Rows */}
        {runs.length > 0 && (
          <div className="space-y-1.5 text-[11px]">
            {aggregated.roleRows.map((row) => {
              const pct =
                aggregated.budget > 0 ? (row.tokens / aggregated.budget) * 100 : 0;
              return (
                <div key={row.role} className="flex items-center justify-between gap-2">
                  <div className="flex items-center space-x-2 min-w-0">
                    <span className={`w-2 h-2 rounded-sm flex-shrink-0 ${row.meta.colorClass}`} />
                    <span className="text-neutral-700 truncate">{row.meta.label}</span>
                  </div>
                  <div className="flex items-center space-x-3 font-mono text-neutral-600 flex-shrink-0">
                    <span>{row.tokens > 0 ? formatTokens(row.tokens) : "—"}</span>
                    <span className="w-10 text-right text-neutral-400">
                      {row.tokens > 0 ? `${pct.toFixed(1)}%` : "—"}
                    </span>
                  </div>
                </div>
              );
            })}

            <div className="flex items-center justify-between gap-2 pt-1 border-t border-neutral-100">
              <div className="flex items-center space-x-2 min-w-0">
                <span className="w-2 h-2 rounded-sm flex-shrink-0 bg-neutral-200" />
                <span className="text-neutral-500 truncate">Remaining budget</span>
              </div>
              <div className="flex items-center space-x-3 font-mono text-neutral-500 flex-shrink-0">
                <span>{formatTokens(aggregated.remainingTokens)}</span>
                <span className="w-10 text-right text-neutral-400">
                  {aggregated.remainingPct.toFixed(1)}%
                </span>
              </div>
            </div>
          </div>
        )}

        {/* Collapsible: Stages & Models */}
        <div className="border-t border-neutral-100 pt-2.5">
          <button
            type="button"
            onClick={() => setOpenStages((v) => !v)}
            className="w-full flex items-center justify-between py-1 text-left text-[11px] font-semibold text-neutral-700 hover:text-neutral-950 cursor-pointer"
          >
            <span className="flex items-center space-x-1.5">
              {openStages ? (
                <ChevronDown className="w-3.5 h-3.5 text-neutral-400" />
              ) : (
                <ChevronRight className="w-3.5 h-3.5 text-neutral-400" />
              )}
              <span>Pipeline stages</span>
            </span>
            <span className="font-mono text-neutral-400">{aggregated.allStages.length}</span>
          </button>

          {openStages && (
            <div className="mt-1.5 space-y-1.5 pl-4">
              {aggregated.allStages.length === 0 ? (
                <p className="text-[11px] text-neutral-400">No stage calls recorded yet.</p>
              ) : (
                aggregated.allStages.map((stage, idx) => (
                  <div
                    key={`${stage.role}-${idx}`}
                    className="flex items-start justify-between gap-2 text-[11px] py-0.5"
                  >
                    <div className="min-w-0">
                      <p className="font-medium text-neutral-800 truncate">
                        {formatRoleLabel(stage.role)}
                      </p>
                      <p className="text-[10px] text-neutral-400 truncate font-mono">
                        {stage.model}
                        {stage.cached ? " • cached" : ""}
                        {stage.retries > 0 ? ` • ${stage.retries} retry` : ""}
                      </p>
                    </div>
                    <div className="text-right font-mono text-neutral-500 flex-shrink-0">
                      <div>{stage.duration_seconds.toFixed(1)}s</div>
                      {stage.total_tokens > 0 && (
                        <div className="text-[10px] text-neutral-400">
                          {formatTokens(stage.total_tokens)}
                        </div>
                      )}
                    </div>
                  </div>
                ))
              )}
            </div>
          )}
        </div>

        {/* Collapsible: Tools & Checks */}
        <div className="border-t border-neutral-100 pt-2.5">
          <button
            type="button"
            onClick={() => setOpenTools((v) => !v)}
            className="w-full flex items-center justify-between py-1 text-left text-[11px] font-semibold text-neutral-700 hover:text-neutral-950 cursor-pointer"
          >
            <span className="flex items-center space-x-1.5">
              {openTools ? (
                <ChevronDown className="w-3.5 h-3.5 text-neutral-400" />
              ) : (
                <ChevronRight className="w-3.5 h-3.5 text-neutral-400" />
              )}
              <span>Tools &amp; checks</span>
            </span>
            <span className="font-mono text-neutral-400">{aggregated.tools.length}</span>
          </button>

          {openTools && (
            <div className="mt-1.5 space-y-1 pl-4">
              {aggregated.tools.length === 0 ? (
                <p className="text-[11px] text-neutral-400">None yet.</p>
              ) : (
                aggregated.tools.map((tool) => (
                  <div key={tool} className="flex items-center space-x-2 text-[11px] text-neutral-600">
                    <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 flex-shrink-0" />
                    <span className="truncate">{tool}</span>
                  </div>
                ))
              )}
            </div>
          )}
        </div>

        {/* Collapsible: Outputs */}
        <div className="border-t border-neutral-100 pt-2.5">
          <button
            type="button"
            onClick={() => setOpenOutputs((v) => !v)}
            className="w-full flex items-center justify-between py-1 text-left text-[11px] font-semibold text-neutral-700 hover:text-neutral-950 cursor-pointer"
          >
            <span className="flex items-center space-x-1.5">
              {openOutputs ? (
                <ChevronDown className="w-3.5 h-3.5 text-neutral-400" />
              ) : (
                <ChevronRight className="w-3.5 h-3.5 text-neutral-400" />
              )}
              <span>Outputs</span>
            </span>
            <span className="font-mono text-neutral-400">{outputs.length}</span>
          </button>

          {openOutputs && (
            <div className="mt-1.5 space-y-1.5 pl-4">
              {outputs.length === 0 ? (
                <p className="text-[11px] text-neutral-400">No outputs yet.</p>
              ) : (
                outputs.map((out) => (
                  <div
                    key={out.label}
                    className="flex items-center justify-between gap-2 text-[11px]"
                  >
                    {out.format && onExport ? (
                      <button
                        type="button"
                        onClick={() => onExport(out.format!)}
                        className="flex items-center space-x-1.5 text-neutral-700 hover:text-neutral-950 underline decoration-neutral-300 truncate cursor-pointer"
                      >
                        <FileText className="w-3 h-3 text-neutral-400 flex-shrink-0" />
                        <span className="truncate">{out.label}</span>
                      </button>
                    ) : (
                      <span className="flex items-center space-x-1.5 text-neutral-700 truncate">
                        <FileText className="w-3 h-3 text-neutral-400 flex-shrink-0" />
                        <span className="truncate">{out.label}</span>
                      </span>
                    )}
                    {out.detail && (
                      <span className="font-mono text-[10px] text-neutral-400 flex-shrink-0">
                        {out.detail}
                      </span>
                    )}
                  </div>
                ))
              )}
            </div>
          )}
        </div>
      </div>
    </aside>
  );
}
