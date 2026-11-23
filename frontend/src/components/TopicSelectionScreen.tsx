"use client";

import React, { useEffect, useState, useMemo } from "react";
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
  ChevronRight,
  PenTool,
  Rss,
} from "lucide-react";
import {
  TopicItem,
  getTopics,
  fetchTopics,
  createManualTopic,
  selectTopic,
  ManualTopicRequest,
} from "../lib/api";

interface TopicSelectionScreenProps {
  contentStrategy: "education" | "gaming";
  onProceed: (selectedTopic: TopicItem) => void;
  onBack: () => void;
}

const ITEMS_PER_PAGE = 10;

export function TopicSelectionScreen({
  contentStrategy,
  onProceed,
  onBack,
}: TopicSelectionScreenProps) {
  // Active sub-tab on the same screen: 'manual' vs 'feeds'
  const [activeTab, setActiveTab] = useState<"manual" | "feeds">("feeds");

  const [topics, setTopics] = useState<TopicItem[]>([]);
  const [selectedTopicId, setSelectedTopicId] = useState<string | null>(null);
  const [loading, setLoading] = useState<boolean>(false);
  const [submitting, setSubmitting] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  // Search and pagination state
  const [searchQuery, setSearchQuery] = useState("");
  const [currentPage, setCurrentPage] = useState(1);

  // Manual topic form state
  const [manualTitle, setManualTitle] = useState("");
  const [manualText, setManualText] = useState("");
  const [manualUrl, setManualUrl] = useState("");
  const [manualCategory, setManualCategory] = useState(
    contentStrategy === "gaming" ? "gaming" : "concept"
  );

  useEffect(() => {
    loadTopics();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [contentStrategy]);

  async function loadTopics() {
    setLoading(true);
    setError(null);
    try {
      const data = await getTopics(contentStrategy);
      const unique = Array.from(
        new Map(data.map((item) => [item.id, item])).values()
      );
      setTopics(unique);
      setCurrentPage(1);
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : String(err);
      setError(msg || "Failed to load topics");
    } finally {
      setLoading(false);
    }
  }

  async function handleFetchTopics() {
    setLoading(true);
    setError(null);
    try {
      const data = await fetchTopics(contentStrategy);
      const unique = Array.from(
        new Map(data.map((item) => [item.id, item])).values()
      );
      setTopics(unique);
      setCurrentPage(1);
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : String(err);
      setError(msg || "Failed to fetch candidate topics");
    } finally {
      setLoading(false);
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
      setError("Please provide a topic title");
      return;
    }
    if (!manualText.trim()) {
      setError("Please provide background notes or raw source text");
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
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : String(err);
      setError(msg || "Failed to save topic");
    } finally {
      setSubmitting(false);
    }
  }

  // Filter topics by search query
  const filteredTopics = useMemo(() => {
    if (!searchQuery.trim()) return topics;
    const q = searchQuery.toLowerCase().trim();
    return topics.filter(
      (t) =>
        t.title.toLowerCase().includes(q) ||
        (t.excerpt && t.excerpt.toLowerCase().includes(q)) ||
        (t.category && t.category.toLowerCase().includes(q))
    );
  }, [topics, searchQuery]);

  // Paginate filtered topics (capping DOM rendered cards to 10 items)
  const totalPages = Math.max(1, Math.ceil(filteredTopics.length / ITEMS_PER_PAGE));
  const paginatedTopics = useMemo(() => {
    const startIndex = (currentPage - 1) * ITEMS_PER_PAGE;
    return filteredTopics.slice(startIndex, startIndex + ITEMS_PER_PAGE);
  }, [filteredTopics, currentPage]);

  const selectedTopic = topics.find((t) => t.id === selectedTopicId) || null;

  const strategyLabel =
    contentStrategy === "education" ? "AI & Tech Education" : "Gaming & Esports";

  return (
    <div className="min-h-screen bg-[#D9D9D9] p-6 md:p-12 pb-28">
      {/* Top Navigation Bar */}
      <div className="max-w-4xl mx-auto flex items-center justify-between mb-8 pb-4 border-b border-neutral-300">
        <button
          onClick={onBack}
          className="flex items-center text-sm font-medium text-neutral-700 hover:text-neutral-900 transition-colors"
        >
          <ChevronLeft className="w-4 h-4 mr-1" />
          Change Strategy ({strategyLabel})
        </button>

        <div className="flex items-center space-x-2 text-xs font-semibold uppercase tracking-wider text-neutral-600">
          <span className="bg-white/80 px-3 py-1 rounded-full border border-neutral-300 shadow-sm">
            Strategy: {strategyLabel}
          </span>
        </div>
      </div>

      <div className="max-w-4xl mx-auto">
        {/* Screen Header */}
        <div className="text-center mb-8">
          <span className="text-xs font-bold uppercase tracking-wider text-neutral-600 bg-white/70 px-3.5 py-1.5 rounded-full border border-neutral-300 shadow-sm inline-block mb-3">
            Step 2 of 3: Topic Selection
          </span>
          <h2 className="text-3xl md:text-4xl font-normal text-[#1A1A1A] tracking-tight">
            Select or Add Your Topic
          </h2>
          <p className="text-neutral-700 text-sm md:text-base mt-2">
            Select 1 topic to create your video script.
          </p>
        </div>

        {error && (
          <div className="mb-6 p-4 bg-red-50 border border-red-200 rounded-lg flex items-start space-x-3 text-red-800 text-sm">
            <AlertCircle className="w-5 h-5 text-red-500 flex-shrink-0 mt-0.5" />
            <div>
              <p className="font-semibold">Notice</p>
              <p>{error}</p>
            </div>
          </div>
        )}

        {/* Tab Switcher: Write My Own Topic vs Browse Feeds */}
        <div className="flex justify-center mb-8">
          <div className="bg-white/90 p-1.5 rounded-xl border border-neutral-300 shadow-sm flex space-x-2">
            <button
              type="button"
              onClick={() => setActiveTab("feeds")}
              className={`flex items-center space-x-2 px-5 py-2.5 rounded-lg text-sm font-medium transition cursor-pointer ${
                activeTab === "feeds"
                  ? "bg-[#C2C944] text-white shadow-sm"
                  : "text-neutral-700 hover:text-neutral-900 hover:bg-neutral-100"
              }`}
            >
              <Rss className="w-4 h-4" />
              <span>Browse Feeds</span>
            </button>

            <button
              type="button"
              onClick={() => setActiveTab("manual")}
              className={`flex items-center space-x-2 px-5 py-2.5 rounded-lg text-sm font-medium transition cursor-pointer ${
                activeTab === "manual"
                  ? "bg-[#C2C944] text-white shadow-sm"
                  : "text-neutral-700 hover:text-neutral-900 hover:bg-neutral-100"
              }`}
            >
              <PenTool className="w-4 h-4" />
              <span>Write My Own Topic</span>
            </button>
          </div>
        </div>

        {/* Tab 1: Write My Own Topic Form */}
        {activeTab === "manual" && (
          <div className="bg-white rounded-xl shadow-sm border border-neutral-200 p-6 md:p-8 mb-8">
            <form onSubmit={handleCreateManual} className="space-y-4">
              <div>
                <label className="block text-xs font-bold text-neutral-700 uppercase tracking-wide mb-1">
                  Topic Title *
                </label>
                <input
                  type="text"
                  placeholder={
                    contentStrategy === "gaming"
                      ? "e.g. Weapon Tier List Breakdown: Why SMGs Dominate Season 14"
                      : "e.g. FlashAttention-3: Fast and Accurate Attention with FP8"
                  }
                  value={manualTitle}
                  onChange={(e) => setManualTitle(e.target.value)}
                  className="w-full px-4 py-2.5 text-sm bg-neutral-50 border border-neutral-300 rounded-lg focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#C2C944]"
                />
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div>
                  <label className="block text-xs font-bold text-neutral-700 uppercase tracking-wide mb-1">
                    Category
                  </label>
                  <select
                    value={manualCategory}
                    onChange={(e) => setManualCategory(e.target.value)}
                    className="w-full px-3.5 py-2.5 text-sm bg-neutral-50 border border-neutral-300 rounded-lg focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#C2C944]"
                  >
                    {contentStrategy === "gaming" ? (
                      <>
                        <option value="gaming">Gaming Meta & Tactics</option>
                        <option value="patch">Patch Notes & Updates</option>
                        <option value="esports">Esports Highlights</option>
                        <option value="speedrun">Speedrun Mechanics</option>
                      </>
                    ) : (
                      <>
                        <option value="paper">Research Paper (ArXiv)</option>
                        <option value="concept">Core Architecture Concept</option>
                        <option value="repo">Open-Source Codebase</option>
                        <option value="release">Model Release</option>
                        <option value="tool">Developer Framework</option>
                      </>
                    )}
                  </select>
                </div>

                <div>
                  <label className="block text-xs font-bold text-neutral-700 uppercase tracking-wide mb-1">
                    Reference URL (Optional)
                  </label>
                  <input
                    type="url"
                    placeholder="https://..."
                    value={manualUrl}
                    onChange={(e) => setManualUrl(e.target.value)}
                    className="w-full px-4 py-2.5 text-sm bg-neutral-50 border border-neutral-300 rounded-lg focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#C2C944]"
                  />
                </div>
              </div>

              <div>
                <label className="block text-xs font-bold text-neutral-700 uppercase tracking-wide mb-1">
                  Source Notes / Talking Points *
                </label>
                <textarea
                  rows={4}
                  placeholder="Paste key takeaways, research abstract, or creator talking points..."
                  value={manualText}
                  onChange={(e) => setManualText(e.target.value)}
                  className="w-full px-4 py-2.5 text-sm bg-neutral-50 border border-neutral-300 rounded-lg focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#C2C944]"
                />
              </div>

              <button
                type="submit"
                disabled={submitting}
                className="w-full py-3 bg-[#C2C944] hover:bg-[#B5BC38] text-white font-medium text-sm rounded-lg shadow-sm transition disabled:opacity-50 flex items-center justify-center space-x-2 cursor-pointer"
              >
                <PlusCircle className="w-4 h-4" />
                <span>{submitting ? "Saving..." : "Save & Use Topic"}</span>
              </button>
            </form>
          </div>
        )}

        {/* Tab 2: Browse Feeds (With Search + 10-Item Pagination) */}
        {activeTab === "feeds" && (
          <div className="space-y-4 mb-8">
            {/* Search Bar & Refresh Action */}
            <div className="flex flex-col sm:flex-row items-center justify-between gap-3 bg-white p-3.5 rounded-xl border border-neutral-200 shadow-sm">
              <div className="relative w-full sm:w-80">
                <Search className="w-4 h-4 text-neutral-400 absolute left-3 top-3" />
                <input
                  type="text"
                  placeholder="Search topic titles..."
                  value={searchQuery}
                  onChange={(e) => {
                    setSearchQuery(e.target.value);
                    setCurrentPage(1);
                  }}
                  className="w-full pl-9 pr-3.5 py-1.5 text-sm bg-neutral-50 border border-neutral-200 rounded-lg focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#C2C944]"
                />
              </div>

              <div className="flex items-center space-x-3 w-full sm:w-auto justify-between sm:justify-end">
                <span className="text-xs text-neutral-600 font-medium">
                  {filteredTopics.length} available
                </span>

                <button
                  onClick={handleFetchTopics}
                  disabled={loading}
                  className="flex items-center space-x-1.5 px-3.5 py-1.5 bg-neutral-100 hover:bg-neutral-200 text-neutral-800 rounded-lg text-xs font-semibold transition disabled:opacity-50 cursor-pointer"
                >
                  <RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`} />
                  <span>{loading ? "Fetching..." : "Fetch New"}</span>
                </button>
              </div>
            </div>

            {/* Topic Cards List (Capped to 10 per page) */}
            {paginatedTopics.length === 0 ? (
              <div className="bg-white p-10 rounded-xl text-center text-neutral-500 border border-neutral-200">
                <FileText className="w-8 h-8 mx-auto mb-2 text-neutral-400" />
                <p className="font-medium text-neutral-700">No matching topics found.</p>
                <p className="text-xs text-neutral-500 mt-1">
                  Try adjusting your search query or click "Write My Own Topic" above.
                </p>
              </div>
            ) : (
              paginatedTopics.map((item) => {
                const isSelected = selectedTopicId === item.id;
                return (
                  <div
                    key={item.id}
                    onClick={() => handleSelectTopic(item)}
                    className={`p-4 md:p-5 rounded-xl border cursor-pointer transition-all ${
                      isSelected
                        ? "bg-white border-[#C2C944] ring-2 ring-[#C2C944]/40 shadow-sm"
                        : "bg-white/95 border-neutral-200 hover:border-neutral-300 hover:bg-white"
                    }`}
                  >
                    <div className="flex items-start justify-between gap-4">
                      <div className="flex items-start space-x-3.5 flex-1">
                        {/* Single-selection radio indicator */}
                        <div className="pt-0.5">
                          <div
                            className={`w-5 h-5 rounded-full border flex items-center justify-center transition-colors ${
                              isSelected
                                ? "border-[#C2C944] bg-[#C2C944]"
                                : "border-neutral-300 bg-white"
                            }`}
                          >
                            {isSelected && (
                              <div className="w-2 h-2 rounded-full bg-white" />
                            )}
                          </div>
                        </div>

                        <div className="flex-1">
                          <h4 className="text-base font-semibold text-neutral-900 leading-snug">
                            {item.title}
                          </h4>

                          {item.excerpt && (
                            <p className="text-xs text-neutral-600 mt-1.5 line-clamp-2 leading-relaxed">
                              {item.excerpt}
                            </p>
                          )}

                          <div className="flex flex-wrap items-center gap-2 mt-2.5 text-xs text-neutral-500">
                            <span className="capitalize px-2 py-0.5 bg-neutral-100 rounded text-neutral-700 font-medium">
                              {item.category || "General"}
                            </span>
                            <span>Source: {item.source}</span>
                            {item.url && item.url.startsWith("http") && (
                              <a
                                href={item.url}
                                target="_blank"
                                rel="noopener noreferrer"
                                onClick={(e) => e.stopPropagation()}
                                className="text-neutral-500 hover:text-neutral-900 inline-flex items-center font-medium"
                              >
                                <span>Link</span>
                                <ExternalLink className="w-3 h-3 ml-0.5" />
                              </a>
                            )}
                          </div>
                        </div>
                      </div>

                      {isSelected && (
                        <span className="text-xs font-bold text-[#8B921F] bg-[#F5F7D0] px-3 py-1 rounded-full flex-shrink-0">
                          Selected
                        </span>
                      )}
                    </div>
                  </div>
                );
              })
            )}

            {/* Pagination Controls (10 items per page) */}
            {totalPages > 1 && (
              <div className="flex items-center justify-between bg-white px-4 py-2.5 rounded-xl border border-neutral-200 text-xs text-neutral-600">
                <span>
                  Showing {(currentPage - 1) * ITEMS_PER_PAGE + 1}–
                  {Math.min(currentPage * ITEMS_PER_PAGE, filteredTopics.length)} of{" "}
                  {filteredTopics.length} topics
                </span>

                <div className="flex items-center space-x-2">
                  <button
                    onClick={() => setCurrentPage((p) => Math.max(p - 1, 1))}
                    disabled={currentPage === 1}
                    className="p-1.5 rounded hover:bg-neutral-100 disabled:opacity-30 cursor-pointer"
                  >
                    <ChevronLeft className="w-4 h-4" />
                  </button>

                  <span className="font-semibold px-2">
                    {currentPage} / {totalPages}
                  </span>

                  <button
                    onClick={() => setCurrentPage((p) => Math.min(p + 1, totalPages))}
                    disabled={currentPage === totalPages}
                    className="p-1.5 rounded hover:bg-neutral-100 disabled:opacity-30 cursor-pointer"
                  >
                    <ChevronRight className="w-4 h-4" />
                  </button>
                </div>
              </div>
            )}
          </div>
        )}

        {/* Selected Topic Sticky Footer Bar */}
        {selectedTopic && (
          <div className="fixed bottom-0 left-0 right-0 bg-white border-t border-neutral-200 py-4 px-6 shadow-xl z-30">
            <div className="max-w-4xl mx-auto flex flex-col sm:flex-row items-center justify-between gap-4">
              <div className="flex items-center space-x-3 truncate">
                <CheckCircle2 className="w-5 h-5 text-[#8B921F] flex-shrink-0" />
                <div className="truncate max-w-lg">
                  <p className="text-[11px] font-bold text-neutral-500 uppercase tracking-wider">
                    Selected Topic
                  </p>
                  <p className="text-sm font-semibold text-neutral-900 truncate">
                    {selectedTopic.title}
                  </p>
                </div>
              </div>

              <button
                onClick={() => onProceed(selectedTopic)}
                className="w-full sm:w-auto px-6 py-2.5 bg-[#C2C944] hover:bg-[#B5BC38] text-white font-semibold text-sm rounded-lg shadow transition flex items-center justify-center space-x-2 cursor-pointer flex-shrink-0"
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
