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
  Sparkles,
  Gamepad2,
  Scissors,
} from "lucide-react";
import {
  TopicItem,
  getTopics,
  fetchTopics,
  createManualTopic,
  selectTopic,
  ManualTopicRequest,
  GamingInputs,
  GamingSubmode,
  RankTier,
} from "../lib/api";

interface TopicSelectionScreenProps {
  contentStrategy: "education" | "gaming" | "clipper";
  onStrategyChange?: (strategy: "education" | "clipper") => void;
  onProceed: (selectedTopic: TopicItem, gamingInputs?: GamingInputs) => void;
  onBack: () => void;
}

const ITEMS_PER_PAGE = 10;

export function TopicSelectionScreen({
  contentStrategy,
  onStrategyChange,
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

  // Manual topic form state (Education)
  const [manualTitle, setManualTitle] = useState("");
  const [manualText, setManualText] = useState("");
  const [manualUrl, setManualUrl] = useState("");
  const [manualCategory, setManualCategory] = useState(
    contentStrategy === "gaming" ? "gaming" : "concept"
  );

  // Structured Gaming inputs state (Gaming & Esports)
  const [gameTitle, setGameTitle] = useState("");
  const [submode, setSubmode] = useState<GamingSubmode>("patch_notes");
  const [patchVersion, setPatchVersion] = useState("");
  const [clipTimestamp, setClipTimestamp] = useState("");
  const [rankTier, setRankTier] = useState<RankTier>("ranked_climber");
  const [gamingSource, setGamingSource] = useState("");
  const [hotTakeAngle, setHotTakeAngle] = useState("");
  const [currentGamingInputs, setCurrentGamingInputs] = useState<GamingInputs | null>(null);

  // Gaming validation checks
  const isGameTitleValid = gameTitle.trim().length >= 2 && gameTitle.trim().length <= 60;
  const isSourceValid = gamingSource.trim().length >= 20;
  const isPatchVersionValid = submode !== "patch_notes" || patchVersion.trim().length > 0;
  const isClipTimestampValid = submode !== "clutch_breakdown" || clipTimestamp.trim().length > 0;
  const isHotTakeValid = !hotTakeAngle || hotTakeAngle.length <= 160;

  const isGamingFormValid =
    isGameTitleValid &&
    isSourceValid &&
    isPatchVersionValid &&
    isClipTimestampValid &&
    isHotTakeValid;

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

  function getGamingInputsForTopic(topicItem: TopicItem): GamingInputs {
    if (currentGamingInputs) return currentGamingInputs;
    return {
      game_title: topicItem.title.includes(":")
        ? topicItem.title.split(":")[0].trim().slice(0, 60)
        : topicItem.title.slice(0, 30),
      submode: "meta_shift",
      source_material:
        topicItem.excerpt && topicItem.excerpt.length >= 20
          ? topicItem.excerpt
          : `${topicItem.title}: Detailed tactical meta breakdown and gameplay analysis notes.`,
      target_rank_tier: "ranked_climber",
    };
  }

  async function handleCreateGaming(e: React.FormEvent) {
    e.preventDefault();
    if (!isGamingFormValid) {
      if (!isGameTitleValid) setError("Game title must be between 2 and 60 characters");
      else if (!isSourceValid) setError("Source material must be at least 20 characters");
      else if (!isPatchVersionValid) setError("Patch version is required for Patch Notes submode");
      else if (!isClipTimestampValid) setError("Clip timestamp is required for Clutch Breakdown submode");
      return;
    }

    setSubmitting(true);
    setError(null);

    const inputs: GamingInputs = {
      game_title: gameTitle.trim(),
      submode,
      patch_version: submode === "patch_notes" ? patchVersion.trim() : null,
      clip_source_timestamp: submode === "clutch_breakdown" ? clipTimestamp.trim() : null,
      target_rank_tier: rankTier,
      source_material: gamingSource.trim(),
      hot_take_angle: hotTakeAngle.trim() || null,
    };

    const titlePrefix = `[${gameTitle.trim()}]`;
    const titleSuffix =
      submode === "patch_notes"
        ? `${patchVersion.trim()} Breakdown`
        : submode === "clutch_breakdown"
        ? `Clutch Breakdown (${clipTimestamp.trim()})`
        : "Meta Shift Analysis";
    const generatedTitle = hotTakeAngle.trim()
      ? `${titlePrefix} ${hotTakeAngle.trim()}`
      : `${titlePrefix} ${titleSuffix}`;

    const payload: ManualTopicRequest = {
      title: generatedTitle,
      raw_text: gamingSource.trim(),
      category: "gaming",
    };

    try {
      const created = await createManualTopic(payload);
      setSelectedTopicId(created.id);
      await selectTopic(created.id);
      setCurrentGamingInputs(inputs);
      setTopics((prev) => [created, ...prev.filter((t) => t.id !== created.id)]);
      onProceed(created, inputs);
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : String(err);
      setError(msg || "Failed to save gaming topic");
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
    contentStrategy === "education" ? "AI & Tech Education" : "YouTube Clipper";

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
        <div className="text-center mb-6">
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

        {/* Clean Segmented Track Switcher */}
        <div className="flex justify-center mb-8">
          <div className="bg-white/95 p-1.5 rounded-xl border border-neutral-300 shadow-sm flex items-center space-x-2">
            <button
              type="button"
              data-testid="track-switcher-education"
              onClick={() => onStrategyChange && onStrategyChange("education")}
              className={`flex items-center space-x-2 px-5 py-2.5 rounded-lg text-sm font-semibold transition cursor-pointer ${
                contentStrategy === "education"
                  ? "bg-[#C2C944] text-white shadow-sm"
                  : "text-neutral-700 hover:text-neutral-900 hover:bg-neutral-100"
              }`}
            >
              <Sparkles className="w-4 h-4" />
              <span>AI & Tech Education</span>
            </button>

            <button
              type="button"
              data-testid="track-switcher-clipper"
              onClick={() => onStrategyChange && onStrategyChange("clipper")}
              className={`flex items-center space-x-2 px-5 py-2.5 rounded-lg text-sm font-semibold transition cursor-pointer ${
                contentStrategy === "clipper"
                  ? "bg-[#C2C944] text-white shadow-sm"
                  : "text-neutral-700 hover:text-neutral-900 hover:bg-neutral-100"
              }`}
            >
              <Scissors className="w-4 h-4" />
              <span>YouTube Clipper</span>
            </button>
          </div>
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
            {false ? (
              /* Gaming Structured Inputs Form */
              <form onSubmit={handleCreateGaming} className="space-y-4">
                <div className="flex items-center justify-between pb-3 border-b border-neutral-100 mb-2">
                  <div className="flex items-center space-x-2">
                    <Gamepad2 className="w-5 h-5 text-rose-500" />
                    <h3 className="text-sm font-bold uppercase tracking-wider text-neutral-900">
                      Gaming & Esports Structured Inputs
                    </h3>
                  </div>
                  <span className="text-xs bg-rose-50 text-rose-700 font-semibold px-2.5 py-1 rounded-full border border-rose-200">
                    Lane 0 Contracts Grounded
                  </span>
                </div>

                {/* Game Title */}
                <div>
                  <div className="flex items-center justify-between mb-1">
                    <label className="block text-xs font-bold text-neutral-700 uppercase tracking-wide">
                      Game Title * (2–60 chars)
                    </label>
                    <span className="text-[11px] text-neutral-400 font-mono">
                      {gameTitle.trim().length}/60
                    </span>
                  </div>
                  <input
                    type="text"
                    data-testid="gaming-game-title"
                    placeholder="e.g. Valorant, Apex Legends, League of Legends, BGMI..."
                    value={gameTitle}
                    onChange={(e) => setGameTitle(e.target.value)}
                    className="w-full px-4 py-2.5 text-sm bg-neutral-50 border border-neutral-300 rounded-lg focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#C2C944]"
                  />
                  {gameTitle.length > 0 && !isGameTitleValid && (
                    <p className="text-red-500 text-xs mt-1">
                      Game Title must be between 2 and 60 characters.
                    </p>
                  )}
                </div>

                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  {/* Submode Selector */}
                  <div>
                    <label className="block text-xs font-bold text-neutral-700 uppercase tracking-wide mb-1">
                      Submode *
                    </label>
                    <select
                      data-testid="gaming-submode"
                      value={submode}
                      onChange={(e) => setSubmode(e.target.value as GamingSubmode)}
                      className="w-full px-3.5 py-2.5 text-sm bg-neutral-50 border border-neutral-300 rounded-lg focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#C2C944]"
                    >
                      <option value="patch_notes">Patch Notes (Requires Patch Version)</option>
                      <option value="meta_shift">Meta Shift (Weapon / Agent Tier Shifts)</option>
                      <option value="clutch_breakdown">Clutch Breakdown (Requires Clip Timestamp)</option>
                    </select>
                  </div>

                  {/* Target Rank Tier */}
                  <div>
                    <label className="block text-xs font-bold text-neutral-700 uppercase tracking-wide mb-1">
                      Target Rank Tier *
                    </label>
                    <select
                      data-testid="gaming-rank-tier"
                      value={rankTier}
                      onChange={(e) => setRankTier(e.target.value as RankTier)}
                      className="w-full px-3.5 py-2.5 text-sm bg-neutral-50 border border-neutral-300 rounded-lg focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#C2C944]"
                    >
                      <option value="casual">Casual (Quick takeaways & broad changes)</option>
                      <option value="ranked_climber">Ranked Climber (Meta edges, counters & micro-decisions)</option>
                      <option value="competitive_esports">Competitive Esports (Pro tier & clutch frame analysis)</option>
                    </select>
                  </div>
                </div>

                {/* Conditional Field: Patch Version (shown & required when submode === 'patch_notes') */}
                {submode === "patch_notes" && (
                  <div>
                    <label className="block text-xs font-bold text-neutral-700 uppercase tracking-wide mb-1">
                      Patch Version * (e.g. Patch 9.08)
                    </label>
                    <input
                      type="text"
                      data-testid="gaming-patch-version"
                      placeholder="e.g. Patch 9.08 or Update 14.2"
                      value={patchVersion}
                      onChange={(e) => setPatchVersion(e.target.value)}
                      className="w-full px-4 py-2.5 text-sm bg-neutral-50 border border-neutral-300 rounded-lg focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#C2C944]"
                    />
                    {!patchVersion.trim() && (
                      <p className="text-amber-600 text-xs mt-1">
                        Patch version is required when analyzing patch notes.
                      </p>
                    )}
                  </div>
                )}

                {/* Conditional Field: Clip VOD Timestamp (shown & required when submode === 'clutch_breakdown') */}
                {submode === "clutch_breakdown" && (
                  <div>
                    <label className="block text-xs font-bold text-neutral-700 uppercase tracking-wide mb-1">
                      Clip VOD Timestamp * (e.g. 01:14-01:32)
                    </label>
                    <input
                      type="text"
                      data-testid="gaming-clip-timestamp"
                      placeholder="e.g. 01:14-01:32 or 12:45-13:10"
                      value={clipTimestamp}
                      onChange={(e) => setClipTimestamp(e.target.value)}
                      className="w-full px-4 py-2.5 text-sm bg-neutral-50 border border-neutral-300 rounded-lg focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#C2C944]"
                    />
                    {!clipTimestamp.trim() && (
                      <p className="text-amber-600 text-xs mt-1">
                        Clip timestamp range is required for clutch play-by-play breakdown.
                      </p>
                    )}
                  </div>
                )}

                {/* Source Notes / Patch Excerpt / Play-by-Play (min 20 chars) */}
                <div>
                  <div className="flex items-center justify-between mb-1">
                    <label className="block text-xs font-bold text-neutral-700 uppercase tracking-wide">
                      Source Notes / Patch Excerpt / Play-by-Play * (min 20 chars)
                    </label>
                    <span
                      className={`text-[11px] font-mono ${
                        gamingSource.trim().length >= 20 ? "text-green-600" : "text-amber-600"
                      }`}
                    >
                      {gamingSource.trim().length} chars (min 20)
                    </span>
                  </div>
                  <textarea
                    rows={4}
                    data-testid="gaming-source-material"
                    placeholder="Paste official patch excerpts, stat changes (e.g. 'Damage reduced from 45 -> 38, reload time increased by 0.4s'), or timestamped clutch action notes..."
                    value={gamingSource}
                    onChange={(e) => setGamingSource(e.target.value)}
                    className="w-full px-4 py-2.5 text-sm bg-neutral-50 border border-neutral-300 rounded-lg focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#C2C944]"
                  />
                  {gamingSource.length > 0 && !isSourceValid && (
                    <p className="text-amber-600 text-xs mt-1">
                      Source notes must be at least 20 characters (current: {gamingSource.trim().length}).
                    </p>
                  )}
                </div>

                {/* Hot Take Angle (optional, max 160 chars) */}
                <div>
                  <div className="flex items-center justify-between mb-1">
                    <label className="block text-xs font-bold text-neutral-700 uppercase tracking-wide">
                      Hot Take Angle (Optional, max 160 chars)
                    </label>
                    <span className="text-[11px] text-neutral-400 font-mono">
                      {hotTakeAngle.length}/160
                    </span>
                  </div>
                  <input
                    type="text"
                    data-testid="gaming-hot-take"
                    placeholder="e.g. Phantom is officially dead in high elo after this hidden recoil change..."
                    value={hotTakeAngle}
                    onChange={(e) => setHotTakeAngle(e.target.value)}
                    className="w-full px-4 py-2.5 text-sm bg-neutral-50 border border-neutral-300 rounded-lg focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#C2C944]"
                  />
                  {hotTakeAngle.length > 160 && (
                    <p className="text-red-500 text-xs mt-1">
                      Hot Take Angle cannot exceed 160 characters.
                    </p>
                  )}
                </div>

                {/* Submit Action */}
                <button
                  type="submit"
                  data-testid="gaming-submit-btn"
                  disabled={!isGamingFormValid || submitting}
                  className="w-full py-3 bg-[#C2C944] hover:bg-[#B5BC38] text-white font-medium text-sm rounded-lg shadow-sm transition disabled:opacity-40 flex items-center justify-center space-x-2 cursor-pointer disabled:cursor-not-allowed"
                >
                  <PlusCircle className="w-4 h-4" />
                  <span>
                    {submitting ? "Saving & Preparing Studio..." : "Save & Use Gaming Topic"}
                  </span>
                </button>
              </form>
            ) : (
              <form onSubmit={handleCreateManual} className="space-y-4">
                <div>
                  <label className="block text-xs font-bold text-neutral-700 uppercase tracking-wide mb-1">
                    Topic Title *
                  </label>
                  <input
                    type="text"
                    placeholder="e.g. FlashAttention-3: Fast and Accurate Attention with FP8"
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
                      <option value="paper">Research Paper (ArXiv)</option>
                      <option value="concept">Core Architecture Concept</option>
                      <option value="repo">Open-Source Codebase</option>
                      <option value="release">Model Release</option>
                      <option value="tool">Developer Framework</option>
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
            )}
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
                data-testid="proceed-to-studio-btn"
                onClick={() => {
                  if (selectedTopic) {
                    onProceed(
                      selectedTopic,
                      contentStrategy === "gaming" ? getGamingInputsForTopic(selectedTopic) : undefined
                    );
                  }
                }}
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
