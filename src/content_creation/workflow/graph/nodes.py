"""Graph nodes and conditional routers for Stages 3-7 LangGraph workflow."""

import logging
from typing import Any, Callable, Dict, List, Literal, Optional, Tuple

from langgraph.types import Command, Send, interrupt

from content_creation.contracts.assets import (
    BaseAssetPayload,
    CarouselPayload,
    CarouselSlide,
    LinkedInPayload,
    NewsletterPayload,
    NewsletterSection,
    ShortVideoScriptPayload,
    ThumbnailPayload,
)
from content_creation.contracts.brief import BriefContract
from content_creation.contracts.content_intelligence import (
    ContentIntelligenceContract,
    ContrastPairContract,
    HookContract,
)
from content_creation.contracts.review import ReviewHistoryEntryContract
from content_creation.contracts.storyboard import FormatPlan, StoryboardContract
from content_creation.shared.enums import ReviewStatus
from content_creation.workflow.graph.state import (
    AssetWorkerState,
    CriticVerdict,
    ProductionGraphState,
)

logger = logging.getLogger(__name__)

# Bounded critic retry limit to guarantee deterministic termination
MAX_REVISIONS: int = 2


# ============================================================================
# Cohesive Helpers for Human Gate Parsing, Revision Notes, and Asset Builders
# ============================================================================


def parse_gate_decision(
    decision: Any,
    default_action: str = "approve",
) -> Tuple[bool, str, Optional[str]]:
    """Parse arbitrary decision payloads from interrupt() into a normalized tuple.

    Args:
        decision: Value returned from resume Command (dict, bool, str, or None)
        default_action: Fallback action name ("approve" or "revise")

    Returns:
        Tuple of (approved: bool, action: str, notes: Optional[str])
    """
    approved = True
    action = default_action
    notes: Optional[str] = None

    if isinstance(decision, dict):
        if "approved" in decision:
            approved = bool(decision["approved"])
            action = "approve" if approved else "revise"
        if "action" in decision:
            action = str(decision["action"]).lower()
            approved = action == "approve"
        notes = decision.get("notes") or decision.get("instruction")
    elif isinstance(decision, bool):
        approved = decision
        action = "approve" if approved else "revise"
    elif isinstance(decision, str):
        action = decision.lower()
        approved = action == "approve"

    return approved, action, notes


def format_revision_note(
    stage_label: str,
    notes: Optional[str] = None,
    default_msg: str = "Operator requested revision",
) -> str:
    """Format a consistent audit trail note for revision states."""
    if notes:
        return f"[{stage_label}] {notes}"
    return f"[{stage_label}] {default_msg}"


def _build_script_payload(
    topic_id: str, plan: Optional[FormatPlan], brief: Optional[BriefContract]
) -> ShortVideoScriptPayload:
    hook_text = plan.hook if plan and plan.hook else f"Exploring {topic_id}"
    cta_text = plan.cta if plan and plan.cta else "Follow for more daily ML breakdowns."
    body = brief.student_takeaway if brief else "Core technical breakdown."
    return ShortVideoScriptPayload(
        topic_id=topic_id,
        format_type="short_video",
        hook_segment=hook_text,
        body_segment=body,
        cta_segment=cta_text,
        estimated_duration_seconds=60,
        audio_cues=["Intro synth riser", "Beat drop on takeaway"],
        character_count=len(hook_text) + len(body) + len(cta_text),
    )


def _build_carousel_payload(
    topic_id: str, plan: Optional[FormatPlan], brief: Optional[BriefContract]
) -> CarouselPayload:
    hook_text = plan.hook if plan and plan.hook else f"Visual Guide: {topic_id}"
    cta_text = plan.cta if plan and plan.cta else "Save this post for your next review."
    slides = [
        CarouselSlide(
            slide_number=1,
            slide_title="The Core Problem",
            slide_text=hook_text,
            visual_prompt="Diagram showing tight coupling bottlenecks",
        ),
        CarouselSlide(
            slide_number=2,
            slide_title="The Decoupled Solution",
            slide_text=brief.student_takeaway if brief else "Decoupled architecture.",
            visual_prompt="Modular contract flow diagram",
        ),
        CarouselSlide(
            slide_number=3,
            slide_title="Key Takeaways",
            slide_text=cta_text,
            visual_prompt="Actionable checklist summary slide",
        ),
    ]
    return CarouselPayload(
        topic_id=topic_id,
        format_type="carousel",
        slides=slides,
        cover_hook=hook_text,
        final_cta=cta_text,
        character_count=450,
    )


def _build_newsletter_payload(
    topic_id: str, plan: Optional[FormatPlan], brief: Optional[BriefContract]
) -> NewsletterPayload:
    hook_text = plan.hook if plan and plan.hook else f"Deep Dive: {topic_id}"
    sections = [
        NewsletterSection(
            heading="Context & Motivation",
            content=brief.why_it_matters if brief else "Detailed context breakdown.",
        ),
        NewsletterSection(
            heading="Architectural Deep Dive",
            content=brief.student_takeaway if brief else "Implementation analysis.",
        ),
    ]
    return NewsletterPayload(
        topic_id=topic_id,
        format_type="newsletter",
        subject_line=f"Engineering Breakdown: {topic_id}",
        preview_text=hook_text,
        sections=sections,
        takeaway_box=brief.analogy if brief else "Intuitive comparison.",
        character_count=600,
    )


def _build_thumbnail_payload(
    topic_id: str, plan: Optional[FormatPlan], brief: Optional[BriefContract]
) -> ThumbnailPayload:
    overlay = plan.hook if plan and plan.hook else "DECOUPLE YOUR PIPELINE"
    if len(overlay) > 100:
        overlay = overlay[:97] + "..."
    return ThumbnailPayload(
        topic_id=topic_id,
        format_type="thumbnail",
        visual_description="Bold minimal high contrast diagram with glowing modular nodes.",
        overlay_text=overlay,
        color_palette=["#0F172A", "#38BDF8", "#F8FAFC"],
        aspect_ratio="16:9",
        character_count=len(overlay),
    )


def _build_linkedin_payload(
    topic_id: str, plan: Optional[FormatPlan], brief: Optional[BriefContract]
) -> LinkedInPayload:
    hook_text = plan.hook if plan and plan.hook else f"Engineering insight: {topic_id}"
    cta_text = (
        plan.cta if plan and plan.cta else "What has been your experience? Share below."
    )
    return LinkedInPayload(
        topic_id=topic_id,
        format_type="linkedin",
        hook=hook_text,
        body=brief.student_takeaway if brief else "Practical engineering lessons.",
        key_takeaways=[
            "Decoupled contracts",
            "Bounded critic loops",
            "Deterministic pipelines",
        ],
        cta=cta_text,
        suggested_hashtags=[
            "#MachineLearning",
            "#SystemDesign",
            "#SoftwareEngineering",
        ],
        character_count=500,
    )


def _build_default_payload(
    topic_id: str, fmt: str, plan: Optional[FormatPlan], brief: Optional[BriefContract]
) -> BaseAssetPayload:
    return BaseAssetPayload(
        topic_id=topic_id,
        format_type=fmt,
        review_status=ReviewStatus.DRAFT,
        character_count=200,
    )


_FORMAT_BUILDERS: Dict[
    str,
    Callable[[str, Optional[FormatPlan], Optional[BriefContract]], BaseAssetPayload],
] = {
    "short_video": _build_script_payload,
    "carousel": _build_carousel_payload,
    "newsletter": _build_newsletter_payload,
    "thumbnail": _build_thumbnail_payload,
    "linkedin": _build_linkedin_payload,
}


def build_asset_payload(
    topic_id: str,
    format_name: str,
    plan: Optional[FormatPlan],
    brief: Optional[BriefContract],
) -> BaseAssetPayload:
    """Dispatch asset payload creation to format-specific builder or default fallback."""
    builder = _FORMAT_BUILDERS.get(format_name, _build_default_payload)
    if builder is _build_default_payload:
        return _build_default_payload(topic_id, format_name, plan, brief)
    return builder(topic_id, plan, brief)  # type: ignore[call-arg]


# ============================================================================
# Stage 3: Educational Brief Synthesis & Bounded Critic Loop
# ============================================================================


def stage3_brief(state: ProductionGraphState) -> Dict[str, Any]:
    """Stage 3: Synthesize a structured BriefContract from topic input.

    Respects operator instructions and past revision notes during iterative refinement.
    """
    topic_id = state.get("topic_id", "topic_unknown")
    item = state.get("topic_item")
    operator_instruction = state.get("operator_instruction")
    revision_notes = state.get("revision_notes", [])

    title = item.title if item and item.title else f"Research Analysis {topic_id}"
    source_url = (
        getattr(item, "url", None)
        or getattr(item, "source_url", None)
        or f"https://arxiv.org/abs/{topic_id}"
        if item
        else f"https://arxiv.org/abs/{topic_id}"
    )

    why_base = (
        f"Grounded educational analysis of {title}. "
        "Provides clear algorithmic and conceptual breakthroughs for student practitioners."
    )
    if operator_instruction:
        why_base = f"{why_base} Operator focus: {operator_instruction}."

    bullet_1 = f"Core Architecture: {title} restructures baseline assumptions with modular efficiency."
    if revision_notes:
        bullet_1 = f"Refined Insight: {title} directly addresses previous revision feedback: {revision_notes[-1]}"

    bullet_2 = "Practical Implementation: Eliminates synchronization overhead across distributed training nodes."
    bullet_3 = "Educational Value: Allows student practitioners to inspect clean modular boundaries without vendor lock-in."

    brief = BriefContract(
        topic_id=topic_id,
        source_url=source_url,
        why_it_matters=(
            why_base
            if len(why_base) >= 20
            else why_base + " (Production Educational Reference)"
        ),
        plain_english_summary=[bullet_1, bullet_2, bullet_3],
        student_takeaway="Students learn how decoupling internal pipeline stages prevents cascade failures in ML systems.",
        analogy="Like replacing an interconnected monolithic engine block with hot-swappable modular drive units.",
        limitation="Requires deterministic contract validation across all inter-process boundary serialization steps.",
        audience_fit="Undergraduate and graduate machine learning engineering students.",
        recommended_formats=["short_video", "carousel", "newsletter"],
        review_status=ReviewStatus.DRAFT,
    )

    logger.info(
        "Stage 3 synthesized brief for topic %s (revisions=%s)",
        topic_id,
        state.get("revision_count", 0),
    )
    return {
        "brief": brief,
        "current_stage": "stage3_brief",
    }


def stage3_critic(state: ProductionGraphState) -> Dict[str, Any]:
    """Stage 3: Deterministic and rubric critic checking educational quality."""
    brief = state.get("brief")
    revision_count = state.get("revision_count", 0)
    operator_instruction = state.get("operator_instruction") or ""

    if "force_critic_retry" in operator_instruction and revision_count < MAX_REVISIONS:
        new_count = revision_count + 1
        verdict = CriticVerdict(
            passed=False,
            score=0.65,
            feedback=f"Critic test retry triggered (attempt {new_count}/{MAX_REVISIONS}). Summary needs deeper grounding.",
            suggested_improvements=["Sharpen analogy", "Reinforce student takeaways"],
        )
        return {
            "stage3_critic_verdict": verdict,
            "revision_count": new_count,
            "revision_notes": [verdict.feedback],
            "current_stage": "stage3_critic",
        }

    passed = True
    feedback = "Brief satisfies all educational criteria, length bounds, and contract requirements."
    score = 0.95

    if not brief or len(brief.plain_english_summary) != 3:
        passed = False
        feedback = "Summary must contain exactly 3 points."
        score = 0.4
    elif len(brief.student_takeaway) < 15 or len(brief.analogy) < 15:
        passed = False
        feedback = "Takeaway and analogy must exceed 15 characters."
        score = 0.5

    if not passed and revision_count < MAX_REVISIONS:
        new_count = revision_count + 1
        verdict = CriticVerdict(
            passed=False,
            score=score,
            feedback=feedback,
            suggested_improvements=[
                "Expand concise sections",
                "Ground analogy with concrete mechanisms",
            ],
        )
        return {
            "stage3_critic_verdict": verdict,
            "revision_count": new_count,
            "revision_notes": [feedback],
            "current_stage": "stage3_critic",
        }

    verdict = CriticVerdict(passed=True, score=score, feedback=feedback)
    return {
        "stage3_critic_verdict": verdict,
        "current_stage": "stage3_critic",
    }


def route_stage3_critic(state: ProductionGraphState) -> str:
    """Conditional router enforcing the MAX_REVISIONS = 2 critic exit cap."""
    verdict = state.get("stage3_critic_verdict")
    revision_count = state.get("revision_count", 0)

    if verdict and verdict.passed:
        logger.info("Stage 3 critic PASSED for topic %s", state.get("topic_id"))
        return "stage4_content_intelligence"

    if revision_count >= MAX_REVISIONS:
        logger.warning(
            "Stage 3 critic reached MAX_REVISIONS (%s) for topic %s; advancing to prevent deadlock",
            MAX_REVISIONS,
            state.get("topic_id"),
        )
        return "stage4_content_intelligence"

    logger.info(
        "Stage 3 critic requested retry (%s/%s) for topic %s",
        revision_count,
        MAX_REVISIONS,
        state.get("topic_id"),
    )
    return "stage3_brief"


# ============================================================================
# Stage 4: Content Intelligence
# ============================================================================


def stage4_content_intelligence(state: ProductionGraphState) -> Dict[str, Any]:
    """Stage 4: Derive high-CTR hooks, contrast pairs, and psychological angles."""
    topic_id = state.get("topic_id", "topic_unknown")
    title = state.get("topic_item").title if state.get("topic_item") else topic_id

    hooks = [
        HookContract(
            hook_text=f"Why do most machine learning students struggle with {title}?",
            hook_type="question",
            source_field="why_it_matters",
        ),
        HookContract(
            hook_text="This single architectural choice removes 80% of pipeline bottlenecks.",
            hook_type="bold_claim",
            source_field="plain_english_summary",
        ),
        HookContract(
            hook_text="Stop tightly coupling your ingestion to models—here is the production approach.",
            hook_type="contrast",
            source_field="student_takeaway",
        ),
        HookContract(
            hook_text="10x faster stage execution with zero database write locks.",
            hook_type="statistic",
            source_field="limitation",
        ),
    ]

    contrast_pairs = [
        ContrastPairContract(
            before="Monolithic pipelines mutating models across random directory paths",
            after="Immutable typed contracts with decoupled append-only review history",
        )
    ]

    ci = ContentIntelligenceContract(
        topic_id=topic_id,
        hooks=hooks,
        contrast_pairs=contrast_pairs,
        primary_emotion="clarity",
        counter_intuitive_angle="Constraining data mutations speeds up velocity more than adding features.",
        target_personas=["ML Student", "Pipeline Architect", "Junior AI Engineer"],
    )

    logger.info("Stage 4 generated ContentIntelligenceContract for topic %s", topic_id)
    return {
        "content_intelligence": ci,
        "current_stage": "stage4_content_intelligence",
    }


# ============================================================================
# Stage 5: Storyboard Planning & Human Approval Gate
# ============================================================================


def stage5_storyboard(state: ProductionGraphState) -> Dict[str, Any]:
    """Stage 5: Build extensible StoryboardContract with format-keyed FormatPlans.

    Resets generated_assets to [] ensuring no stale assets survive loopback passes.
    """
    topic_id = state.get("topic_id", "topic_unknown")
    brief = state.get("brief")
    ci = state.get("content_intelligence")
    active_formats = state.get("active_formats")

    if active_formats:
        target_formats = list(active_formats)
    elif brief and brief.recommended_formats:
        target_formats = list(brief.recommended_formats)
    else:
        target_formats = ["short_video", "carousel", "newsletter"]

    plans: Dict[str, FormatPlan] = {}
    for fmt in target_formats:
        hook_candidate = (
            ci.hooks[0].hook_text
            if ci and ci.hooks
            else f"Exciting breakthrough in {topic_id}."
        )
        if fmt == "short_video":
            plans[fmt] = FormatPlan(
                format_type=fmt,
                hook=hook_candidate,
                cta="Follow for more daily ML architecture breakdowns.",
                allocated_claims=[
                    "Claim 1: Decoupled contracts",
                    "Claim 2: Bounded critic loops",
                ],
            )
        elif fmt == "carousel":
            plans[fmt] = FormatPlan(
                format_type=fmt,
                hook=f"Visual Guide: How to master {topic_id} in 5 slides.",
                cta="Save this post for your next system design interview.",
                allocated_claims=[
                    "Slide 1-2: Core Problem",
                    "Slide 3-4: Contract Solution",
                    "Slide 5: Summary",
                ],
            )
        elif fmt == "newsletter":
            plans[fmt] = FormatPlan(
                format_type=fmt,
                hook=f"Deep Dive: The engineering principles behind {topic_id}.",
                cta="Subscribe to the educational dispatch.",
                allocated_claims=[
                    "In-depth technical breakdown",
                    "Code architecture diagrams",
                ],
            )
        elif fmt == "thumbnail":
            plans[fmt] = FormatPlan(
                format_type=fmt,
                hook="High CTR concept thumbnail with bold typography",
                cta="Click to view full breakdown",
                allocated_claims=["Visual anchor"],
            )
        elif fmt == "linkedin":
            plans[fmt] = FormatPlan(
                format_type=fmt,
                hook=f"Engineering insight: What {topic_id} teaches us about production systems.",
                cta="What has been your experience? Let me know below.",
                allocated_claims=["Production lessons", "System scalability"],
            )
        else:
            plans[fmt] = FormatPlan(
                format_type=fmt,
                hook=hook_candidate,
                cta="Learn more in the docs.",
                allocated_claims=["Custom format claim"],
            )

    storyboard = StoryboardContract(
        topic_id=topic_id,
        formats=plans,
        formats_planned=list(plans.keys()),
        visual_style="clean_minimal",
        visual_metaphor="Precision modular gears functioning in clean isolation.",
        review_status=ReviewStatus.DRAFT,
    )

    logger.info(
        "Stage 5 generated StoryboardContract with %d formats for %s",
        len(plans),
        topic_id,
    )
    return {
        "storyboard": storyboard,
        "active_formats": list(plans.keys()),
        "generated_assets": [],  # Clean slate: ensures loopback does not accumulate stale assets
        "current_stage": "stage5_storyboard",
    }


def stage5_approval(
    state: ProductionGraphState,
) -> Command[Literal["fan_out_node", "stage5_storyboard"]]:
    """Stage 5 Human Approval Gate.

    Zero side-effects before interrupt(). Resumes via Command(resume=decision).
    """
    topic_id = state.get("topic_id", "topic_unknown")
    payload = {
        "gate": "stage5_approval",
        "topic_id": topic_id,
        "formats_planned": state.get("active_formats", []),
        "storyboard": (
            state.get("storyboard").model_dump() if state.get("storyboard") else None
        ),
        "message": "Please review and approve storyboard plan or provide revision instructions.",
    }

    decision = interrupt(payload)
    approved, _, instruction = parse_gate_decision(decision, default_action="approve")

    if approved:
        logger.info("Stage 5 storyboard APPROVED for topic %s", topic_id)
        return Command(
            goto="fan_out_node",
            update={
                "stage5_approved": True,
                "operator_instruction": instruction,
                "current_stage": "stage5_approved",
            },
        )
    else:
        logger.info(
            "Stage 5 storyboard REJECTED/REVISION requested for topic %s", topic_id
        )
        note = format_revision_note(
            "Stage 5 Approval", instruction, "Storyboard revised by operator"
        )
        update_dict: Dict[str, Any] = {
            "stage5_approved": False,
            "operator_instruction": instruction,
            "revision_notes": [note],
            "current_stage": "stage5_revision",
        }
        if isinstance(decision, dict) and "active_formats" in decision:
            update_dict["active_formats"] = decision["active_formats"]
        return Command(
            goto="stage5_storyboard",
            update=update_dict,
        )


# ============================================================================
# Stage 6: Parallel Asset Fan-Out & Single Asset Generation
# ============================================================================


def fan_out_node(state: ProductionGraphState) -> Dict[str, Any]:
    """Intermediary gateway node routing to parallel workers."""
    return {"current_stage": "fan_out_assets"}


def fan_out_assets(state: ProductionGraphState) -> List[Send]:
    """Conditional edge spawning parallel generate_single_asset workers using Send()."""
    storyboard = state.get("storyboard")
    topic_id = state.get("topic_id", "topic_unknown")
    active_formats = state.get("active_formats")

    target_format_names = (
        active_formats
        if active_formats
        else (
            list(storyboard.formats.keys())
            if storyboard and storyboard.formats
            else ["short_video"]
        )
    )

    sends = []
    for fmt_name in target_format_names:
        plan = (
            storyboard.formats.get(fmt_name)
            if storyboard and storyboard.formats and fmt_name in storyboard.formats
            else FormatPlan(format_type=fmt_name, hook=f"Hook for {fmt_name}")
        )
        worker_payload: AssetWorkerState = {
            "topic_id": topic_id,
            "format_name": fmt_name,
            "format_plan": plan,
            "brief": state.get("brief"),
            "content_intelligence": state.get("content_intelligence"),
            "storyboard": storyboard,
        }
        sends.append(Send("generate_single_asset", worker_payload))

    logger.info(
        "Fan-out dispatched %d parallel asset workers for topic %s",
        len(sends),
        topic_id,
    )
    return sends


def generate_single_asset(worker_state: AssetWorkerState) -> Dict[str, Any]:
    """Isolated worker generating a typed payload contract for a single format."""
    topic_id = worker_state.get("topic_id", "topic_unknown")
    fmt = worker_state.get("format_name", "generic")
    plan = worker_state.get("format_plan")
    brief = worker_state.get("brief")

    asset = build_asset_payload(topic_id, fmt, plan, brief)
    logger.info("Worker completed format '%s' for topic %s", fmt, topic_id)
    return {
        "generated_assets": [asset.model_dump()],
    }


def collect_assets(state: ProductionGraphState) -> Dict[str, Any]:
    """Collector node synchronizing fan-out branch completion."""
    count = len(state.get("generated_assets", []))
    logger.info("Stage 6 fan-out aggregated %d generated assets", count)
    return {"current_stage": "stage6_collected"}


# ============================================================================
# Stage 7: Final Editorial Review Gate & History Contract Recording
# ============================================================================


def stage7_review(
    state: ProductionGraphState,
) -> Command[Literal["stage8_manifest_prep", "stage5_storyboard"]]:
    """Stage 7 Review Gate: Pause for final human review.

    On approve: records ReviewHistoryEntryContract and proceeds to manifest prep.
    On revise: records ReviewHistoryEntryContract with notes, resets generated_assets,
               and loops back to Stage 5 storyboard.
    """
    topic_id = state.get("topic_id", "topic_unknown")
    assets = state.get("generated_assets", [])
    formats = [a.get("format_type") for a in assets]

    payload = {
        "gate": "stage7_review",
        "topic_id": topic_id,
        "generated_assets_count": len(assets),
        "formats": formats,
        "message": "Final editorial review: approve assets for manifest or revise back to storyboard.",
    }

    decision = interrupt(payload)
    approved, action, notes = parse_gate_decision(decision, default_action="approve")

    new_status = (
        ReviewStatus.APPROVED
        if action == "approve"
        else (
            ReviewStatus.REJECTED if action == "reject" else ReviewStatus.NEEDS_REVIEW
        )
    )
    review_entry = ReviewHistoryEntryContract(
        topic_id=topic_id,
        asset_type="topic_assets",
        action=action,
        previous_status=ReviewStatus.NEEDS_REVIEW,
        new_status=new_status,
        notes=notes,
    )

    if approved:
        logger.info("Stage 7 APPROVED for topic %s", topic_id)
        return Command(
            goto="stage8_manifest_prep",
            update={
                "stage7_verdict": "approved",
                "review_history": [review_entry.model_dump()],
                "manifest_ready": True,
                "current_stage": "stage7_approved",
            },
        )
    else:
        logger.info("Stage 7 REVISED for topic %s with notes: %s", topic_id, notes)
        note = format_revision_note(
            "Stage 7 Review", notes, "Operator requested revisions at Stage 7"
        )
        update_dict: Dict[str, Any] = {
            "stage7_verdict": "revised",
            "review_history": [review_entry.model_dump()],
            "revision_notes": [note],
            "generated_assets": [],  # Clean slate: clears stale assets before re-fan-out
            "current_stage": "stage7_revised",
        }
        if isinstance(decision, dict) and "active_formats" in decision:
            update_dict["active_formats"] = decision["active_formats"]
        return Command(
            goto="stage5_storyboard",
            update=update_dict,
        )


def stage8_manifest_prep(state: ProductionGraphState) -> Dict[str, Any]:
    """Terminal handoff node preparing approved state for Stage 8 manifest compilation.

    Pure in-memory state transition with zero filesystem/disk writes or manifest assembly side effects.
    Stage 8 manifest persistence belongs exclusively to downstream manifest compilation services.
    """
    logger.info(
        "Workflow completed through Stage 7 for topic %s; ready for manifest",
        state.get("topic_id"),
    )
    return {
        "manifest_ready": True,
        "current_stage": "complete",
    }
