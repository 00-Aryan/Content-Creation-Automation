"""Streamlit Page 1: Topic Collection Ingestion."""

import sys
from pathlib import Path

import streamlit as st

src_dir = str(Path(__file__).resolve().parent.parent.parent.parent)
if src_dir not in sys.path:
    sys.path.insert(0, src_dir)

from content_creation.ui.components.status import (
    format_category,
    render_api_health,
    render_track_and_mode_selectors,
)
from content_creation.ui.services.client import ServiceClient
from content_creation.ui.state.session import (
    get_selected_topic_id,
    init_session_state,
    set_selected_topic_id,
)


def main() -> None:
    st.set_page_config(page_title="📥 1. Collect", page_icon="📡", layout="wide")
    init_session_state()
    client = ServiceClient()
    render_api_health(client.is_generation_available())
    render_track_and_mode_selectors()

    st.markdown("# 📡 Topic Ingestion & Collection")
    st.markdown("---")

    staged_items = client.list_staged_topics()
    staged_count = len(staged_items)

    # Manual Custom Topic Form
    st.markdown("### ✍️ Add Custom Topic / Idea")
    with st.form("manual_topic_form", clear_on_submit=True):
        col_form1, col_form2 = st.columns([2, 1])
        with col_form1:
            manual_title = st.text_input(
                "Topic Title *",
                placeholder="e.g. FlashAttention-3: Fast and Accurate Attention",
            )
            manual_notes = st.text_area(
                "Notes / Research Excerpt *",
                placeholder="Key findings, abstract, notes, or paper highlights...",
            )
        with col_form2:
            manual_url = st.text_input(
                "Source URL (Optional)",
                placeholder="https://arxiv.org/abs/...",
            )
            manual_source = st.text_input(
                "Source Identifier",
                value="manual",
                placeholder="e.g. manual, arxiv, twitter",
            )
            pin_to_prod = st.checkbox(
                "📌 Pin to Production Queue (Phase 3A)", value=True
            )
        submit_manual = st.form_submit_button(
            "➕ Add to Staging Queue", type="primary", width="stretch"
        )

        if submit_manual:
            clean_title = manual_title.strip()
            clean_notes = manual_notes.strip()
            if not clean_title:
                st.error("Topic title is required.")
            elif not clean_notes:
                st.error("Notes or research excerpt is required.")
            else:
                try:
                    created_item = client.create_manual_topic(
                        title=clean_title,
                        notes=clean_notes,
                        url=manual_url.strip(),
                        source_id=manual_source.strip(),
                    )
                    active_track = st.session_state.get("active_track", "education")
                    client.create_production_topic(
                        title=clean_title,
                        raw_context=clean_notes,
                        track_id=active_track,
                        source_type="manual",
                        pinned=pin_to_prod,
                    )
                    st.success(
                        f"Added '{created_item.title}' to staging & production queue ({created_item.id[:8]})."
                    )
                    st.rerun()
                except Exception as e:
                    st.error(f"Failed to add manual topic: {e}")

    st.markdown("---")
    st.markdown("### 📡 Fetch Candidate Topics")
    st.caption(
        "Minimal topic fetch populates candidate topics for single-item selection."
    )
    col1, col2 = st.columns([1, 2])

    with col1:
        run_btn = st.button("📥 Fetch Topics", type="primary", width="stretch")

    with col2:
        if run_btn:
            with st.status("Fetching candidate topics...", expanded=True) as status:
                try:
                    timed = client.collect_topics()
                    res = timed.result
                    st.write(f"Duration: `{timed.duration_seconds:.2f}s`")
                    st.write(f"Items collected: `{res.count}`")
                    status.update(label="Topic fetch completed.", state="complete")
                    st.success(f"Fetch completed. Found {res.count} items.")
                    st.rerun()
                except Exception as e:
                    status.update(label="Topic fetch failed.", state="error")
                    st.error(f"Fetch topics failed: {e}")
        else:
            if staged_count > 0:
                st.info(f"{staged_count} staged topics ready in queue.")
            else:
                st.info("Run feed collection to download papers.")

    st.markdown("---")
    st.markdown("### 📥 Candidate Topics (Select 1 Only)")
    st.caption(
        "Select at most 1 candidate topic to advance. Selecting a topic automatically unchecks any prior selection."
    )

    # Deduplicate staged items by id / topic_id
    deduped_staged = []
    seen_ids = set()
    for item in staged_items:
        tid = getattr(item, "id", None) or getattr(item, "topic_id", None)
        if tid and tid not in seen_ids:
            seen_ids.add(tid)
            deduped_staged.append(item)
        elif not tid:
            deduped_staged.append(item)

    current_selected_id = get_selected_topic_id()

    # Pre-synchronize checkbox selection: enforce single-selection invariant (max_selected = 1)
    new_selection = None
    for item in deduped_staged:
        tid = getattr(item, "id", None) or getattr(item, "topic_id", None)
        chk_key = f"select_topic_{tid}"
        if st.session_state.get(chk_key, False) and tid != current_selected_id:
            new_selection = tid
            break

    if new_selection:
        current_selected_id = new_selection
        set_selected_topic_id(new_selection)
        for item in deduped_staged:
            tid = getattr(item, "id", None) or getattr(item, "topic_id", None)
            st.session_state[f"select_topic_{tid}"] = tid == new_selection
    elif (
        current_selected_id
        and f"select_topic_{current_selected_id}" in st.session_state
        and not st.session_state.get(f"select_topic_{current_selected_id}", False)
    ):
        set_selected_topic_id(None)
        current_selected_id = None

    if deduped_staged:
        for item in deduped_staged:
            chk_key = f"select_topic_{item.id}"
            if chk_key not in st.session_state:
                st.session_state[chk_key] = item.id == current_selected_id
            col_chk, col_info = st.columns([1, 9])
            with col_chk:
                st.checkbox(
                    "Select",
                    key=chk_key,
                    help="Select 1 topic only",
                )
            with col_info:
                cat_name = format_category(item.category)
                st.markdown(
                    f"**{item.title}** (`{item.id[:8]}`) — *{cat_name}* | Source: `{item.source}`"
                )
                if getattr(item, "excerpt", None):
                    st.caption(f"{item.excerpt[:140]}...")

        st.markdown("---")
        data = []
        for item in deduped_staged:
            data.append(
                {
                    "Selected": "✅" if item.id == get_selected_topic_id() else "",
                    "ID": item.id[:8],
                    "Title": item.title,
                    "Source": item.source,
                    "Category": format_category(item.category),
                    "Published At": item.published_at,
                    "Author": item.author,
                }
            )
        st.dataframe(data, width="stretch")
    else:
        st.info(
            "No staged topics found in pipeline storage. Trigger feed collection above to ingest topics."
        )

    st.markdown("---")
    st.markdown("### 📌 Phase 3A Pinned Production Queue")
    st.caption(
        "Only topics with **PINNED** status can enter the convergent LLM creative chain."
    )

    prod_topics = client.list_production_topics()
    # Deduplicate production queue by id / topic_id
    deduped_prod = []
    seen_prod_ids = set()
    if prod_topics:
        for p_topic in prod_topics:
            ptid = getattr(p_topic, "id", None) or getattr(p_topic, "topic_id", None)
            if ptid and ptid not in seen_prod_ids:
                seen_prod_ids.add(ptid)
                deduped_prod.append(p_topic)
            elif not ptid:
                deduped_prod.append(p_topic)

    if deduped_prod:
        for p_topic in deduped_prod:
            col_info, col_act = st.columns([4, 1])
            with col_info:
                badge = "🟢 PINNED" if p_topic.is_pinned else "⚪ DRAFT"
                st.markdown(f"**{badge}** `{p_topic.display_label}`")
                if p_topic.raw_context:
                    st.caption(f"Context: {p_topic.raw_context[:140]}...")
            with col_act:
                if p_topic.is_pinned:
                    if st.button("Unpin", key=f"unpin_{p_topic.id}"):
                        client.unpin_production_topic(p_topic.id)
                        st.rerun()
                else:
                    if st.button("📌 Pin", key=f"pin_{p_topic.id}", type="primary"):
                        client.pin_production_topic(p_topic.id)
                        st.rerun()
    else:
        st.info(
            "No production topics enqueued yet. Add a custom topic above to enqueue."
        )

    st.markdown("---")
    # Enforce strict single-topic advance
    active_selected_topic = get_selected_topic_id()
    if active_selected_topic:
        st.success(
            f"✓ 1 Topic Selected: `{active_selected_topic[:8]}` ready to advance."
        )
        try:
            st.page_link(
                "pages/2_topic_pipeline.py",
                label="Next: Score Topics in Pipeline ➡️",
                icon="⚖️",
            )
        except Exception:
            st.caption("Next: Score Topics in Pipeline ➡️ (pages/2_topic_pipeline.py)")
    else:
        st.warning("⚠️ Select 1 candidate topic above to advance to scoring.")
        st.button(
            "Next: Score Topics in Pipeline ➡️", disabled=True, key="next_disabled_btn"
        )


if __name__ == "__main__":
    main()
