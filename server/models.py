"""Pydantic data contracts for Shotz.ai."""

from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field


ModeType = Literal["pickleball", "guitar", "livestream", "general"]
SourceType = Literal[
    "cv_motion_audio",
    "audio_fft",
    "claude_director",
    "deterministic_director",
    "user_correction",
    "pre_annotated_fallback",
]


class ScoreState(BaseModel):
    source: str = "manual_or_detected"
    label_a: str = "Team Near"
    label_b: str = "Team Far"
    player_a: int = 4
    player_b: int = 3
    verified: bool = False


class DetectedEvent(BaseModel):
    event_id: str
    type: str
    start_seconds: float
    end_seconds: float
    timestamp_seconds: float
    confidence: float = Field(ge=0.0, le=1.0)
    source: str = "cv_motion_audio"
    label: str = ""
    metadata: Dict[str, Any] = Field(default_factory=dict)


class TrackedBox(BaseModel):
    id: str
    label: str
    team: str = "A"
    x: float
    y: float
    w: float
    h: float
    energy: float = 0.0


class FrameTelemetry(BaseModel):
    t: float
    motion_energy: float
    audio_rms: float
    tracks: List[TrackedBox] = Field(default_factory=list)


class GraphicInstruction(BaseModel):
    id: str
    type: Literal[
        "scoreboard",
        "lower_third",
        "rally_badge",
        "chord_hud",
        "speed_ramp",
        "zoom_focus",
        "viral_caption",
        "end_card",
    ]
    start_seconds: float
    end_seconds: float
    text: str = ""
    subtext: str = ""
    params: Dict[str, Any] = Field(default_factory=dict)


class HighlightClipPlan(BaseModel):
    clip_id: str
    title: str
    start_seconds: float
    end_seconds: float
    reason: str
    confidence: float = 0.85
    aspect_ratio: str = "16:9"
    exported_url: Optional[str] = None
    exported_vertical_url: Optional[str] = None


class FilterStyleConfig(BaseModel):
    preset: str = "espn_pro"
    label: str = "ESPN Pro Broadcast"
    illustration_mode: bool = False
    contrast: float = 1.12
    saturation: float = 1.15
    vignette: float = 0.25
    accent_color: str = "#00f5a0"
    secondary_color: str = "#00d9f5"
    hud_style: str = "broadcast_glass"


class DirectorPlan(BaseModel):
    project_id: str
    mode: ModeType = "pickleball"
    title: str = "Shotz.ai Broadcast Cut"
    subtitle: str = "AI-Directored Highlight Reel"
    aspect_ratio: str = "16:9"
    filter: FilterStyleConfig = Field(default_factory=FilterStyleConfig)
    score: ScoreState = Field(default_factory=ScoreState)
    graphics: List[GraphicInstruction] = Field(default_factory=list)
    highlights: List[HighlightClipPlan] = Field(default_factory=list)
    summary: str = ""
    assistant_reply: str = ""
    applied_by: str = "deterministic_director"
    prompt_history: List[str] = Field(default_factory=list)


class AnalysisResult(BaseModel):
    video_id: str
    filename: str
    mode: ModeType
    duration_seconds: float
    fps: float
    width: int
    height: int
    has_audio: bool
    events: List[DetectedEvent]
    telemetry: List[FrameTelemetry]
    waveform: List[float]
    motion_curve: List[float]
    score: ScoreState
    notes: List[str] = Field(default_factory=list)


class CreateProjectRequest(BaseModel):
    name: str = "Pickleball Rally Demo"
    mode: ModeType = "pickleball"
    source_type: Literal["sample", "upload", "livestream"] = "sample"
    livestream_url: Optional[str] = None
    max_seconds: int = Field(default=35, ge=8, le=90)


class DirectorPromptRequest(BaseModel):
    prompt: str
    mode: Optional[ModeType] = None


class EventUpdateRequest(BaseModel):
    events: Optional[List[DetectedEvent]] = None
    score: Optional[ScoreState] = None


class RenderRequest(BaseModel):
    export_vertical_clips: bool = True
    include_overlays: bool = True
