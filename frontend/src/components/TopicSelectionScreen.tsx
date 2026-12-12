"use client";

import React, { useEffect, useState, useRef } from "react";
import {
  ChevronLeft,
  RefreshCw,
  PlusCircle,
  CheckCircle2,
  AlertCircle,
  FileText,
  ExternalLink,
  ArrowRight,
  Search,
  PenTool,
  Sparkles,
  X,
  Loader2,
} from "lucide-react";
import {
  TopicItem,
  getTopics,
  fetchTopics,
  createManualTopic,
  selectTopic,
  cleanTopicExcerpt,
  ManualTopicRequest,
  GamingInputs,
} from "../lib/api";

interface TopicSelectionScreenProps {
  contentStrategy: "education" | "gaming" | "clipper";
  onProceed: (selectedTopic: TopicItem, gamingInputs?: GamingInputs) => void;
  onBack: () => void;
}

const CURATED_PICKS_LIMIT = 12;

interface StarterExample {
  id: string;
  label: string;
  title: string;
  category: string;
  url: string;
  notes: string;
}

const STARTER_EXAMPLES: StarterExample[] = [
  {
    id: "flashattention3",
    label: "FlashAttention-3 (FP8)",
    title: "FlashAttention-3: Fast and Accurate Attention with Asynchrony and FP8",
    category: "paper",
    url: "https://arxiv.org/abs/2407.08608",
    notes:
      "FlashAttention-3 exploits Hopper GPU async WGMMA and TMA instructions to overlap matmul and softmax, achieving up to 1.5-2.0x speedup over FlashAttention-2 (740 TFLOPs/s in FP16) and up to 1.2 PFLOPs/s in FP8 using block quantization and incoherent processing to keep quantization error low.",
  },
  {
    id: "kv-cache-oom",
    label: "KV-Cache OOM Postmortem",
    title: "Why Your LLM Server Hits OOM at 8k Context: KV-Cache Memory Math",
    category: "concept",
    url: "",
    notes:
      "Each transformer token stores key and value vectors for every layer and attention head across the entire sequence. With FP16 KV cache on a 70B model without GQA, a single 8k-token request can consume gigabytes of VRAM; Grouped-Query Attention (GQA) and PagedAttention cut KV-cache fragmentation and memory footprint by 4-8x.",
  },
  {
    id: "speculative-decoding",
    label: "Speculative Decoding (2.5x)",
    title: "Speculative Decoding: Faster LLM Inference Without Changing Output Quality",
    category: "concept",
    url: "https://arxiv.org/abs/2211.17192",
    notes:
      "Autoregressive LLM decoding is memory-bandwidth bound because each token requires loading full model weights. Speculative decoding uses a small draft model to propose K candidate tokens and lets the target model verify all K tokens in a single parallel forward pass, yielding 2-3x speedups with mathematically identical output distributions.",
  },
];

export function TopicSelectionScreen({
  contentStrategy,
  onProceed,
  onBack,
}: TopicSelectionScreenProps) {
  // Option A: primary entry is "Write My Own Topic"; "Curated Picks" surfaces top-ranked teachable signals.
  const [activeTab, setActiveTab] = useState<"manual" | "feeds">("manual");

  const [topics, setTopics] = useState<TopicItem[]>([]);
  const [selectedTopicId, setSelectedTopicId] = useState<string | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [fetchingFeeds, setFetchingFeeds] = useState<boolean>(false);
  const [fetchStatus, setFetchStatus] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  // Server-backed search query for Curated Picks
  const [searchQuery, setSearchQuery] = useState("");
  const searchMountedRef = useRef(false);

  // Manual topic form state (Education). Gaming mode is intentionally on hold (see docs/project-context.md).
  const [manualTitle, setManualTitle] = useState("");
  const [manualText, setManualText] = useState("");
  const [manualUrl, setManualUrl] = useState("");
  const [manualCategory, setManualCategory] = useState("concept");

  useEffect(() => {
    loadTopics(searchQuery);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [contentStrategy]);

  useEffect(() => {
    if (!searchMountedRef.current) {
      searchMountedRef.current = true;
      return;
    }
    const timer = setTimeout(() => {
      loadTopics(searchQuery);
    }, 300);
    return () => clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [searchQuery]);

  function handleTabChange(tab: "manual" | "feeds") {
    setActiveTab(tab);
    setError(null);
    setFetchStatus(null);
  }

  function applyStarterExample(example: StarterExample) {
    setManualTitle(example.title);
    setManualCategory(example.category);
    setManualUrl(example.url);
    setManualText(example.notes);
    setError(null);
  }

  async function loadTopics(queryText?: string) {
    setLoading(true);
    setError(null);
    try {
      const data = await getTopics(contentStrategy, {
        q: queryText?.trim() || undefined,
        limit: CURATED_PICKS_LIMIT,
      });
      const unique = Array.from(
        new Map(data.map((item) => [item.id, item])).values()
      );
      setTopics(unique);
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : String(err);
      setError(msg || "Failed to load curated picks");
    } finally {
      setLoading(false);
    }
  }

  async function handleFetchTopics() {
    setFetchingFeeds(true);
    setError(null);
    setFetchStatus(null);
    const previousIds = new Set(topics.map((t) => t.id));
    try {
      const data = await fetchTopics(contentStrategy, {
        q: searchQuery.trim() || undefined,
        limit: CURATED_PICKS_LIMIT,
      });
      const unique = Array.from(
        new Map(data.map((item) => [item.id, item])).values()
      );
      const addedCount = unique.filter((item) => !previousIds.has(item.id)).length;
      setTopics(unique);
      setFetchStatus(
        addedCount > 0
          ? `Curated picks refreshed — ${addedCount} new pick${addedCount === 1 ? "" : "s"} in top ${unique.length}.`
          : `Curated picks are up to date (showing top ${unique.length}).`
      );
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : String(err);
      setError(msg || "Failed to refresh curated picks");
    } finally {
      setFetchingFeeds(false);
    }
  }

  async function handleSelectTopic(topic: TopicItem) {
    setError(null);
    try {
      // Enforce max_selected = 1: replaces any prior selection
      setSelectedTopicId(topic.id);
      await selectTopic(topic.id);
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : String(err);
      setError(msg || "Failed to select topic");
    }
  }

  async function handleCreateManual(e: React.FormEvent) {
    e.preventDefault();
    if (!manualTitle.trim()) {
      setError("Please provide a topic title.");
      return;
    }
    if (!manualText.trim()) {
      setError("Please provide source notes or talking points so the script stays grounded.");
      return;
    }

    setSubmitting(true);
    setError(null);

    const payload: ManualTopicRequest = {
      title: manualTitle.trim(),
      raw_text: manualText.trim(),
      category: manualCategory,
      url: manualUrl.trim() || undefined,
    };

    try {
      const created = await createManualTopic(payload);
      setSelectedTopicId(created.id);
      await selectTopic(created.id);
      setTopics((prev) => [created, ...prev.filter((t) => t.id !== created.id)]);
      setManualTitle("");
      setManualText("");
      setManualUrl("");
      onProceed(created);
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : String(err);
      setError(msg || "Failed to save topic");
    } finally {
      setSubmitting(false);
    }
  }

  const selectedTopic = topics.find((t) => t.id === selectedTopicId) || null;

  const strategyLabel =
    contentStrategy === "education" ? "AI & Tech Education" : "YouTube Clipper";

  return (
    <div className="flex-1 bg-[#D9D9D9] p-4 sm:p-6 md:p-12 pb-32">
      {/* Top Navigation Bar */}
      <div className="max-w-4xl mx-auto flex items-center justify-between gap-2 mb-6 sm:mb-8 pb-4 border-b border-neutral-300">
        <button
          type="button"
          onClick={onBack}
          className="flex items-center text-sm font-medium text-neutral-700 hover:text-neutral-900 transition-colors cursor-pointer whitespace-nowrap"
        >
          <ChevronLeft className="w-4 h-4 mr-1 flex-shrink-0" />
          <span>Back to Strategy</span>
        </button>

        <div className="flex items-center text-xs font-semibold uppercase tracking-wider text-neutral-700">
          <span className="bg-white/80 px-3 py-1 rounded-full border border-neutral-300 shadow-sm whitespace-nowrap">
            {strategyLabel}
          </span>
        </div>
      </div>

      <div className="max-w-4xl mx-auto">
        {/* Screen Header */}
        <div className="text-center mb-6">
          <span className="text-xs font-bold uppercase tracking-wider text-neutral-600 bg-white/70 px-3.5 py-1.5 rounded-full border border-neutral-300 shadow-sm inline-block mb-3">
            Step 2 of 3: Topic Selection
          </span>
          <h1 className="text-3xl md:text-4xl font-normal text-[#1A1A1A] tracking-tight">
            Choose or Write Your Topic
          </h1>
          <p className="text-neutral-700 text-sm md:text-base mt-2">
            Paste your own notes or pick from today&apos;s top ranked AI topics.
          </p>
        </div>

        {error && (
          <div className="mb-6 p-4 bg-red-50 border border-red-200 rounded-lg flex items-start justify-between gap-3 text-red-800 text-sm">
            <div className="flex items-start space-x-3">
              <AlertCircle className="w-5 h-5 text-red-500 flex-shrink-0 mt-0.5" />
              <div>
                <p className="font-semibold">Couldn&apos;t complete request</p>
                <p className="mt-0.5">{error}</p>
                {activeTab === "feeds" && (
                  <button
                    type="button"
                    onClick={() =>
                      topics.length === 0 ? loadTopics(searchQuery) : handleFetchTopics()
                    }
                    disabled={loading || fetchingFeeds}
                    className="mt-2 px-3 py-1 bg-white border border-red-300 rounded-md text-xs font-semibold text-red-900 hover:bg-red-100 transition cursor-pointer disabled:opacity-50"
                  >
                    Retry
                  </button>
                )}
              </div>
            </div>
            <button
              type="button"
              onClick={() => setError(null)}
              aria-label="Dismiss error"
              className="text-red-500 hover:text-red-800 p-1 cursor-pointer"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        )}

        {/* Tab Switcher: Write My Own Topic (Primary) vs Curated Picks */}
        <div className="flex justify-center mb-8">
          <div className="bg-white/90 p-1.5 rounded-xl border border-neutral-300 shadow-sm flex space-x-1.5 sm:space-x-2">
            <button
              type="button"
              onClick={() => handleTabChange("manual")}
              className={`flex items-center space-x-1.5 sm:space-x-2 px-3.5 sm:px-5 py-2.5 rounded-lg text-xs sm:text-sm font-semibold transition cursor-pointer whitespace-nowrap ${
                activeTab === "manual"
                  ? "bg-[#C2C944] text-[#1A1A1A] shadow-sm"
                  : "text-neutral-700 hover:text-neutral-900 hover:bg-neutral-100"
              }`}
            >
              <PenTool className="w-4 h-4 flex-shrink-0" />
              <span>Write My Own Topic</span>
            </button>

            <button
              type="button"
              onClick={() => handleTabChange("feeds")}
              className={`flex items-center space-x-1.5 sm:space-x-2 px-3.5 sm:px-5 py-2.5 rounded-lg text-xs sm:text-sm font-semibold transition cursor-pointer whitespace-nowrap ${
                activeTab === "feeds"
                  ? "bg-[#C2C944] text-[#1A1A1A] shadow-sm"
                  : "text-neutral-700 hover:text-neutral-900 hover:bg-neutral-100"
              }`}
            >
              <Sparkles className="w-4 h-4 flex-shrink-0" />
              <span>Curated Picks</span>
            </button>
          </div>
        </div>

        {/* Tab 1 (Primary): Write My Own Topic Form */}
        {activeTab === "manual" && (
          <div className="bg-white rounded-xl shadow-sm border border-neutral-200 p-5 sm:p-6 md:p-8 mb-8">
            <div className="mb-5 pb-4 border-b border-neutral-100">
              <span className="text-[11px] font-bold uppercase tracking-wider text-neutral-500 block mb-2">
                Quick-fill an example (optional)
              </span>
              <div className="flex flex-wrap gap-2">
                {STARTER_EXAMPLES.map((example) => (
                  <button
                    key={example.id}
                    type="button"
                    onClick={() => applyStarterExample(example)}
                    className="text-xs font-medium px-3 py-1.5 rounded-full bg-neutral-100 hover:bg-[#E8EC9A] text-neutral-800 border border-neutral-200 transition cursor-pointer"
                  >
                    {example.label}
                  </button>
                ))}
              </div>
            </div>

            <form onSubmit={handleCreateManual} className="space-y-4">
              <div>
                <label
                  htmlFor="manual-topic-title"
                  className="block text-xs font-bold text-neutral-700 uppercase tracking-wide mb-1"
                >
                  Topic Title *
                </label>
                <input
                  id="manual-topic-title"
                  name="title"
                  type="text"
                  required
                  placeholder="e.g. FlashAttention-3: Fast and Accurate Attention with FP8"
                  value={manualTitle}
                  onChange={(e) => setManualTitle(e.target.value)}
                  className="w-full px-4 py-2.5 text-sm bg-neutral-50 border border-neutral-300 rounded-lg focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#C2C944]"
                />
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div>
                  <label
                    htmlFor="manual-topic-category"
                    className="block text-xs font-bold text-neutral-700 uppercase tracking-wide mb-1"
                  >
                    Category
                  </label>
                  <select
                    id="manual-topic-category"
                    name="category"
                    value={manualCategory}
                    onChange={(e) => setManualCategory(e.target.value)}
                    className="w-full px-3.5 py-2.5 text-sm bg-neutral-50 border border-neutral-300 rounded-lg focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#C2C944]"
                  >
                    <option value="paper">Research Paper (ArXiv)</option>
                    <option value="concept">Core Architecture Concept</option>
                    <option value="repo">Open-Source Codebase</option>
                    <option value="release">Model Release</option>
                    <option value="tool">Developer Framework</option>
                  </select>
                </div>

                <div>
                  <label
                    htmlFor="manual-topic-url"
                    className="block text-xs font-bold text-neutral-700 uppercase tracking-wide mb-1"
                  >
                    Reference URL (Optional)
                  </label>
                  <input
                    id="manual-topic-url"
                    name="url"
                    type="url"
                    placeholder="https://..."
                    value={manualUrl}
                    onChange={(e) => setManualUrl(e.target.value)}
                    className="w-full px-4 py-2.5 text-sm bg-neutral-50 border border-neutral-300 rounded-lg focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#C2C944]"
                  />
                </div>
              </div>

              <div>
                <label
                  htmlFor="manual-topic-notes"
                  className="block text-xs font-bold text-neutral-700 uppercase tracking-wide mb-1"
                >
                  Source Notes / Talking Points *
                </label>
                <textarea
                  id="manual-topic-notes"
                  name="notes"
                  rows={4}
                  required
                  placeholder="Paste key takeaways, research abstract, or creator talking points..."
                  value={manualText}
                  onChange={(e) => setManualText(e.target.value)}
                  className="w-full px-4 py-2.5 text-sm bg-neutral-50 border border-neutral-300 rounded-lg focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#C2C944]"
                />
              </div>

              <button
                type="submit"
                disabled={submitting}
                className="w-full py-3 bg-[#C2C944] hover:bg-[#B5BC38] text-[#1A1A1A] font-semibold text-sm rounded-lg shadow-sm transition disabled:opacity-50 flex items-center justify-center space-x-2 cursor-pointer"
              >
                <PlusCircle className="w-4 h-4" />
                <span>{submitting ? "Saving & Opening Studio..." : "Save & Use Topic"}</span>
              </button>
            </form>
          </div>
        )}

        {/* Tab 2: Curated Picks (Top 12 ranked teachable topics + server search) */}
        {activeTab === "feeds" && (
          <div className="space-y-4 mb-8">
            {/* Search Bar & Refresh Action */}
            <div className="bg-white p-3.5 rounded-xl border border-neutral-200 shadow-sm space-y-2">
              <div className="flex flex-col sm:flex-row items-center justify-between gap-3">
                <div className="relative w-full sm:w-80">
                  <Search className="w-4 h-4 text-neutral-400 absolute left-3 top-2.5" />
                  <input
                    type="text"
                    aria-label="Search indexed topics"
                    placeholder="Search all indexed topics..."
                    value={searchQuery}
                    onChange={(e) => setSearchQuery(e.target.value)}
                    className="w-full pl-9 pr-8 py-1.5 text-sm bg-neutral-50 border border-neutral-200 rounded-lg focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#C2C944]"
                  />
                  {searchQuery && (
                    <button
                      type="button"
                      onClick={() => setSearchQuery("")}
                      aria-label="Clear search"
                      className="absolute right-2.5 top-2 text-neutral-400 hover:text-neutral-700 cursor-pointer"
                    >
                      <X className="w-4 h-4" />
                    </button>
                  )}
                </div>

                <div className="flex items-center space-x-3 w-full sm:w-auto justify-between sm:justify-end">
                  <span className="text-xs text-neutral-600 font-medium">
                    {loading && topics.length === 0
                      ? "Loading..."
                      : searchQuery.trim()
                        ? `Top ${topics.length} matches`
                        : `Top ${topics.length} curated picks`}
                  </span>

                  <button
                    type="button"
                    onClick={handleFetchTopics}
                    disabled={loading || fetchingFeeds}
                    className="flex items-center space-x-1.5 px-3.5 py-1.5 bg-neutral-100 hover:bg-neutral-200 text-neutral-800 rounded-lg text-xs font-semibold transition disabled:opacity-50 cursor-pointer"
                  >
                    <RefreshCw className={`w-3.5 h-3.5 ${fetchingFeeds ? "animate-spin" : ""}`} />
                    <span>{fetchingFeeds ? "Refreshing..." : "Refresh Picks"}</span>
                  </button>
                </div>
              </div>

              <p className="text-[11px] text-neutral-500">
                Ranked for teachability, concrete metrics, and source diversity across arXiv &amp; OpenAI. Search above to query all indexed topics.
              </p>
            </div>

            {fetchingFeeds && (
              <div className="bg-sky-50 border border-sky-200 rounded-xl px-4 py-3 text-xs text-sky-900 flex items-center space-x-2.5">
                <Loader2 className="w-4 h-4 animate-spin text-sky-600 flex-shrink-0" />
                <span>
                  Fetching live RSS feeds and ranking top picks — this can take 20–40 seconds.
                </span>
              </div>
            )}

            {fetchStatus && !fetchingFeeds && (
              <div className="bg-emerald-50 border border-emerald-200 rounded-xl px-4 py-2.5 text-xs text-emerald-900 flex items-center justify-between gap-2">
                <div className="flex items-center space-x-2">
                  <CheckCircle2 className="w-4 h-4 text-emerald-600 flex-shrink-0" />
                  <span>{fetchStatus}</span>
                </div>
                <button
                  type="button"
                  onClick={() => setFetchStatus(null)}
                  aria-label="Dismiss status"
                  className="text-emerald-700 hover:text-emerald-950 p-0.5 cursor-pointer"
                >
                  <X className="w-3.5 h-3.5" />
                </button>
              </div>
            )}

            {/* Curated Picks List */}
            {loading && topics.length === 0 ? (
              <div className="bg-white p-10 rounded-xl text-center text-neutral-600 border border-neutral-200">
                <Loader2 className="w-7 h-7 animate-spin mx-auto mb-3 text-neutral-500" />
                <p className="font-medium text-neutral-800">Loading curated picks...</p>
                <p className="text-xs text-neutral-500 mt-1">
                  First load on free-tier hosting can take 15–30 seconds while the backend wakes up.
                </p>
              </div>
            ) : topics.length === 0 ? (
              <div className="bg-white p-10 rounded-xl text-center text-neutral-500 border border-neutral-200">
                <FileText className="w-8 h-8 mx-auto mb-2 text-neutral-400" />
                <p className="font-medium text-neutral-700">No matching picks found.</p>
                <p className="text-xs text-neutral-500 mt-1">
                  {searchQuery.trim()
                    ? 'Try clearing your search query or switch to "Write My Own Topic".'
                    : 'Click "Refresh Picks" to pull latest feeds or switch to "Write My Own Topic".'}
                </p>
              </div>
            ) : (
              topics.map((item) => {
                const isSelected = selectedTopicId === item.id;
                const displayExcerpt = cleanTopicExcerpt(item.excerpt);
                return (
                  <div
                    key={item.id}
                    onClick={() => handleSelectTopic(item)}
                    className={`p-4 md:p-5 rounded-xl border cursor-pointer transition-all ${
                      isSelected
                        ? "bg-white border-[#C2C944] ring-2 ring-[#C2C944]/50 shadow-sm"
                        : "bg-white/95 border-neutral-200 hover:border-neutral-300 hover:bg-white"
                    }`}
                  >
                    <div className="flex items-start justify-between gap-4">
                      <div className="flex items-start space-x-3.5 flex-1 min-w-0">
                        {/* Single-selection radio indicator */}
                        <div className="pt-0.5 flex-shrink-0">
                          <div
                            className={`w-5 h-5 rounded-full border flex items-center justify-center transition-colors ${
                              isSelected
                                ? "border-[#8B921F] bg-[#C2C944]"
                                : "border-neutral-300 bg-white"
                            }`}
                          >
                            {isSelected && (
                              <div className="w-2 h-2 rounded-full bg-[#1A1A1A]" />
                            )}
                          </div>
                        </div>

                        <div className="flex-1 min-w-0">
                          <h2 className="text-base font-semibold text-neutral-900 leading-snug">
                            {item.title}
                          </h2>

                          {displayExcerpt && (
                            <p className="text-xs text-neutral-600 mt-1.5 line-clamp-2 leading-relaxed">
                              {displayExcerpt}
                            </p>
                          )}

                          <div className="flex flex-wrap items-center gap-2 mt-2.5 text-xs text-neutral-500">
                            <span className="capitalize px-2 py-0.5 bg-neutral-100 rounded text-neutral-700 font-medium">
                              {item.category || "General"}
                            </span>
                            {item.teachability && (
                              <span
                                title={item.teachability_reason || undefined}
                                className={`px-2 py-0.5 rounded font-semibold ${
                                  item.teachability === "ready"
                                    ? "bg-emerald-50 text-emerald-700"
                                    : item.teachability === "weak"
                                      ? "bg-amber-50 text-amber-700"
                                      : "bg-red-50 text-red-700"
                                }`}
                              >
                                {item.teachability === "ready"
                                  ? "Good to teach"
                                  : item.teachability === "weak"
                                    ? "Weak for teaching"
                                    : "Needs notes"}
                              </span>
                            )}
                            <span>Source: {item.source}</span>
                            {item.url && item.url.startsWith("http") && (
                              <a
                                href={item.url}
                                target="_blank"
                                rel="noopener noreferrer"
                                onClick={(e) => e.stopPropagation()}
                                className="text-neutral-600 hover:text-neutral-900 inline-flex items-center font-medium"
                              >
                                <span>Link</span>
                                <ExternalLink className="w-3 h-3 ml-0.5" />
                              </a>
                            )}
                          </div>
                        </div>
                      </div>

                      {isSelected && (
                        <span className="text-xs font-bold text-[#1A1A1A] bg-[#E8EC9A] px-3 py-1 rounded-full flex-shrink-0">
                          Selected
                        </span>
                      )}
                    </div>
                  </div>
                );
              })
            )}
          </div>
        )}

        {/* Selected Topic Sticky Footer Bar (Curated Picks tab only so it never covers the manual form) */}
        {selectedTopic && activeTab === "feeds" && (
          <div className="fixed bottom-0 left-0 right-0 bg-white border-t border-neutral-200 py-3.5 px-4 sm:px-6 shadow-xl z-30">
            <div className="max-w-4xl mx-auto flex flex-col sm:flex-row items-stretch sm:items-center justify-between gap-3 sm:gap-4">
              <div className="flex items-start sm:items-center space-x-3 min-w-0 flex-1">
                <CheckCircle2 className="w-5 h-5 text-[#8B921F] flex-shrink-0 mt-0.5 sm:mt-0" />
                <div className="min-w-0 flex-1">
                  <p className="text-[11px] font-bold text-neutral-500 uppercase tracking-wider">
                    Selected Topic
                  </p>
                  <p className="text-sm font-semibold text-neutral-900 truncate">
                    {selectedTopic.title}
                  </p>
                  {selectedTopic.teachability && selectedTopic.teachability !== "ready" && (
                    <p
                      className={`text-xs mt-0.5 ${selectedTopic.teachability === "blocked" ? "text-red-700" : "text-amber-700"}`}
                    >
                      {selectedTopic.teachability_reason}
                      {selectedTopic.teachability === "weak" ? " You can still use it." : ""}
                    </p>
                  )}
                </div>
              </div>

              <button
                type="button"
                data-testid="proceed-to-studio-btn"
                disabled={selectedTopic.teachability === "blocked"}
                onClick={() => {
                  if (selectedTopic) {
                    onProceed(selectedTopic);
                  }
                }}
                className="w-full sm:w-auto px-6 py-2.5 bg-[#C2C944] hover:bg-[#B5BC38] text-[#1A1A1A] font-semibold text-sm rounded-lg shadow transition flex items-center justify-center space-x-2 cursor-pointer flex-shrink-0 disabled:bg-neutral-200 disabled:text-neutral-500 disabled:shadow-none disabled:cursor-not-allowed"
              >
                <span>Proceed to Script Studio</span>
                <ArrowRight className="w-4 h-4" />
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
