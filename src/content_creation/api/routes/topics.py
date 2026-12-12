"""Topic ingestion, listing, and single-selection routes."""

import logging
import re
from typing import Any, Dict, List, Optional, Tuple

from fastapi import APIRouter, Depends, HTTPException, status

from content_creation.api.dependencies import get_service_client
from content_creation.api.schemas import (
    ManualTopicRequest,
    SelectTopicRequest,
    TopicItemSchema,
)
from content_creation.models.topic import TopicCategory
from content_creation.tracks.education.teachability import assess_topic
from content_creation.ui.services.client import ServiceClient

logger = logging.getLogger("content_creation.api.topics")
router = APIRouter()

_METRIC_CUE_RE = re.compile(
    r"\b\d+(?:\.\d+)?\s?(?:x|%|ms|gb|mb|tb|fps)\b", re.IGNORECASE
)


GAMING_CANDIDATE_TOPICS: List[TopicItemSchema] = [
    TopicItemSchema(
        id="gaming_meta_tier_list",
        title="Season Meta Shift: Why High-Elo Players Dropped Top-Tier SMGs",
        source="gaming_clips",
        category="gaming",
        excerpt="Patch 14.2 rebalanced damage falloff curves, making burst rifles dominate medium-range engagements in competitive queues.",
        priority_score=92.0,
        status="staged",
    ),
    TopicItemSchema(
        id="gaming_clutch_breakdown",
        title="1v4 Grand Finals Clutch: Crosshair Placement & Sound Cue Analysis",
        source="gaming_clips",
        category="gaming",
        excerpt="Frame-by-frame breakdown of how isolation duels and trigger discipline won round 24 on match point.",
        priority_score=89.0,
        status="staged",
    ),
    TopicItemSchema(
        id="gaming_speedrun_route",
        title="The Physics Glitch That Saved 42 Seconds in World Record Speedrun",
        source="gaming_clips",
        category="gaming",
        excerpt="Explaining the sub-pixel momentum preservation skip that revolutionized Any% speedrunning leaderboard times.",
        priority_score=86.0,
        status="staged",
    ),
    TopicItemSchema(
        id="gaming_patch_buffs",
        title="Hidden Patch Buffs: The Weapon Nobody Is Using That Shreds Armor",
        source="gaming_clips",
        category="gaming",
        excerpt="Undocumented projectile velocity changes that turned a niche sidearm into an S-tier secondary weapon.",
        priority_score=84.0,
        status="staged",
    ),
]


def _to_topic_schema(item: Any) -> TopicItemSchema:
    """Normalize raw topic item from storage/service into TopicItemSchema."""
    category = getattr(item, "category", None)
    category_value = getattr(category, "value", None)
    category_str = (
        str(category_value)
        if category_value is not None
        else (str(category) if category else "concept")
    )

    status_val = getattr(item, "status", None)
    status_value = getattr(status_val, "value", None)
    status_str = (
        str(status_value) if status_value is not None else str(status_val or "staged")
    )

    return TopicItemSchema(
        id=str(getattr(item, "id", "")),
        title=str(getattr(item, "title", "Untitled Topic")),
        source=str(getattr(item, "source", "manual")),
        url=getattr(item, "url", None),
        category=category_str,
        excerpt=getattr(item, "excerpt", None) or getattr(item, "raw_text", None),
        priority_score=getattr(item, "priority_score", None),
        status=status_str,
    )


def _published_sort_value(item: Any) -> str:
    raw = str(getattr(item, "published_at", "") or "").strip()
    return "" if not raw or raw.lower() == "unknown" else raw


def _rank_education_topics(
    entries: List[Tuple[TopicItemSchema, str]],
    diversify: bool,
) -> List[TopicItemSchema]:
    """Sort education topics by teachability, score, concrete metrics, and recency."""
    teach_order = {"ready": 0, "weak": 1, "blocked": 2}

    def _sort_key(
        pair: Tuple[TopicItemSchema, str],
    ) -> Tuple[int, int, float, int, str]:
        schema, published = pair
        t_rank = teach_order.get(schema.teachability or "weak", 1)
        is_manual = 1 if schema.source == "manual" else 0
        priority = float(schema.priority_score or 0.0)
        has_metric = (
            1 if _METRIC_CUE_RE.search(f"{schema.title} {schema.excerpt or ''}") else 0
        )
        # Negate descending numeric ranks so Python's ascending sort stays clean
        return (t_rank, -is_manual, -priority, -has_metric, "")

    # Pre-sort by published_at descending first (stable sort preserves recency ties)
    by_recency = sorted(entries, key=lambda pair: pair[1], reverse=True)
    ranked = [pair[0] for pair in sorted(by_recency, key=_sort_key)]

    if not diversify or len(ranked) <= 1:
        return ranked

    # Round-robin across sources within the "ready" tier so one high-volume feed
    # (e.g. arXiv) doesn't crowd out release/engineering sources in curated top-N.
    ready = [it for it in ranked if it.teachability == "ready"]
    rest = [it for it in ranked if it.teachability != "ready"]
    if len({it.source for it in ready}) <= 1:
        return ranked

    buckets: Dict[str, List[TopicItemSchema]] = {}
    for it in ready:
        buckets.setdefault(it.source, []).append(it)

    interleaved: List[TopicItemSchema] = []
    source_keys = list(buckets.keys())
    while any(buckets.values()):
        for src in source_keys:
            if buckets[src]:
                interleaved.append(buckets[src].pop(0))

    return interleaved + rest


@router.get(
    "",
    response_model=List[TopicItemSchema],
    status_code=status.HTTP_200_OK,
    summary="List deduplicated candidate topics",
)
def list_topics(
    strategy: Optional[str] = None,
    q: Optional[str] = None,
    limit: Optional[int] = None,
    client: ServiceClient = Depends(get_service_client),
) -> List[TopicItemSchema]:
    """Return deduplicated list of candidate topics across staged and scored storage."""
    seen_ids = set()
    results: List[TopicItemSchema] = []
    published_by_id: Dict[str, str] = {}

    # If gaming strategy is explicitly requested, include gaming candidate topics first
    if strategy and strategy.lower() == "gaming":
        for g_item in GAMING_CANDIDATE_TOPICS:
            seen_ids.add(g_item.id)
            results.append(g_item)

    try:
        scored = client.list_scored_topics() or []
        for item in scored:
            tid = getattr(item, "id", None)
            if tid and tid not in seen_ids:
                seen_ids.add(tid)
                published_by_id[str(tid)] = _published_sort_value(item)
                results.append(_to_topic_schema(item))
    except Exception as exc:
        logger.warning("Error reading scored topics: %s", exc)

    try:
        staged = client.list_staged_topics() or []
        for item in staged:
            tid = getattr(item, "id", None)
            if tid and tid not in seen_ids:
                seen_ids.add(tid)
                published_by_id[str(tid)] = _published_sort_value(item)
                results.append(_to_topic_schema(item))
    except Exception as exc:
        logger.warning("Error reading staged topics: %s", exc)

    # Strategy filtering
    if strategy:
        strat = strategy.lower().strip()
        if strat == "gaming":
            results = [
                it
                for it in results
                if it.category == "gaming"
                or any(
                    k in it.title.lower()
                    for k in (
                        "game",
                        "gaming",
                        "esports",
                        "meta",
                        "patch",
                        "clutch",
                        "speedrun",
                    )
                )
            ]
        elif strat == "education":
            results = [it for it in results if it.category != "gaming"]
            for it in results:
                it.teachability, it.teachability_reason = assess_topic(
                    it.title, it.excerpt, it.url
                )
            results = _rank_education_topics(
                [(it, published_by_id.get(it.id, "")) for it in results],
                diversify=bool(limit and not (q and q.strip())),
            )

    if q and q.strip():
        needle = q.lower().strip()
        results = [
            it
            for it in results
            if needle in it.title.lower()
            or (it.excerpt and needle in it.excerpt.lower())
            or (it.category and needle in it.category.lower())
            or (it.source and needle in it.source.lower())
        ]

    if limit is not None and limit > 0:
        results = results[:limit]

    return results


@router.post(
    "/fetch",
    response_model=List[TopicItemSchema],
    status_code=status.HTTP_200_OK,
    summary="Minimal automatic topic fetch",
)
def fetch_topics(
    strategy: Optional[str] = None,
    q: Optional[str] = None,
    limit: Optional[int] = None,
    client: ServiceClient = Depends(get_service_client),
) -> List[TopicItemSchema]:
    """Fetch candidate topics and return updated deduplicated topic list."""
    try:
        client.collect_topics()
    except Exception as exc:
        logger.warning("Automatic topic fetch encountered error: %s", exc)

    return list_topics(strategy=strategy, q=q, limit=limit, client=client)


@router.post(
    "/manual",
    response_model=TopicItemSchema,
    status_code=status.HTTP_201_CREATED,
    summary="Manually ingest a candidate topic",
)
def create_manual_topic(
    req: ManualTopicRequest,
    client: ServiceClient = Depends(get_service_client),
) -> TopicItemSchema:
    """Ingest a manual topic with title, raw context, and optional URL."""
    title = req.title.strip()
    raw_text = req.raw_text.strip()
    if not title:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Topic title cannot be empty",
        )
    if not raw_text:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Topic raw_text cannot be empty",
        )

    cat_map = {
        "paper": TopicCategory.PAPER,
        "repo": TopicCategory.REPO,
        "release": TopicCategory.RELEASE,
        "concept": TopicCategory.CONCEPT,
        "news": TopicCategory.NEWS,
        "tool": TopicCategory.TOOL,
    }
    category = cat_map.get((req.category or "concept").lower(), TopicCategory.CONCEPT)

    try:
        created_item = client.create_manual_topic(
            title=title,
            notes=raw_text,
            url=req.url or "",
            source_id="manual",
        )
        if category != TopicCategory.CONCEPT:
            created_item.category = category
            staged_dir = getattr(
                client.ctx.storage,
                "staged_dir",
                client.ctx.base_dir / "data" / "staged",
            )
            target_file = staged_dir / f"{created_item.id}.json"
            target_file.write_text(
                created_item.model_dump_json(indent=2), encoding="utf-8"
            )
    except Exception as exc:
        logger.warning("Failed to create manual topic: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Failed to create manual topic: {exc}",
        )

    return _to_topic_schema(created_item)


@router.post(
    "/select",
    status_code=status.HTTP_200_OK,
    summary="Enforce strict single-topic selection (max_selected = 1)",
)
def select_topic(
    req: SelectTopicRequest,
    client: ServiceClient = Depends(get_service_client),
) -> Dict[str, Any]:
    """Pin the single chosen topic, replacing any prior selection."""
    topic_id = req.topic_id.strip()
    if not topic_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="topic_id is required",
        )

    scored = client.get_scored_topic(topic_id)
    if not scored:
        # Check staged
        staged = client.ctx.storage.get_staged(topic_id)
        if not staged:
            g_match = next(
                (g for g in GAMING_CANDIDATE_TOPICS if g.id == topic_id), None
            )
            if g_match:
                from content_creation.models.topic import (
                    TopicCategory,
                    TopicItem,
                    TopicStatus,
                )

                staged_item = TopicItem(
                    id=g_match.id,
                    title=g_match.title,
                    source=g_match.source,
                    url=g_match.url or f"https://clips.gaming/{g_match.id}",
                    category=TopicCategory.CONCEPT,
                    raw_text=g_match.excerpt or g_match.title,
                    excerpt=g_match.excerpt,
                    status=TopicStatus.STAGED,
                    published_at="2026-11-22T00:00:00Z",
                )
                client.ctx.storage.save_staged(staged_item)
            else:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Topic '{topic_id}' not found in storage",
                )

    try:
        client.pin_production_topic(topic_id)
    except Exception as exc:
        logger.debug("Topic pinning fallback: %s", exc)

    return {
        "selected_topic_id": topic_id,
        "status": "selected",
        "max_selected": 1,
    }
