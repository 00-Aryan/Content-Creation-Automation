"""Gaming track stub for Phase 3 modular architecture (Stage 3C)."""

from typing import Any, Dict

from content_creation.tracks.base import ProductionTopic, TrackMetadata, TrackPlugin


class GamingTrackStub(TrackPlugin):
    """Lightweight stub for the Gaming Clips track.

    Contains zero heavy dependencies (FFmpeg, OpenCV, Whisper) to ensure rapid startup
    and clean layer boundaries. Active implementation is scheduled for Stage 3C.
    """

    @property
    def metadata(self) -> TrackMetadata:
        return TrackMetadata(
            id="gaming",
            name="Gaming",
            description="Gaming clips, highlights, and meta breakdowns [Coming Soon in Stage 3C]",
            status="coming_soon",
            version="0.1.0",
            default_mode="manual",
            supported_modes=["manual"],
            output_formats=["cue_sheet"],
        )

    @property
    def config(self) -> Dict[str, Any]:
        return {
            "track_id": "gaming",
            "name": "Gaming",
            "status": "coming_soon",
            "target_stage": "Stage 3C",
        }

    def get_prompt(self, role_name: str) -> str:
        raise NotImplementedError(
            f"Prompt templates for Gaming track are coming soon (Stage 3C). Role '{role_name}' is not yet available."
        )

    def execute_chain(self, topic: ProductionTopic, **kwargs: Any) -> Any:
        raise NotImplementedError(
            "The Gaming track is currently in 'coming_soon' status and scheduled for Stage 3C."
        )
