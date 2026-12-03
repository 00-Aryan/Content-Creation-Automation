"""StateGraph assembly and compilation for Stages 3-7 production workflow."""

from typing import Optional

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from content_creation.workflow.graph.nodes import (
    collect_assets,
    fan_out_assets,
    fan_out_node,
    generate_single_asset,
    route_stage3_critic,
    stage3_brief,
    stage3_critic,
    stage4_content_intelligence,
    stage5_approval,
    stage5_storyboard,
    stage7_review,
    stage8_manifest_prep,
)
from content_creation.workflow.graph.state import ProductionGraphState


def build_production_graph(
    checkpointer: Optional[BaseCheckpointSaver] = None,
) -> CompiledStateGraph:
    """Construct and compile the production LangGraph for Stages 3-7.

    Architecture:
      Stage 3 (Synthesis + Critic with Bounded Retries)
         ↓
      Stage 4 (Content Intelligence)
         ↓
      Stage 5 (Extensible Storyboard Planning + Approval Gate)
         ↓
      Stage 6 (Parallel Send() Asset Fan-Out across Planned Formats)
         ↓
      Stage 7 (Final Review Gate + ReviewHistoryEntry Recording)
         ↓
      Stage 8 (Manifest Preparation Ready)

    Args:
        checkpointer: Durable checkpointer (e.g. SqliteSaver). Required for
                      interrupt/resume human-in-the-loop gates.

    Returns:
        CompiledStateGraph executable with .invoke() / .stream()
    """
    workflow = StateGraph(ProductionGraphState)

    # Add Nodes
    workflow.add_node("stage3_brief", stage3_brief)
    workflow.add_node("stage3_critic", stage3_critic)
    workflow.add_node("stage4_content_intelligence", stage4_content_intelligence)
    workflow.add_node("stage5_storyboard", stage5_storyboard)
    workflow.add_node("stage5_approval", stage5_approval)
    workflow.add_node("fan_out_node", fan_out_node)
    workflow.add_node("generate_single_asset", generate_single_asset)
    workflow.add_node("collect_assets", collect_assets)
    workflow.add_node("stage7_review", stage7_review)
    workflow.add_node("stage8_manifest_prep", stage8_manifest_prep)

    # Linear and Conditional Flow
    workflow.add_edge(START, "stage3_brief")
    workflow.add_edge("stage3_brief", "stage3_critic")
    workflow.add_conditional_edges(
        "stage3_critic",
        route_stage3_critic,
        ["stage4_content_intelligence", "stage3_brief"],
    )
    workflow.add_edge("stage4_content_intelligence", "stage5_storyboard")
    workflow.add_edge("stage5_storyboard", "stage5_approval")

    # Fan-Out to Workers
    workflow.add_conditional_edges(
        "fan_out_node",
        fan_out_assets,
        ["generate_single_asset"],
    )
    workflow.add_edge("generate_single_asset", "collect_assets")
    workflow.add_edge("collect_assets", "stage7_review")

    # Stage 8 Manifest Ready
    workflow.add_edge("stage8_manifest_prep", END)

    return workflow.compile(checkpointer=checkpointer)
