"""Service adapter layer for resolving backend services in Streamlit UI."""

from dotenv import load_dotenv

load_dotenv()  # Ensures .env is reliably loaded into process memory across direct subpage accesses

import hashlib
import logging
import os
import re
import sqlite3
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple, Union

import streamlit as st

logger = logging.getLogger(__name__)

from content_creation.application.asset_generation_service import AssetGenerationService
from content_creation.application.asset_review_service import AssetReviewService
from content_creation.application.brief_generation_service import BriefGenerationService
from content_creation.application.brief_review_service import BriefReviewService
from content_creation.application.collect_topics_service import CollectTopicsService
from content_creation.application.content_intelligence_service import (
    ContentIntelligenceService,
)
from content_creation.application.context import ApplicationContext
from content_creation.application.pipeline_run_service import PipelineRunService
from content_creation.application.score_topics_service import ScoreTopicsService
from content_creation.application.storyboard_review_service import (
    StoryboardReviewService,
)
from content_creation.application.storyboard_service import StoryboardService
from content_creation.models.topic import (
    TopicCategory,
    TopicItem,
    TopicMetadata,
    TopicStatus,
)
from content_creation.notifications.maintenance import NotificationMaintenanceService
from content_creation.notifications.service import NotificationService
from content_creation.notifications.sqlite_repository import (
    SQLiteNotificationRepository,
)

_GLOBAL_SCRIPT_RUN_CACHE: Dict[str, Dict[str, Any]] = {}


@dataclass(frozen=True)
class TimedServiceResult:
    """UI-facing wrapper for a backend service result and elapsed time."""

    result: Any
    duration_seconds: float
    used_fallback: bool = False
    fallback_reason: Optional[str] = None
    plugin_id: Optional[str] = None
    research_status: str = "offline_skipped"
    critique: Optional[Any] = None
    revision_count: int = 0
    storyboard: Optional[Any] = None
    telemetry: Optional[Dict[str, Any]] = None


@st.cache_resource
def ensure_database_initialized() -> bool:
    """Idempotently bootstrap all 6 subsystem schemas in content_factory.db once per application run."""
    from content_creation.platform.storage.database import (
        get_db_path,
        init_content_factory_db,
    )

    root_env = os.environ.get("CONTENT_FACTORY_ROOT")
    if root_env:
        data_dir = Path(root_env)
    else:
        data_dir = Path(__file__).resolve().parent.parent.parent.parent.parent
        if not (data_dir / "config").exists():
            data_dir = Path.cwd()

    target_db = get_db_path(data_dir)
    target_db.parent.mkdir(parents=True, exist_ok=True)

    required_tables = {"jobs", "locks", "events", "notifications", "metrics", "audit"}
    if target_db.exists():
        try:
            conn = sqlite3.connect(str(target_db))
            try:
                existing_tables: set[str] = {
                    str(row[0])
                    for row in conn.execute(
                        "SELECT name FROM sqlite_master WHERE type='table'"
                    )
                }
            finally:
                conn.close()
            if required_tables.issubset(existing_tables):
                return True
        except sqlite3.Error as exc:
            logger.warning(
                "Failed to inspect sqlite_master on %s, falling back to full init: %s",
                target_db,
                exc,
            )

    init_content_factory_db(target_db)
    return True


@st.cache_resource
def get_context() -> ApplicationContext:
    """Bootstraps and caches the ApplicationContext relative to the workspace root.

    Resolves two independent roots:
    - data_dir: Where mutable state lives (persistent disk on Render).
                 Controlled by CONTENT_FACTORY_ROOT env var.
    - source_dir: Where immutable source code lives (config/, prompts/).
                  Resolved from this script's location.
    """
    root_env = os.environ.get("CONTENT_FACTORY_ROOT")
    if root_env:
        data_dir = Path(root_env)
    else:
        # Walk up from the current script location to locate the package directory base
        data_dir = Path(__file__).resolve().parent.parent.parent.parent.parent
        if not (data_dir / "config").exists():
            data_dir = Path.cwd()

    source_dir = Path(__file__).resolve().parent.parent.parent.parent.parent

    return ApplicationContext.create(data_dir, source_dir=source_dir)


@st.cache_resource
def get_notification_db() -> sqlite3.Connection:
    """Bootstraps and caches the notification SQLite database connection."""
    from content_creation.platform.storage.database import (
        create_connection,
        get_db_path,
        init_content_factory_db,
    )

    root_env = os.environ.get("CONTENT_FACTORY_ROOT")
    if root_env:
        data_dir = Path(root_env)
    else:
        data_dir = Path(__file__).resolve().parent.parent.parent.parent.parent
        if not (data_dir / "config").exists():
            data_dir = Path.cwd()

    cf_db = get_db_path(data_dir)
    legacy_db = data_dir / "data" / "notifications.db"

    if cf_db.exists():
        target_db = cf_db
    elif legacy_db.exists():
        target_db = legacy_db
    else:
        init_content_factory_db(cf_db)
        target_db = cf_db

    return create_connection(target_db, timeout=10.0, check_same_thread=False)


def get_notification_service() -> NotificationService:
    """Returns a cached NotificationService instance."""
    conn = get_notification_db()
    repo = SQLiteNotificationRepository(conn)
    return NotificationService(repo)


def get_notification_maintenance() -> NotificationMaintenanceService:
    """Returns a cached NotificationMaintenanceService instance."""
    conn = get_notification_db()
    repo = SQLiteNotificationRepository(conn)
    return NotificationMaintenanceService(repo)


@st.cache_resource
def get_sse_infrastructure() -> Dict[str, Any]:
    """Deprecated: returns stub SSE infrastructure without starting background socket server."""
    return {
        "server": None,
        "manager": None,
        "publisher": None,
    }


def sanitize_video_cta(cta: Optional[str]) -> str:
    """Ensure CTA is video-native and free of carousel swipe/scroll instructions."""
    if not cta or not str(cta).strip():
        return "Follow for more breakdowns or drop a comment with your take."
    text = str(cta).strip()
    text = re.sub(
        r"(?i)swipe through the carousel( for [^,.]+)?",
        "Check the notes or drop a comment",
        text,
    )
    text = re.sub(r"(?i)swipe through[^,.]*", "Drop a comment with your take", text)
    text = re.sub(r"(?i)swipe left[^,.]*", "Save this video for later", text)
    text = re.sub(r"(?i)swipe to[^,.]*", "Follow for more", text)
    text = re.sub(r"(?i)swipe for[^,.]*", "Check the notes or follow for more", text)
    text = re.sub(r"(?i)next slide[^,.]*", "follow for more", text)
    text = re.sub(r"(?i)\bcarousel\b", "breakdown", text)
    if "swipe" in text.lower():
        text = "Drop a comment with your take or save this video for later."
    return text.strip()


# Validators for Education (ai_engineering) cache entries.
# Each validator attempts the same JSON extraction and Pydantic parse that the
# Education plugin uses so that any reply the plugin would reject is also
# rejected at cache read/write time.
# Applied ONLY when TieredLLMRunner.validate_education is True (set by
# execute_creative_chain for plugin_id == "ai_engineering").


def _strip_md_fence(text: str) -> str:
    """Remove optional markdown code fences, matching plugin._extract_json."""
    cleaned = text.strip()
    if cleaned.startswith("```json"):
        cleaned = cleaned[7:]
    elif cleaned.startswith("```"):
        cleaned = cleaned[3:]
    if cleaned.endswith("```"):
        cleaned = cleaned[:-3]
    return cleaned.strip()


def _education_role_validator(role: str) -> Optional[Callable[[str], bool]]:
    """Return a Pydantic-backed validator for the given Education role, or None.

    Returns None for any non-Education role (gaming, unknown) so those callers
    always pass validate=None to InferenceManager.generate.
    """
    import json as _json

    if role == "strategist":

        def _v(text: str) -> bool:
            try:
                from content_creation.tracks.education.models import StrategistOutput

                obj = _json.loads(_strip_md_fence(text))
                output = StrategistOutput(**obj)
                # AI Engineering strategists must return a source-backed angle.
                return bool(
                    output.teachable_point and output.angle and output.angle_evidence
                )
            except Exception:
                return False

        return _v

    if role == "writer":

        def _v(text: str) -> bool:
            try:
                from content_creation.tracks.education.models import WriterOutput

                obj = _json.loads(_strip_md_fence(text))
                return bool(WriterOutput(**obj).claim_ledger)
            except Exception:
                return False

        return _v

    if role == "director":

        def _v(text: str) -> bool:
            try:
                obj = _json.loads(_strip_md_fence(text))
                if not isinstance(obj, dict):
                    return False
                if "cues" in obj:
                    from content_creation.contracts.agency import (
                        DirectorStoryboardContract,
                    )

                    DirectorStoryboardContract(**obj)
                elif "scenes" in obj:
                    from content_creation.tracks.education.models import (
                        DirectorCueSheet,
                    )

                    DirectorCueSheet(**obj)
                else:
                    return False
                return True
            except Exception:
                return False

        return _v

    if role == "verifier":

        def _v(text: str) -> bool:
            try:
                from content_creation.tracks.education.models import VerifierOutput

                VerifierOutput(**_json.loads(_strip_md_fence(text)))
                return True
            except Exception:
                return False

        return _v

    if role == "strategist_critique":

        def _v(text: str) -> bool:
            try:
                obj = _json.loads(_strip_md_fence(text))
                if not isinstance(obj, dict):
                    return False
                # The plugin reads these numeric fields; both must be present and numeric.
                hook = obj.get("hook_tension_score", obj.get("hook_tension"))
                sentiment = obj.get("sentiment_summary")
                return hook is not None and sentiment is not None
            except Exception:
                return False

        return _v

    return None


class TieredLLMRunner:
    """Tiered LLM Runner routing Strategist/Writer to deep_thinking and Director to fast_execution."""

    def __init__(
        self,
        deep_manager: Optional[Any] = None,
        fast_manager: Optional[Any] = None,
        used_fallback: bool = False,
        fallback_reason: Optional[str] = None,
        validate_education: bool = False,
    ) -> None:
        self.deep_manager = deep_manager
        self.fast_manager = fast_manager
        self.used_fallback = used_fallback
        self.fallback_reason = fallback_reason
        self.validate_education = validate_education
        self.call_traces: List[Dict[str, Any]] = []

    @property
    def is_available(self) -> bool:
        return not self.used_fallback and (
            self.deep_manager is not None or self.fast_manager is not None
        )

    def __bool__(self) -> bool:
        return self.is_available

    def __iter__(self):
        runner_fn = None if self.used_fallback else self
        return iter((runner_fn, self.used_fallback, self.fallback_reason))

    def __call__(
        self,
        prompt: str,
        system_instruction: str = "",
        role: Optional[str] = None,
        **kwargs: Any,
    ) -> str:
        if self.used_fallback:
            raise RuntimeError(f"Live inference unavailable: {self.fallback_reason}")

        target_role = (role or "").strip().lower()
        if not target_role:
            lower_sys = system_instruction.lower()
            if "creative director" in lower_sys or "director" in lower_sys:
                target_role = "director"
            elif "script writer" in lower_sys or "writer" in lower_sys:
                target_role = "writer"
            elif "content strategist" in lower_sys or "strategist" in lower_sys:
                target_role = "strategist"
            else:
                target_role = "strategist"

        if target_role == "director":
            mgr = self.fast_manager
            task_type = "director_generation"
        else:
            mgr = self.deep_manager
            task_type = f"{target_role}_generation"

        if mgr is None:
            raise RuntimeError(
                f"Inference manager for '{target_role}' is not configured"
            )

        full_prompt = (
            f"System Instructions:\n{system_instruction}\n\nUser Input:\n{prompt}"
            if system_instruction
            else prompt
        )

        # Validate Education (ai_engineering) replies via Pydantic before caching.
        # For gaming and all other callers validate_education is False → validate=None.
        validate = (
            _education_role_validator(target_role) if self.validate_education else None
        )

        call_started = time.perf_counter()
        res = mgr.generate(prompt=full_prompt, task_type=task_type, validate=validate)
        call_elapsed = time.perf_counter() - call_started
        if res.success and res.text:
            raw_prompt_tok = getattr(res, "prompt_tokens", 0)
            raw_comp_tok = getattr(res, "completion_tokens", 0)
            p_tok = (
                int(raw_prompt_tok)
                if isinstance(raw_prompt_tok, (int, float)) and raw_prompt_tok > 0
                else max(1, len(full_prompt) // 4)
            )
            c_tok = (
                int(raw_comp_tok)
                if isinstance(raw_comp_tok, (int, float)) and raw_comp_tok > 0
                else max(1, len(res.text) // 4)
            )
            tokens_estimated = not (
                isinstance(raw_prompt_tok, (int, float))
                and raw_prompt_tok > 0
                and isinstance(raw_comp_tok, (int, float))
                and raw_comp_tok > 0
            )
            res_dur = getattr(res, "duration_seconds", 0.0)
            dur = (
                float(res_dur)
                if isinstance(res_dur, (int, float)) and res_dur > 0
                else call_elapsed
            )
            retries_val = getattr(res, "retries", 0)
            self.call_traces.append(
                {
                    "role": target_role,
                    "task_type": task_type,
                    "provider": str(getattr(res, "provider", "") or "unknown"),
                    "model": str(getattr(res, "model", "") or "unknown"),
                    "prompt_tokens": p_tok,
                    "completion_tokens": c_tok,
                    "total_tokens": p_tok + c_tok,
                    "tokens_estimated": tokens_estimated,
                    "duration_seconds": round(dur, 3),
                    "retries": (
                        int(retries_val) if isinstance(retries_val, (int, float)) else 0
                    ),
                    "cached": bool(getattr(res, "from_cache", False)),
                }
            )
            return res.text

        from content_creation.inference.models import (
            ErrorCategory,
            ProviderQuotaError,
            quota_error_message,
        )

        if (
            res.provider_error
            and res.provider_error.category == ErrorCategory.RATE_LIMIT
        ):
            raise ProviderQuotaError(quota_error_message(res.provider_error))

        err_msg = res.error or "Empty response received from provider"
        raise RuntimeError(f"Live LLM generation failed for {target_role}: {err_msg}")


def build_tiered_llm_runner(
    deep_manager: Optional[Any] = None,
    fast_manager: Optional[Any] = None,
    config_path: Optional[Union[Path, str]] = None,
) -> TieredLLMRunner:
    """Constructs a TieredLLMRunner routing Strategist & Writer to deep_thinking, Director to fast_execution.

    Returns:
        TieredLLMRunner instance which also unpacks cleanly as:
        runner_fn, used_fallback, fallback_reason = build_tiered_llm_runner()
    """
    if deep_manager is not None or fast_manager is not None:
        dm = deep_manager or fast_manager
        fm = fast_manager or deep_manager
        return TieredLLMRunner(
            deep_manager=dm, fast_manager=fm, used_fallback=False, fallback_reason=None
        )

    from content_creation.inference.credentials import resolve_credential

    gemini_key = resolve_credential("GEMINI_API_KEY")
    openrouter_key = resolve_credential("OPENROUTER_API_KEY")

    if not (gemini_key or openrouter_key):
        return TieredLLMRunner(
            deep_manager=None,
            fast_manager=None,
            used_fallback=True,
            fallback_reason="offline_no_api_key",
        )

    try:
        from content_creation.inference.manager import InferenceManager
        from content_creation.inference.models_config import (
            ModelTier,
            load_models_config,
            resolve_model,
        )

        cfg = load_models_config(config_path)
        deep_primary = resolve_model(
            ModelTier.DEEP_THINKING, require_live_key=True, config=cfg
        )
        fast_primary = resolve_model(
            ModelTier.FAST_EXECUTION, require_live_key=True, config=cfg
        )
        deep_fallback = cfg.tiers[ModelTier.DEEP_THINKING.value].fallback_model
        fast_fallback = cfg.tiers[ModelTier.FAST_EXECUTION.value].fallback_model

        def fallback_route(
            model: Optional[str], primary: str
        ) -> Tuple[Optional[str], Optional[str], Optional[str]]:
            """Route a configured fallback to the provider named by its model ID."""
            if not model or model == primary:
                return None, None, None
            if model.startswith("openrouter/"):
                if openrouter_key:
                    return (
                        "openrouter",
                        openrouter_key,
                        model.removeprefix("openrouter/"),
                    )
                return None, None, None
            return ("gemini", gemini_key, model) if gemini_key else (None, None, None)

        provider = "gemini" if gemini_key else "openrouter"
        api_key = gemini_key or openrouter_key
        deep_route = fallback_route(deep_fallback, deep_primary)
        fast_route = fallback_route(fast_fallback, fast_primary)

        dm = InferenceManager(
            api_key=api_key,
            provider=provider,
            model=deep_primary,
            fallback=deep_route[0],
            fallback_api_key=deep_route[1],
            fallback_model=deep_route[2],
        )
        fm = InferenceManager(
            api_key=api_key,
            provider=provider,
            model=fast_primary,
            fallback=fast_route[0],
            fallback_api_key=fast_route[1],
            fallback_model=fast_route[2],
        )
        return TieredLLMRunner(
            deep_manager=dm, fast_manager=fm, used_fallback=False, fallback_reason=None
        )
    except Exception as exc:
        logger.warning("Failed to initialize tiered InferenceManager: %s", exc)
        return TieredLLMRunner(
            deep_manager=None,
            fast_manager=None,
            used_fallback=True,
            fallback_reason="provider_unavailable",
        )


class ServiceClient:
    """Provides UI access to the concrete backend application services."""

    def __init__(self, ctx: Optional[ApplicationContext] = None) -> None:
        ensure_database_initialized()
        self.ctx = ctx or get_context()
        from content_creation.workflow.workflow_action_executor import (
            WorkflowActionExecutor,
        )

        self.executor = WorkflowActionExecutor()
        # Initialize SSE infrastructure
        self._sse = get_sse_infrastructure()

    def is_generation_available(self) -> bool:
        """Verifies if the generation service credentials are configured on the backend."""
        from content_creation.inference.manager import InferenceManager

        return InferenceManager.is_available()

    @property
    def score(self) -> ScoreTopicsService:
        """Resolves ScoreTopicsService."""
        return ScoreTopicsService()

    @property
    def storyboard(self) -> StoryboardService:
        """Resolves StoryboardService."""
        return StoryboardService()

    @property
    def pipeline(self) -> PipelineRunService:
        """Resolves PipelineRunService."""
        return PipelineRunService()

    @property
    def storyboard_review(self) -> StoryboardReviewService:
        """Resolves StoryboardReviewService."""
        return StoryboardReviewService()

    @property
    def research(self) -> Any:
        """Resolves ResearchService."""
        from content_creation.application.research_service import ResearchService

        return ResearchService()

    def _timed(
        self,
        fn: Callable[..., Any],
        *args: Any,
        used_fallback: bool = False,
        fallback_reason: Optional[str] = None,
        plugin_id: Optional[str] = None,
        research_status: str = "offline_skipped",
        **kwargs: Any,
    ) -> TimedServiceResult:
        started_at = time.perf_counter()
        result = fn(*args, **kwargs)
        return TimedServiceResult(
            result=result,
            duration_seconds=time.perf_counter() - started_at,
            used_fallback=used_fallback,
            fallback_reason=fallback_reason,
            plugin_id=plugin_id,
            research_status=research_status,
        )

    def ensure_evidence_bundle(
        self,
        topic_id: str,
        plugin_id: Optional[str] = "ai_engineering",
        domain_plugin: Optional[Any] = None,
        max_sources: int = 3,
        research_service: Optional[Any] = None,
    ) -> Tuple[Optional[Any], str]:
        """Ensures an EvidenceBundleContract is attached to topic_id, running auto-research if absent.

        Returns:
            Tuple of (evidence_bundle, research_status), where research_status is 'attached' or 'offline_skipped'.
        """
        from content_creation.contracts.evidence import EvidenceBundleContract

        # 1. Check if already attached in storage
        existing_bundle = self.ctx.storage.get_evidence_bundle(topic_id)
        if existing_bundle is not None and getattr(existing_bundle, "items", None):
            return existing_bundle, "attached"

        # 2. Check topic in storage
        scored = self.ctx.storage.get_scored(topic_id)
        item = scored or self.ctx.storage.get_staged(topic_id)
        if not item:
            empty_bundle = EvidenceBundleContract(
                topic_id=topic_id,
                canonical_url=f"https://local/{topic_id}",
                items=[],
                is_enriched=False,
                enrichment_notes="offline_skipped",
            )
            return empty_bundle, "offline_skipped"

        # 3. Resolve DomainPluginContract if needed
        resolved_plugin = domain_plugin
        if resolved_plugin is None and plugin_id:
            try:
                from content_creation.tracks.education.domain_plugins import (
                    DomainPluginRegistry,
                )

                resolved_plugin = DomainPluginRegistry().get(plugin_id)
            except Exception:
                resolved_plugin = None

        # 4. Build canonical TopicItemContract
        from content_creation.contracts.topic import TopicItemContract
        from content_creation.shared.enums import TopicCategory

        raw_txt = (
            getattr(item, "raw_text", "") or getattr(item, "excerpt", "") or item.title
        )
        topic_contract = TopicItemContract(
            id=item.id,
            title=item.title,
            url=getattr(item, "url", "") or f"https://local/{item.id}",
            source=getattr(item, "source", "manual") or "manual",
            published_at=getattr(item, "published_at", "unknown") or "unknown",
            author=getattr(item, "author", "unknown") or "unknown",
            raw_text=raw_txt,
            excerpt=getattr(item, "excerpt", "") or item.title,
            category=getattr(item, "category", TopicCategory.UNKNOWN)
            or TopicCategory.UNKNOWN,
            topic_tags=list(getattr(item, "topic_tags", []) or []),
            source_type=getattr(item, "source_type", "manual") or "manual",
        )

        # 5. Run ResearchService
        from content_creation.application.research_service import ResearchService

        svc = research_service or ResearchService()
        try:
            bundle = svc.enrich_topic(
                topic=topic_contract,
                ctx=self.ctx,
                max_sources=max_sources,
                domain_plugin=resolved_plugin,
            )
            if bundle and bundle.items and bundle.is_enriched:
                return bundle, "attached"
            empty_bundle = EvidenceBundleContract(
                topic_id=topic_id,
                canonical_url=getattr(item, "url", f"https://local/{topic_id}"),
                items=[],
                is_enriched=False,
                enrichment_notes="offline_skipped",
            )
            return empty_bundle, "offline_skipped"
        except Exception as exc:
            logger.warning(
                "Auto-research enrichment failed for topic %s: %s", topic_id, exc
            )
            empty_bundle = EvidenceBundleContract(
                topic_id=topic_id,
                canonical_url=getattr(item, "url", f"https://local/{topic_id}"),
                items=[],
                is_enriched=False,
                enrichment_notes="offline_skipped",
            )
            return empty_bundle, "offline_skipped"

    def run_full_pipeline(
        self,
        top_n: int = 5,
        source_filter: Optional[str] = None,
    ) -> TimedServiceResult:
        """Runs the approved end-to-end pipeline service."""

        def _run() -> Any:
            res = self.executor.execute(
                self.ctx,
                "run_pipeline",
                "manifest",
                "all",
                {
                    "top_n": top_n,
                    "source": source_filter,
                    "api_key": os.environ.get("GEMINI_API_KEY"),
                },
            )
            if not res.success:
                raise RuntimeError(f"Pipeline failed: {res.blocking_reasons}")
            return res.raw_result

        return self._timed(_run)

    def collect_topics(self, source_filter: Optional[str] = None) -> TimedServiceResult:
        """Runs topic collection through CollectTopicsService."""

        def _run() -> Any:
            res = self.executor.execute(
                self.ctx, "collect", "topic", "all", {"source": source_filter}
            )
            if not res.success:
                raise RuntimeError(f"Collection failed: {res.blocking_reasons}")
            return res.raw_result

        return self._timed(_run)

    def score_topics(self, topic_id: Optional[str] = None) -> TimedServiceResult:
        """Runs topic scoring through ScoreTopicsService."""

        def _run() -> Any:
            res = self.executor.execute(
                self.ctx,
                "score_topics",
                "topic",
                topic_id or "all",
                {"topic_id": topic_id},
            )
            if not res.success:
                raise RuntimeError(f"Scoring failed: {res.blocking_reasons}")
            return res.raw_result

        return self._timed(_run)

    def generate_briefs(
        self,
        top_n: int = 5,
        rate_limit_delay: float = 5.0,
        topic_id: Optional[str] = None,
    ) -> TimedServiceResult:
        """Runs brief generation through BriefGenerationService."""

        def _run() -> Any:
            res = self.executor.execute(
                self.ctx,
                "generate_briefs",
                "brief",
                topic_id or "all",
                {
                    "top_n": top_n,
                    "topic_id": topic_id,
                    "api_key": os.environ.get("GEMINI_API_KEY"),
                },
            )
            if not res.success:
                raise RuntimeError(f"Brief generation failed: {res.blocking_reasons}")
            return res.raw_result

        return self._timed(_run)

    def generate_content_intelligence(
        self,
        top_n: int = 5,
        rate_limit_delay: float = 5.0,
        topic_id: Optional[str] = None,
    ) -> TimedServiceResult:
        """Runs content intelligence generation."""

        def _run() -> Any:
            res = self.executor.execute(
                self.ctx,
                "generate_ci",
                "content_intelligence",
                topic_id or "all",
                {
                    "top_n": top_n,
                    "topic_id": topic_id,
                    "api_key": os.environ.get("GEMINI_API_KEY"),
                },
            )
            if not res.success:
                raise RuntimeError(
                    f"Content intelligence failed: {res.blocking_reasons}"
                )
            return res.raw_result

        return self._timed(_run)

    def generate_storyboards(
        self,
        top_n: int = 5,
        rate_limit_delay: float = 5.0,
        topic_id: Optional[str] = None,
    ) -> TimedServiceResult:
        """Runs storyboard generation."""

        def _run() -> Any:
            res = self.executor.execute(
                self.ctx,
                "generate_storyboards",
                "storyboard",
                topic_id or "all",
                {
                    "top_n": top_n,
                    "topic_id": topic_id,
                    "api_key": os.environ.get("GEMINI_API_KEY"),
                },
            )
            if not res.success:
                raise RuntimeError(
                    f"Storyboard generation failed: {res.blocking_reasons}"
                )
            return res.raw_result

        return self._timed(_run)

    def generate_asset_suite(
        self,
        top_n: int = 5,
        rate_limit_delay: float = 5.0,
        topic_id: Optional[str] = None,
    ) -> TimedServiceResult:
        """Runs storyboard-first asset generation through AssetGenerationService."""

        def _run() -> Any:
            res = self.executor.execute(
                self.ctx,
                "generate_assets",
                "assets",
                topic_id or "all",
                {
                    "top_n": top_n,
                    "topic_id": topic_id,
                    "api_key": os.environ.get("GEMINI_API_KEY"),
                },
            )
            if not res.success:
                raise RuntimeError(f"Asset generation failed: {res.blocking_reasons}")

            target_id = topic_id
            if target_id:
                try:
                    self.build_manifest(target_id)
                except Exception as ex:
                    logger.warning(
                        "Auto-compiling manifest for %s failed: %s", target_id, ex
                    )

            return res.raw_result

        return self._timed(_run)

    def build_manifest(self, topic_id: str) -> TimedServiceResult:
        """Builds or rebuilds the manifest for a specific topic."""

        def _run() -> Any:
            res = self.executor.execute(
                self.ctx,
                "build_manifest",
                "manifest",
                topic_id,
                {},
            )
            if not res.success:
                raise RuntimeError(f"Build manifest failed: {res.blocking_reasons}")
            return res.raw_result

        return self._timed(_run)

    def apply_asset_decisions(
        self, topic_id: str, decisions: List[Any]
    ) -> TimedServiceResult:
        """Applies asset review decisions through AssetReviewService."""

        def _run() -> Any:
            last_res = None
            for decision in decisions:
                action_id = (
                    "approve_asset"
                    if decision.status.value == "approved"
                    else "reject_asset"
                )
                res = self.executor.execute(
                    self.ctx,
                    action_id,
                    "assets",
                    topic_id,
                    {"asset_type": decision.asset_type},
                    notes=decision.rejection_reason,
                )
                if not res.success:
                    raise RuntimeError(f"Asset review failed: {res.blocking_reasons}")
                last_res = res.raw_result
            return last_res

        return self._timed(_run)

    def apply_brief_decision(self, topic_id: str, decision: Any) -> TimedServiceResult:
        """Applies a brief review decision through BriefReviewService."""

        def _run() -> Any:
            action_id = (
                "approve_brief"
                if decision.status.value == "approved"
                else "reject_brief"
            )
            res = self.executor.execute(
                self.ctx, action_id, "brief", topic_id, {}, notes=decision.notes
            )
            if not res.success:
                raise RuntimeError(f"Brief review failed: {res.blocking_reasons}")
            return res.raw_result

        return self._timed(_run)

    def apply_storyboard_decision(
        self, topic_id: str, decision: Any
    ) -> TimedServiceResult:
        """Applies a storyboard review decision through StoryboardReviewService."""

        def _run() -> Any:
            action_id = (
                "approve_storyboard"
                if decision.status.value == "approved"
                else "reject_storyboard"
            )
            res = self.executor.execute(
                self.ctx, action_id, "storyboard", topic_id, {}, notes=decision.notes
            )
            if not res.success:
                raise RuntimeError(f"Storyboard review failed: {res.blocking_reasons}")
            return res.raw_result

        return self._timed(_run)

    def get_review_history(self, topic_id: str) -> List[Any]:
        """Returns all review history entries for a topic via BriefReviewService."""
        return list(BriefReviewService().get_all_history(self.ctx, topic_id))

    def get_brief_review_history(self, topic_id: str) -> List[Any]:
        """Returns review history entries for briefs only."""
        return list(BriefReviewService().get_history(self.ctx, topic_id))

    def get_storyboard_review_history(self, topic_id: str) -> List[Any]:
        """Returns review history entries for storyboards only."""
        return list(StoryboardReviewService().get_history(self.ctx, topic_id))

    def get_asset_review_history(self, topic_id: str) -> List[Any]:
        """Returns review history entries for assets only."""
        return list(AssetReviewService().get_history(self.ctx, topic_id))

    def get_metric_counts(self) -> Dict[str, Any]:
        """Returns current pipeline queue counts for dashboard metrics."""

        def _count_json_files(directory: Optional[Path]) -> int:
            if not directory or not directory.exists():
                return 0
            try:
                return sum(1 for _ in directory.glob("*.json"))
            except Exception:
                return 0

        storage = self.ctx.storage
        staged_count = _count_json_files(getattr(storage, "staged_dir", None))
        scored_count = _count_json_files(getattr(storage, "scored_dir", None))
        briefs_count = _count_json_files(getattr(storage, "briefs_dir", None))
        storyboards_count = _count_json_files(getattr(storage, "storyboards_dir", None))
        manifests_count = _count_json_files(getattr(storage, "manifests_dir", None))

        return {
            "staged": staged_count,
            "staged_topics": staged_count,
            "scored": scored_count,
            "scored_topics": scored_count,
            "briefs": briefs_count,
            "storyboards": storyboards_count,
            "manifests": manifests_count,
        }

    def list_staged_topics(self) -> List[Any]:
        items = list(self.ctx.storage.list_staged())
        seen = set()
        deduped = []
        for item in items:
            tid = getattr(item, "id", None) or getattr(item, "topic_id", None)
            if tid and tid not in seen:
                seen.add(tid)
                deduped.append(item)
            elif not tid:
                deduped.append(item)
        return deduped

    def create_manual_topic(
        self,
        title: str,
        notes: str,
        url: str = "",
        source_id: str = "manual",
    ) -> TopicItem:
        """Create and persist a manual TopicItem into data/staged/{topic_id}.json."""
        clean_title = (title or "").strip()
        if not clean_title:
            raise ValueError("Topic title cannot be empty.")

        clean_notes = (notes or "").strip()
        clean_url = (url or "").strip()
        clean_source = (source_id or "").strip() or "manual"

        seed = clean_url if clean_url else f"{clean_source}:{clean_title}"
        topic_id = hashlib.sha256(seed.encode("utf-8")).hexdigest()

        item = TopicItem(
            id=topic_id,
            title=clean_title,
            url=clean_url or f"urn:manual:{topic_id[:12]}",
            source=clean_source,
            published_at=datetime.now(timezone.utc).isoformat(),
            author="creator",
            raw_text=clean_notes if clean_notes else clean_title,
            excerpt=(clean_notes[:200] if clean_notes else clean_title[:200]),
            category=TopicCategory.CONCEPT,
            topic_tags=["manual", "creator_input"],
            status=TopicStatus.STAGED,
            metadata=TopicMetadata(
                source_type="manual",
                feed_id="creator_ui",
                published_date=datetime.now(timezone.utc).strftime("%Y-%m-%d"),
                recommended_formats=["script"],
            ),
        )

        staged_dir = getattr(
            self.ctx.storage, "staged_dir", self.ctx.base_dir / "data" / "staged"
        )
        staged_dir.mkdir(parents=True, exist_ok=True)
        target_file = staged_dir / f"{topic_id}.json"
        with open(target_file, "w", encoding="utf-8") as f:
            f.write(item.model_dump_json(indent=2))

        return item

    def list_scored_topics(self) -> List[Any]:
        items = list(self.ctx.storage.list_scored())
        seen = set()
        deduped = []
        for item in items:
            tid = getattr(item, "id", None) or getattr(item, "topic_id", None)
            if tid and tid not in seen:
                seen.add(tid)
                deduped.append(item)
            elif not tid:
                deduped.append(item)
        return deduped

    def get_scored_topic(self, topic_id: str) -> Any:
        return self.ctx.storage.get_scored(topic_id)

    def list_briefs(self) -> List[Any]:
        return list(self.ctx.storage.list_briefs())

    def get_brief(self, topic_id: str) -> Any:
        return self.ctx.storage.get_brief(topic_id)

    def list_content_intelligence(self) -> List[Any]:
        return list(self.ctx.storage.list_content_intelligence())

    def get_content_intelligence(self, topic_id: str) -> Any:
        return next(
            (
                item
                for item in self.ctx.storage.list_content_intelligence()
                if item.topic_id == topic_id
            ),
            None,
        )

    def get_storyboard(self, topic_id: str) -> Any:
        return self.ctx.storage.get_storyboard(topic_id)

    def storyboard_file_exists(self, topic_id: str) -> bool:
        """Check whether a storyboard file exists on disk for the given topic ID.

        Used by UI to distinguish between an ungenerated storyboard
        and a corrupted/empty (0-byte) file on disk.
        """
        storyboards_dir = self.ctx.storyboards_dir
        return (storyboards_dir / f"{topic_id}.json").exists()

    def list_manifests(self) -> List[Any]:
        return list(self.ctx.storage.list_manifests())

    def get_manifest(self, topic_id: str) -> Any:
        return next(
            (
                manifest
                for manifest in self.ctx.storage.list_manifests()
                if manifest.topic_id == topic_id
            ),
            None,
        )

    def get_script(self, topic_id: str) -> Any:
        return next(
            (s for s in self.ctx.storage.list_scripts() if s.topic_id == topic_id), None
        )

    def get_topic_assets(self, topic_id: str) -> Dict[str, Any]:
        return {
            "script": next(
                (s for s in self.ctx.storage.list_scripts() if s.topic_id == topic_id),
                None,
            ),
            "carousel": next(
                (
                    c
                    for c in self.ctx.storage.list_carousels()
                    if c.topic_id == topic_id
                ),
                None,
            ),
            "newsletter": next(
                (
                    n
                    for n in self.ctx.storage.list_newsletters()
                    if n.topic_id == topic_id
                ),
                None,
            ),
            "thumbnail": next(
                (
                    t
                    for t in self.ctx.storage.list_thumbnails()
                    if t.topic_id == topic_id
                ),
                None,
            ),
        }

    def format_voiceover_script(self, topic_id: str) -> str:
        """Extracts clean sequential spoken text formatted for TTS audio generation."""
        assets = self.get_topic_assets(topic_id)
        script = assets.get("script")
        if not script:
            return f"No video script found for topic {topic_id}."

        lines: List[str] = []
        shorts_segments = getattr(script, "shorts_segments", None)
        if shorts_segments:
            for seg in shorts_segments:
                spoken = getattr(seg, "spoken", "").strip()
                if spoken:
                    lines.append(spoken)
        else:
            hook = getattr(script, "hook", "")
            if hook and hook.strip():
                lines.append(hook.strip())
            for sec in getattr(script, "script_sections", []):
                sec_clean = (sec or "").strip()
                if sec_clean:
                    lines.append(sec_clean)
            cta = getattr(script, "cta", "")
            if cta and cta.strip():
                lines.append(cta.strip())

        return (
            "\n\n".join(lines)
            if lines
            else f"No voiceover text found for topic {topic_id}."
        )

    def format_production_cue_sheet(self, topic_id: str) -> str:
        """Outputs a comprehensive production cue sheet merging storyboard and script directions."""
        storyboard = self.get_storyboard(topic_id)
        assets = self.get_topic_assets(topic_id)
        script = assets.get("script")

        if not script and not storyboard:
            return f"No script or storyboard assets found for topic {topic_id}."

        scored_topic = self.get_scored_topic(topic_id)
        title = scored_topic.title if scored_topic else f"Topic {topic_id[:8]}"

        clean_title = (title or "").strip().replace("\r", "")
        clean_topic_id = (topic_id or "").strip().replace("\r", "")

        output: List[str] = []
        output.append(f"# 🎬 PRODUCTION CUE SHEET: {clean_title}")
        output.append(f"Topic ID: {clean_topic_id}")
        if storyboard:
            v_style = (
                str(getattr(storyboard, "visual_style", "N/A") or "N/A")
                .strip()
                .replace("\r", "")
            )
            v_meta = (
                str(getattr(storyboard, "visual_metaphor", "N/A") or "N/A")
                .strip()
                .replace("\r", "")
            )
            output.append(f"Visual Style: {v_style}")
            output.append(f"Visual Metaphor: {v_meta}")
        output.append("=" * 60)

        shorts_segments = getattr(script, "shorts_segments", None) if script else None
        if shorts_segments:
            for idx, seg in enumerate(shorts_segments, start=1):
                section_name = (
                    str(getattr(seg, "section", "segment") or "segment")
                    .upper()
                    .strip()
                    .replace("\r", "")
                )
                time_range = (
                    str(getattr(seg, "time_range", "") or "").strip().replace("\r", "")
                )
                time_header = f" [{time_range}]" if time_range else ""
                visual_text = (
                    str(getattr(seg, "visual", "") or "").strip().replace("\r", "")
                )
                spoken_text = (
                    str(getattr(seg, "spoken", "") or "").strip().replace("\r", "")
                )
                audio_text = (
                    str(getattr(seg, "audio", "") or "").strip().replace("\r", "")
                )
                if section_name == "CTA":
                    spoken_text = sanitize_video_cta(spoken_text)
                output.append(f"SCENE {idx}:{time_header} - {section_name}")
                output.append(f"  👁️ VISUAL:  {visual_text}")
                output.append(f'  🎙️ SPOKEN:  "{spoken_text}"')
                output.append(f"  🎵 AUDIO:   {audio_text}")
                output.append("-" * 40)
        elif script:
            output.append("SCENE 1: HOOK")
            output.append(f"  🎙️ SPOKEN:  \"{getattr(script, 'hook', '')}\"")
            output.append("-" * 40)
            for idx, sec in enumerate(getattr(script, "script_sections", []), start=2):
                output.append(f"SCENE {idx}: BODY")
                output.append(f'  🎙️ SPOKEN:  "{sec}"')
                output.append("-" * 40)
            output.append(
                f"SCENE {len(getattr(script, 'script_sections', [])) + 2}: CTA"
            )
            output.append(
                f"  🎙️ SPOKEN:  \"{sanitize_video_cta(getattr(script, 'cta', ''))}\""
            )
            output.append("-" * 40)
        elif storyboard:
            output.append("SCENE 1: HOOK")
            output.append(f"  👁️ VISUAL:  {getattr(storyboard, 'visual_metaphor', '')}")
            output.append(f"  🎙️ HOOK:    \"{getattr(storyboard, 'script_hook', '')}\"")
            output.append("-" * 40)
            output.append("SCENE 2: CTA")
            output.append(
                f"  🎙️ CTA:     \"{sanitize_video_cta(getattr(storyboard, 'script_cta', ''))}\""
            )
            output.append("-" * 40)

        return "\n".join(output)

    def list_workflow_states(self) -> List[Any]:
        workflow_files = list(self.ctx.workflow._dir.glob("*.json"))
        return [self.ctx.workflow.load_state(path.stem) for path in workflow_files]

    # --- Notification Methods ---

    @property
    def notification_service(self) -> NotificationService:
        """Returns the NotificationService for notification operations."""
        return get_notification_service()

    @property
    def notification_maintenance(self) -> NotificationMaintenanceService:
        """Returns the NotificationMaintenanceService for cleanup operations."""
        return get_notification_maintenance()

    def get_notification_unread_count(self) -> int:
        """Returns the current unread notification count."""
        return int(self.notification_service.unread_count())

    def get_notification_summary(self) -> Any:
        """Returns the notification summary for dashboard display."""
        return self.notification_service.summary()

    # --- Operations Dashboard & Event Timeline Facade Methods ---

    def get_operations_snapshot(self) -> Any:
        """Build and return a unified platform observability snapshot.

        Coordinates queue, lock, event, notification, metric, and audit
        subsystems via ObservabilityService, closing database connections cleanly.
        """
        import importlib
        from dataclasses import replace

        from content_creation.platform.storage.database import create_connection

        data_dir = self.ctx.base_dir / "data"
        data_dir.mkdir(parents=True, exist_ok=True)
        cf_db = data_dir / "content_factory.db"
        discrete_jobs = data_dir / "jobs.db"

        if cf_db.exists():
            use_consolidated = True
        elif discrete_jobs.exists():
            use_consolidated = False
        else:
            from content_creation.platform.storage.database import (
                init_content_factory_db,
            )

            init_content_factory_db(cf_db)
            use_consolidated = True

        queue_engine = None
        lock_manager = None
        lock_repo = None
        event_repo = None
        notification_svc = None
        metrics_repo = None
        kpi_catalog = None
        telemetry_svc = None
        audit_repo = None
        compliance_svc = None

        main_conn = None
        job_conn = None
        lock_conn = None
        notif_conn = None

        try:
            ObsServiceMod = importlib.import_module(
                "content_creation.platform.observability.service"
            )
            HealthMod = importlib.import_module(
                "content_creation.platform.observability.health"
            )

            if use_consolidated:
                main_conn = create_connection(cf_db, timeout=5.0)
                job_conn = main_conn
                lock_conn = main_conn
                notif_conn = main_conn
                event_db_path = str(cf_db)
                metrics_db_path = str(cf_db)
                audit_db_path = str(cf_db)
            else:

                def _open_db(name: str) -> sqlite3.Connection:
                    db_path = data_dir / name
                    conn = sqlite3.connect(str(db_path), timeout=5)
                    conn.execute("PRAGMA journal_mode=WAL")
                    conn.execute("PRAGMA busy_timeout=5000")
                    return conn

                job_conn = _open_db("jobs.db")
                lock_conn = _open_db("locks.db")
                notif_conn = _open_db("notifications.db")
                event_db_path = str(data_dir / "events.db")
                metrics_db_path = str(data_dir / "metrics.db")
                audit_db_path = str(data_dir / "audit.db")

            try:
                JobSqliteMod = importlib.import_module(
                    "content_creation.jobs.sqlite_repository"
                )
                LockSqliteMod = importlib.import_module(
                    "content_creation.jobs.sqlite_lock_repository"
                )
                LockMgrMod = importlib.import_module(
                    "content_creation.jobs.lock_manager"
                )
                QueueEngineMod = importlib.import_module(
                    "content_creation.jobs.queue_engine"
                )

                job_repo = JobSqliteMod.SQLiteJobRepository(job_conn)
                lock_repo = LockSqliteMod.SQLiteLockRepository(lock_conn)
                lock_manager = LockMgrMod.LockManager(repository=lock_repo)
                queue_engine = QueueEngineMod.QueueEngine(
                    repository=job_repo, lock_manager=lock_manager
                )
            except Exception as e:
                logger.warning(
                    "Failed to initialize Job Queue for operations snapshot: %s", e
                )

            try:
                EventSqliteMod = importlib.import_module(
                    "content_creation.events.store.sqlite_repository"
                )
                event_repo = EventSqliteMod.SQLiteEventRepository(event_db_path)
            except Exception as e:
                logger.warning(
                    "Failed to initialize Event Store for operations snapshot: %s", e
                )

            try:
                NotifSqliteMod = importlib.import_module(
                    "content_creation.notifications.sqlite_repository"
                )
                NotifSvcMod = importlib.import_module(
                    "content_creation.notifications.service"
                )
                notif_repo = NotifSqliteMod.SQLiteNotificationRepository(notif_conn)
                notification_svc = NotifSvcMod.NotificationService(
                    repository=notif_repo
                )
            except Exception as e:
                logger.warning(
                    "Failed to initialize Notification Service for operations snapshot: %s",
                    e,
                )

            try:
                MetricSqliteMod = importlib.import_module(
                    "content_creation.metrics.sqlite_repository"
                )
                KpiMod = importlib.import_module("content_creation.metrics.kpi")
                TelemetryMod = importlib.import_module(
                    "content_creation.metrics.telemetry"
                )
                metrics_repo = MetricSqliteMod.SQLiteMetricRepository(metrics_db_path)
                kpi_catalog = KpiMod.KPICatalog(repository=metrics_repo)
                telemetry_svc = TelemetryMod.TelemetryService(
                    metrics_repository=metrics_repo, event_repository=event_repo
                )
            except Exception as e:
                logger.warning(
                    "Failed to initialize Metrics Repository for operations snapshot: %s",
                    e,
                )

            try:
                AuditSqliteMod = importlib.import_module(
                    "content_creation.audit.sqlite_repository"
                )
                ComplianceMod = importlib.import_module(
                    "content_creation.audit.compliance"
                )
                audit_repo = AuditSqliteMod.SQLiteAuditRepository(audit_db_path)
                compliance_svc = ComplianceMod.ComplianceReportService(
                    repository=audit_repo
                )
            except Exception as e:
                logger.warning(
                    "Failed to initialize Audit Repository for operations snapshot: %s",
                    e,
                )

            service = ObsServiceMod.ObservabilityService(
                queue_engine=queue_engine,
                lock_manager=lock_manager,
                lock_repository=lock_repo,
                event_repository=event_repo,
                notification_service=notification_svc,
                connection_manager=None,
                metrics_repository=metrics_repo,
                kpi_catalog=kpi_catalog,
                telemetry_service=telemetry_svc,
                audit_repository=audit_repo,
                compliance_service=compliance_svc,
            )
            snapshot = service.snapshot()

            w_metrics = snapshot.worker_metrics or {}
            is_worker_running = w_metrics.get("is_running", False)

            q_metrics = snapshot.queue_metrics or {}
            queued_jobs = q_metrics.get("queued_count", 0)
            running_jobs = q_metrics.get("running_count", 0)
            has_jobs = queued_jobs > 0 or running_jobs > 0

            new_alerts = []
            for alert in snapshot.alerts:
                if alert.rule_id == "WORKER_OFFLINE" and not is_worker_running:
                    if not has_jobs:
                        new_alerts.append(
                            HealthMod.OperationalAlert(
                                rule_id=alert.rule_id,
                                severity=HealthMod.AlertSeverity.INFO,
                                component=alert.component,
                                title="Worker Daemon: Not running (manual mode)",
                                message="No active workers are running. This is normal when running manually (no jobs are queued).",
                                recommended_action="Start the worker daemon if you intend to run background tasks.",
                                metrics=alert.metrics,
                                timestamp=alert.timestamp,
                            )
                        )
                    else:
                        new_alerts.append(alert)
                else:
                    new_alerts.append(alert)

            new_components = []
            for comp in snapshot.components:
                # Exclude retired SSE component
                if comp.component == HealthMod.ComponentType.SSE:
                    continue
                if (
                    comp.component == HealthMod.ComponentType.WORKER
                    and not is_worker_running
                ):
                    if not has_jobs:
                        new_components.append(
                            HealthMod.SystemComponentHealth(
                                component=comp.component,
                                name=comp.name,
                                status=HealthMod.HealthStatus.HEALTHY,
                                message="Not running (expected in manual operation mode)",
                                metrics=comp.metrics,
                                last_checked=comp.last_checked,
                            )
                        )
                    else:
                        new_components.append(
                            HealthMod.SystemComponentHealth(
                                component=comp.component,
                                name=comp.name,
                                status=HealthMod.HealthStatus.UNHEALTHY,
                                message="No active workers but jobs are queued — pipeline may be stalled",
                                metrics=comp.metrics,
                                last_checked=comp.last_checked,
                            )
                        )
                else:
                    new_components.append(comp)

            overall = ObsServiceMod.ObservabilityService._derive_overall_status(
                new_components
            )

            snapshot = replace(
                snapshot,
                components=new_components,
                alerts=new_alerts,
                overall_status=overall,
            )

            return snapshot
        except Exception as e:
            logger.error("Failed to build operations snapshot: %s", e)
            try:
                HealthMod = importlib.import_module(
                    "content_creation.platform.observability.health"
                )
                return HealthMod.DashboardSnapshot(
                    overall_status=HealthMod.HealthStatus.UNKNOWN,
                    components=[
                        HealthMod.SystemComponentHealth(
                            component=HealthMod.ComponentType.QUEUE,
                            name="System",
                            status=HealthMod.HealthStatus.UNKNOWN,
                            message=f"Failed to build snapshot: {e}",
                        )
                    ],
                )
            except Exception:
                return None
        finally:
            if main_conn is not None:
                try:
                    main_conn.close()
                except Exception as e:
                    logger.warning("Failed to close main db connection: %s", e)
            else:
                for conn in [job_conn, lock_conn, notif_conn]:
                    if conn is not None:
                        try:
                            conn.close()
                        except Exception as e:
                            logger.warning("Failed to close db connection: %s", e)
            for r in [event_repo, metrics_repo, audit_repo]:
                if r is not None:
                    try:
                        r.close()
                    except Exception as e:
                        logger.warning("Failed to close repo: %s", e)

    def get_event_timeline(
        self,
        entity_type: Optional[str] = None,
        entity_id: Optional[str] = None,
        category: Optional[str] = None,
        limit: int = 50,
    ) -> List[Any]:
        """Query and return event records formatted for UI consumption."""
        data_dir = self.ctx.base_dir / "data"
        cf_db = data_dir / "content_factory.db"
        legacy_db = data_dir / "events.db"
        target_db = (
            cf_db if cf_db.exists() else (legacy_db if legacy_db.exists() else None)
        )
        if target_db is None:
            return []
        try:
            import importlib

            EventSqliteMod = importlib.import_module(
                "content_creation.events.store.sqlite_repository"
            )
            TimelineMod = importlib.import_module(
                "content_creation.events.store.timeline"
            )
            event_repo = EventSqliteMod.SQLiteEventRepository(str(target_db))
            try:
                timeline_svc = TimelineMod.EventTimelineService(event_repo)
                if entity_type and entity_id:
                    return list(
                        timeline_svc.entity_history(entity_type, entity_id, limit=limit)
                    )
                elif category:
                    return list(
                        timeline_svc.recent_events(
                            category=category, page_size=limit
                        ).events
                    )
                else:
                    return list(timeline_svc.recent_events(page_size=limit).events)
            finally:
                event_repo.close()
        except Exception as e:
            logger.warning("Failed to query event timeline: %s", e)
            return []

    # --- SSE Streaming Methods (Deprecated Shims) ---

    @property
    def sse_port(self) -> int:
        """Returns the legacy SSE server port for backwards compatibility."""
        return 8502

    def publish_notification_event(self, notification: Any) -> None:
        """Publish a notification event (no-op shim; UI uses fragment polling)."""
        pass

    def publish_read_event(self, notification_id: Any) -> None:
        """Publish a notification read event (no-op shim; UI uses fragment polling)."""
        pass

    def publish_archive_event(self, notification_id: Any) -> None:
        """Publish a notification archive event (no-op shim; UI uses fragment polling)."""
        pass

    # --- Phase 3A: Tracks, Production Queue & Viral Reel Studio Export ---

    def list_tracks(self) -> List[Any]:
        """Lists metadata for all registered content tracks."""
        from content_creation.tracks.registry import list_tracks

        return list_tracks()

    def list_input_adapters(self) -> List[Any]:
        """Lists metadata for all registered input adapters."""
        from content_creation.inputs.registry import list_input_adapters

        return list_input_adapters()

    def create_production_topic(
        self,
        title: str,
        raw_context: str,
        track_id: str = "education",
        source_type: str = "manual",
        tags: Optional[List[str]] = None,
        pinned: bool = False,
    ) -> Any:
        """Enqueues a new production topic using the production queue manager."""
        from content_creation.tracks.queue import get_production_queue

        queue = get_production_queue()
        return queue.add_topic(
            title=title,
            raw_context=raw_context,
            track_id=track_id,
            source_type=source_type,
            tags=tags,
            pinned=pinned,
        )

    def list_production_topics(
        self,
        track_id: Optional[str] = None,
        status: Optional[str] = None,
    ) -> List[Any]:
        """Lists production queue topics filtered by track_id or status, deduplicated by topic_id."""
        from content_creation.tracks.queue import get_production_queue

        queue = get_production_queue()
        topics = queue.list_topics(track_id=track_id, status=status)  # type: ignore[arg-type]
        seen = set()
        deduped = []
        for t in topics:
            tid = getattr(t, "id", None) or getattr(t, "topic_id", None)
            if tid and tid not in seen:
                seen.add(tid)
                deduped.append(t)
            elif not tid:
                deduped.append(t)
        return deduped

    def pin_production_topic(self, topic_id: str) -> Any:
        """Pins a production topic, qualifying it to enter the LLM creative chain."""
        from content_creation.tracks.queue import get_production_queue

        queue = get_production_queue()
        return queue.pin_topic(topic_id)

    def unpin_production_topic(self, topic_id: str) -> Any:
        """Unpins a production topic, returning it to draft status."""
        from content_creation.tracks.queue import get_production_queue

        queue = get_production_queue()
        return queue.unpin_topic(topic_id)

    def export_viral_reel_studio(self, topic_id: str) -> Dict[str, Any]:
        """Exports a topic's cue sheet and script into the Viral Reel Studio build_reel.py contract format."""
        scored_topic = self.get_scored_topic(topic_id)
        title = scored_topic.title if scored_topic else f"Topic {topic_id[:8]}"
        clean_title = (title or "").strip()

        storyboard = self.get_storyboard(topic_id)
        assets = self.get_topic_assets(topic_id)
        script = assets.get("script")

        # Determine visual hook overlay (3-5 bold uppercase words)
        words = clean_title.upper().split()[:4]
        visual_hook = " ".join(words) if words else "LEARN THIS NOW"

        voiceover_text = self.format_voiceover_script(topic_id)

        scenes: List[Dict[str, Any]] = []
        shorts_segments = getattr(script, "shorts_segments", None) if script else None

        if shorts_segments:
            for idx, seg in enumerate(shorts_segments, start=1):
                scenes.append(
                    {
                        "scene_number": idx,
                        "visual_cue": str(
                            getattr(seg, "visual", "") or f"Visual for scene {idx}"
                        ),
                        "spoken_line": str(getattr(seg, "spoken", "") or ""),
                        "sfx_cue": str(getattr(seg, "audio", "") or "Subtle whoosh"),
                        "vocal_energy": (
                            "Punchy / High" if idx == 1 else "Authoritative Calm"
                        ),
                    }
                )
        elif script:
            scenes.append(
                {
                    "scene_number": 1,
                    "visual_cue": str(
                        getattr(storyboard, "visual_metaphor", "")
                        or f"Hook overlay: {visual_hook}"
                    ),
                    "spoken_line": str(getattr(script, "hook", "") or ""),
                    "sfx_cue": "Digital riser + whoosh",
                    "vocal_energy": "Punchy / High",
                }
            )
            for idx, sec in enumerate(getattr(script, "script_sections", []), start=2):
                scenes.append(
                    {
                        "scene_number": idx,
                        "visual_cue": f"Explaining core breakdown section {idx-1}",
                        "spoken_line": str(sec),
                        "sfx_cue": "Subtle whoosh",
                        "vocal_energy": "Authoritative Calm",
                    }
                )
            scenes.append(
                {
                    "scene_number": len(getattr(script, "script_sections", [])) + 2,
                    "visual_cue": "Animated call to action card with repo link",
                    "spoken_line": str(getattr(script, "cta", "") or ""),
                    "sfx_cue": "Soft chime",
                    "vocal_energy": "Warm Invite",
                }
            )
        else:
            scenes.append(
                {
                    "scene_number": 1,
                    "visual_cue": f"Scene visual for {clean_title}",
                    "spoken_line": voiceover_text,
                    "sfx_cue": "Subtle whoosh",
                    "vocal_energy": "Authoritative Calm",
                }
            )

        return {
            "title": clean_title,
            "visual_hook": visual_hook,
            "voiceover_text": voiceover_text,
            "scenes": scenes,
        }

    # ------------------ STAGES 3-7 LANGGRAPH & EVALUATION ------------------

    def run_production_graph(
        self,
        topic_id: str,
        active_formats: Optional[List[str]] = None,
        checkpoint_db: Optional[Union[str, Path]] = None,
    ) -> TimedServiceResult:
        """Runs Stages 3-7 LangGraph workflow for a single selected topic."""

        def _run() -> Any:
            res = self.executor.execute(
                self.ctx,
                "run_production_graph",
                "graph",
                topic_id,
                {
                    "active_formats": active_formats or ["short_video"],
                    "checkpoint_db": str(checkpoint_db) if checkpoint_db else None,
                },
            )
            if not res.success:
                raise RuntimeError(
                    f"LangGraph execution failed: {res.blocking_reasons}"
                )
            return res.raw_result

        return self._timed(_run)

    def resume_production_graph(
        self,
        topic_id: str,
        decision: Any,
        checkpoint_db: Optional[Union[str, Path]] = None,
    ) -> TimedServiceResult:
        """Resumes an interrupted LangGraph human-in-the-loop gate via Command(resume=decision)."""

        def _run() -> Any:
            res = self.executor.execute(
                self.ctx,
                "resume_production_graph",
                "graph",
                topic_id,
                {
                    "decision": decision,
                    "checkpoint_db": str(checkpoint_db) if checkpoint_db else None,
                },
            )
            if not res.success:
                raise RuntimeError(f"LangGraph resume failed: {res.blocking_reasons}")
            return res.raw_result

        return self._timed(_run)

    def get_production_graph_state(
        self,
        topic_id: str,
        checkpoint_db: Optional[Union[str, Path]] = None,
    ) -> Dict[str, Any]:
        """Reads current checkpointed state of LangGraph for topic_id without triggering execution."""
        from content_creation.workflow.graph.builder import build_production_graph
        from content_creation.workflow.graph.checkpointer import (
            create_sqlite_saver,
            get_thread_config,
        )

        base_dir = getattr(self.ctx, "base_dir", Path("."))
        db_path = checkpoint_db or (base_dir / "data" / "langgraph_checkpoints.sqlite")
        saver = create_sqlite_saver(db_path)
        graph = build_production_graph(checkpointer=saver)
        cfg = get_thread_config(topic_id)
        snapshot = graph.get_state(cfg)
        return snapshot.values if snapshot else {}

    def save_script_run(
        self,
        topic_id: str,
        storyboard: Optional[Any],
        critique: Optional[Any] = None,
        plugin_id: Optional[str] = None,
        gaming_inputs: Optional[Any] = None,
        script_text: str = "",
        hook: str = "",
        cta: str = "",
    ) -> None:
        """Persist latest generated script/storyboard metadata for export."""
        _GLOBAL_SCRIPT_RUN_CACHE[topic_id] = {
            "topic_id": topic_id,
            "storyboard": storyboard,
            "critique": critique,
            "plugin_id": plugin_id,
            "gaming_inputs": gaming_inputs,
            "script_text": script_text,
            "hook": hook,
            "cta": cta,
        }

    def get_script_run(self, topic_id: str) -> Optional[Dict[str, Any]]:
        """Retrieve latest generated script/storyboard metadata."""
        return _GLOBAL_SCRIPT_RUN_CACHE.get(topic_id)

    def execute_creative_chain(
        self,
        topic_id: str,
        llm_runner: Optional[Callable[..., str]] = None,
        plugin_id: Optional[str] = "ai_engineering",
        weights: Optional[Any] = None,
        operator_instruction: Optional[str] = None,
        disable_live_runner: bool = False,
        max_revisions: int = 2,
        gaming_inputs: Optional[Any] = None,
    ) -> TimedServiceResult:
        """Runs the 3-role creative chain (Strategist -> Writer -> Director) for a pinned topic.

        Args:
            topic_id: Pinned topic identifier.
            llm_runner: Optional custom or mock LLM runner callable.
            plugin_id: Optional domain plugin profile identifier (default: "ai_engineering").
            weights: Optional dynamic EvaluationWeightsContract slider overrides.
            operator_instruction: Optional steering instruction for creative roles.
            disable_live_runner: If True, bypass live LLM runner construction.

        Returns:
            TimedServiceResult containing (StrategistOutput, WriterOutput, DirectorCueSheet),
            elapsed duration, used_fallback boolean, fallback_reason, and plugin_id.
        """
        from content_creation.contracts.agency import (
            DomainPluginContract,
            EvaluationWeightsContract,
        )
        from content_creation.tracks.base import ProductionTopic
        from content_creation.tracks.education.plugin import EducationTrackPlugin

        scored = self.ctx.storage.get_scored(topic_id)
        item = scored or self.ctx.storage.get_staged(topic_id)
        if not item:
            raise ValueError(f"Topic {topic_id} not found in storage.")
        prod_topic = ProductionTopic(
            id=item.id,
            title=item.title,
            raw_context=getattr(item, "raw_text", "")
            or getattr(item, "excerpt", "")
            or item.title,
            track_id="education",
            source_type=getattr(item, "source", "manual"),
            status="pinned",
            tags=getattr(item, "topic_tags", []) or [],
        )

        domain_plugin: Optional[DomainPluginContract] = None
        resolved_weights = weights
        if plugin_id:
            from content_creation.tracks.education.domain_plugins import (
                DomainPluginRegistry,
            )

            registry = DomainPluginRegistry()
            domain_plugin = registry.get(plugin_id)
            resolved_weights = registry.resolve_weights(
                plugin_id, override_weights=weights
            )

        # Auto-research binding: check if evidence bundle exists or auto-bind
        research_started = time.perf_counter()
        evidence_bundle, research_status = self.ensure_evidence_bundle(
            topic_id=topic_id,
            plugin_id=plugin_id,
            domain_plugin=domain_plugin,
            max_sources=3,
        )
        research_duration = round(time.perf_counter() - research_started, 3)
        plugin = EducationTrackPlugin()

        active_runner = llm_runner
        used_fallback = False
        fallback_reason: Optional[str] = None

        if active_runner is None:
            if disable_live_runner:
                used_fallback = True
                fallback_reason = "offline_no_api_key"
            else:
                tiered = build_tiered_llm_runner()
                if tiered.used_fallback:
                    used_fallback = True
                    fallback_reason = tiered.fallback_reason
                    active_runner = None
                else:
                    # Enable Pydantic-backed cache validation for Education only.
                    if plugin_id == "ai_engineering":
                        tiered.validate_education = True
                    active_runner = tiered

        started_at = time.perf_counter()

        if active_runner is not None:
            try:
                res = plugin.execute_chain(
                    prod_topic,
                    llm_runner=active_runner,
                    evidence_bundle=evidence_bundle,
                    operator_instruction=operator_instruction,
                    domain_plugin=domain_plugin,
                    weights=resolved_weights,
                    max_revisions=max_revisions,
                    gaming_inputs=gaming_inputs,
                )
                used_fallback = False
                fallback_reason = None
            except Exception as exc:
                from content_creation.inference.models import (
                    ProviderInvalidResponseError,
                    ProviderQuotaError,
                    ProviderUnavailableError,
                )

                if plugin_id != "gaming_esports":
                    if isinstance(exc, ProviderQuotaError):
                        raise
                    logger.warning(
                        "Live generation failed for topic %s: %s", topic_id, exc
                    )
                    if isinstance(exc, ProviderInvalidResponseError):
                        raise ProviderInvalidResponseError(
                            "Couldn't finish this script. The AI returned an invalid response. Your topic is saved."
                        ) from exc
                    raise ProviderUnavailableError(
                        "AI is busy right now. Your topic is saved. Try again."
                    ) from exc
                logger.warning(
                    "Live tiered runner failed for topic %s: %s. Falling back to deterministic generation.",
                    topic_id,
                    exc,
                )
                used_fallback = True
                fallback_reason = "provider_unavailable"
                res = plugin.execute_chain(
                    prod_topic,
                    llm_runner=None,
                    evidence_bundle=evidence_bundle,
                    operator_instruction=operator_instruction,
                    domain_plugin=domain_plugin,
                    weights=resolved_weights,
                    max_revisions=max_revisions,
                    gaming_inputs=gaming_inputs,
                )
        else:
            res = plugin.execute_chain(
                prod_topic,
                llm_runner=None,
                evidence_bundle=evidence_bundle,
                operator_instruction=operator_instruction,
                domain_plugin=domain_plugin,
                weights=resolved_weights,
                max_revisions=max_revisions,
                gaming_inputs=gaming_inputs,
            )

        duration = time.perf_counter() - started_at
        critique = getattr(res, "critique", None)
        revision_count = getattr(res, "revision_count", 0)
        storyboard = getattr(res, "storyboard", None)

        self.save_script_run(
            topic_id=topic_id,
            storyboard=storyboard,
            critique=critique,
            plugin_id=plugin_id,
            gaming_inputs=gaming_inputs,
        )

        call_traces = list(getattr(active_runner, "call_traces", []) or [])
        telemetry_payload = {
            "research_status": research_status,
            "research_duration_seconds": research_duration,
            "stages": call_traces,
            "used_fallback": used_fallback,
            "total_duration_seconds": round(duration + research_duration, 3),
        }

        return TimedServiceResult(
            result=res,
            duration_seconds=duration,
            used_fallback=used_fallback,
            fallback_reason=fallback_reason,
            plugin_id=plugin_id,
            research_status=research_status,
            critique=critique,
            revision_count=revision_count,
            storyboard=storyboard,
            telemetry=telemetry_payload,
        )

    def evaluate_script(
        self,
        topic_id: str,
        on_demand_llm: bool = False,
    ) -> Any:
        """Evaluates video script quality and source groundedness for a topic."""
        from content_creation.evaluation.script_evaluator import evaluate_script

        script = self.get_script(topic_id)
        if not script:
            return None

        script_text = ""
        cta_text = getattr(script, "cta", None)
        if hasattr(script, "script_sections") and script.script_sections:
            hook = getattr(script, "hook", "")
            sections = "\n\n".join(script.script_sections)
            script_text = f"{hook}\n\n{sections}"
        elif hasattr(script, "full_script") and script.full_script:
            script_text = script.full_script
        elif hasattr(script, "hook"):
            script_text = getattr(script, "hook", "")

        scored = self.get_scored_topic(topic_id)
        brief = self.get_brief(topic_id)

        source_parts = []
        if scored:
            source_parts.append(getattr(scored, "title", ""))
            source_parts.append(
                getattr(scored, "raw_text", "") or getattr(scored, "excerpt", "")
            )
        if brief:
            source_parts.append(getattr(brief, "why_it_matters", ""))
            source_parts.append(getattr(brief, "student_takeaway", ""))
            for item in getattr(brief, "plain_english_summary", []):
                source_parts.append(item)

        source_text = "\n".join(p for p in source_parts if p)
        claims = getattr(script, "claims_used", None) or (
            getattr(brief, "plain_english_summary", None) if brief else None
        )

        return evaluate_script(
            script_text=script_text,
            source_text=source_text,
            cta_text=cta_text,
            claims=claims,
            on_demand_llm=on_demand_llm,
            api_key=os.environ.get("GEMINI_API_KEY"),
        )
