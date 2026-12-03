from typing import Any, Mapping

import streamlit as st


def render_header() -> None:
    """Renders the top header/status section of the application shell."""
    st.markdown("# 🚀 Editorial Content Pipeline Dashboard")
    st.markdown("---")


def render_api_health(is_available: bool) -> None:
    """Displays generic system environment and generation availability status."""
    st.sidebar.markdown("### 🔑 System Health")

    if is_available:
        st.sidebar.success("Generation Service: Available")
    else:
        st.sidebar.error("Generation Service: Unavailable")


def render_track_and_mode_selectors() -> tuple[str, str]:
    """Renders Track Selector and Mode Selector in the Streamlit sidebar.

    Enforces Phase 3A active focus on Education Track + Manual Mode while providing
    clear coming soon / deferred status indicators for Gaming and RSS.
    """
    st.sidebar.markdown("### 🎯 Content Track & Mode")

    track_options = {
        "Education": "education",
        "Gaming [Coming Soon]": "gaming",
    }
    selected_track_label = st.sidebar.selectbox(
        "Content Track",
        options=list(track_options.keys()),
        index=0,
        help="Select active domain track. Gaming is scheduled for Stage 3C.",
        key="sidebar_track_selector",
    )
    selected_track = track_options[selected_track_label]
    st.session_state["active_track"] = selected_track

    mode_options = {
        "Manual": "manual",
        "Auto RSS [Stage 3B]": "rss",
    }
    selected_mode_label = st.sidebar.selectbox(
        "Ingestion Mode",
        options=list(mode_options.keys()),
        index=0,
        help="Manual entry is active for Stage 3A. Auto RSS feed ingestion is deferred to Stage 3B.",
        key="sidebar_mode_selector",
    )
    selected_mode = mode_options[selected_mode_label]
    st.session_state["active_mode"] = selected_mode

    if selected_track == "gaming":
        st.sidebar.info("🎮 Gaming Track is in coming_soon status (Stage 3C).")
    if selected_mode == "rss":
        st.sidebar.info("📡 Auto RSS Ingestion is deferred to Stage 3B.")

    return selected_track, selected_mode


def render_metric_cards(metric_counts: Mapping[str, int]) -> None:
    """Renders the top pipeline stages metric summary cards.

    Expects counts resolved through the UI service adapter.
    """
    st.markdown("### 📊 Pipeline Queue Metrics")

    col1, col2, col3, col4, col5 = st.columns(5)

    col1.metric("Staged Topics", metric_counts.get("staged", 0))
    col2.metric("Scored Topics", metric_counts.get("scored", 0))
    col3.metric("Briefs", metric_counts.get("briefs", 0))
    col4.metric("Storyboards", metric_counts.get("storyboards", 0))
    col5.metric("Topic Manifests", metric_counts.get("manifests", 0))


def format_category(category: Any) -> str:
    """Format category enum or string into a clean operator-facing label.

    Examples:
    - TopicCategory.CONCEPT / "concept" -> "Concept"
    - "ai_safety" -> "Ai Safety"
    - None -> "Unknown"
    """
    if category is None:
        return "Unknown"

    val = category.value if hasattr(category, "value") else str(category)
    if "TopicCategory." in val:
        val = val.split("TopicCategory.")[1]
    val_clean = val.strip().replace("_", " ")
    return val_clean.title() if val_clean else "Unknown"


def format_source_url(url: Any, label: str = "Read Paper/Link") -> str:
    """Format URL into markdown text.

    Uses a clickable markdown link for HTTP/HTTPS URLs, and plain monospace
    backticks for non-HTTP URNs (e.g. urn:manual:...) to avoid broken <a> tags.
    """
    if not url:
        return "`None`"

    url_str = str(url).strip()
    if url_str.startswith("http://") or url_str.startswith("https://"):
        return f"[{label}]({url_str})"
    return f"`{url_str}`"


def format_review_status(status: Any) -> str:
    """Format review status into a human-readable operator-facing label.

    - ReviewStatus.APPROVED / "approved" / "ReviewStatus.APPROVED" -> "Approved"
    - ReviewStatus.REJECTED / "rejected" / "ReviewStatus.REJECTED" -> "Rejected"
    - ReviewStatus.NEEDS_REVIEW / "needs_review" / "ReviewStatus.NEEDS_REVIEW" -> "Needs review"
    - ReviewStatus.DRAFT / "draft" / "ReviewStatus.DRAFT" -> "Draft"
    - ReviewStatus.REVIEWED / "reviewed" / "ReviewStatus.REVIEWED" -> "Reviewed"
    """
    if status is None:
        return "Unknown"

    val = status.value if hasattr(status, "value") else str(status)

    if val.startswith("ReviewStatus."):
        val = val.split("ReviewStatus.")[1]

    val_clean = val.strip().lower()

    mapping = {
        "draft": "Draft",
        "needs_review": "Needs review",
        "reviewed": "Reviewed",
        "approved": "Approved",
        "rejected": "Rejected",
    }

    if val_clean in mapping:
        return mapping[val_clean]

    if "_" in val:
        return val.replace("_", " ").capitalize()
    return val.capitalize()


def format_timestamp(ts: Any) -> str:
    """Format an ISO timestamp or datetime object into readable operator-facing text.

    Examples:
    - datetime(2026, 5, 19, 11, 11, 24, tzinfo=timezone.utc) -> "May 19, 2026, 11:11 AM UTC"
    - "2026-05-19T11:11:24.481514+00:00" -> "May 19, 2026, 11:11 AM UTC"
    - "2026-05-19" -> "May 19, 2026"
    - None / malformed -> "Not available"
    """
    if not ts:
        return "Not available"

    from datetime import date, datetime

    # Note: datetime is a subclass of date, so check datetime first
    if isinstance(ts, datetime):
        if ts.tzinfo:
            tz_name = ts.tzname() or ts.strftime("%z")
            if tz_name in (
                "UTC",
                "+0000",
                "GMT",
                "Coordinated Universal Time",
                "UTC+00:00",
            ):
                tz_display = "UTC"
            elif tz_name.startswith("UTC+") or tz_name.startswith("UTC-"):
                tz_display = tz_name[3:]
            elif tz_name.startswith("+") or tz_name.startswith("-"):
                if len(tz_name) == 5:
                    tz_display = f"{tz_name[:3]}:{tz_name[3:]}"
                else:
                    tz_display = tz_name
            else:
                tz_display = tz_name
            return ts.strftime(f"%B %d, %Y, %I:%M %p {tz_display}")
        else:
            return ts.strftime("%B %d, %Y, %I:%M %p")

    if isinstance(ts, date):
        return ts.strftime("%B %d, %Y")

    if not isinstance(ts, str):
        ts = str(ts)

    ts_clean = ts.strip()
    if not ts_clean or ts_clean.lower() in ("none", "n/a", "null", "undefined"):
        return "Not available"

    try:
        val = ts_clean
        if val.endswith("Z"):
            val = val[:-1] + "+00:00"

        # If it's a date only (e.g. YYYY-MM-DD)
        if len(val) == 10 and val.count("-") == 2:
            dt = datetime.strptime(val, "%Y-%m-%d").date()
            return dt.strftime("%B %d, %Y")

        dt = datetime.fromisoformat(val)
        return format_timestamp(dt)
    except Exception:
        return str(ts_clean)
