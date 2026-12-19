"""Pydantic models shared by the pipeline, the agent and the API.

Two families:
  * *Draft* models: what the Strands Agent is allowed to output. Note there is
    no numeric quantity field anywhere in a draft. The agent can only point at
    words that were said (``phrase_heard``) and a visual hint that Nova saw.
  * Final models: what the verifier produces after checking every claim against
    the transcript, the frames and the deterministic quantity rules.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator

from .quantity_rules import VISUAL_HINTS

Flame = Literal["off", "low", "medium", "high", "unknown"]

# ---------------------------------------------------------------------------
# Inputs to the agent
# ---------------------------------------------------------------------------


class TranscriptSegment(BaseModel):
    start: float
    end: float
    text: str
    confidence: float | None = None


class FrameObservation(BaseModel):
    """What Nova 2 Lite saw in one frame (closed vocabulary where it matters)."""

    t: float = Field(description="Seconds from video start")
    key: str | None = None
    ingredient: str | None = Field(default=None, description="Ingredient being added or handled, or null")
    action: str = Field(default="", description="Short action, e.g. 'pouring milk into pan'")
    vessel: str | None = None
    colour: str | None = None
    texture: str | None = None
    flame: Flame = "unknown"
    hand_quantity_hint: str = "none"
    visible_text: str | None = None
    confidence: float = 0.5

    @field_validator("hand_quantity_hint", mode="before")
    @classmethod
    def _hint_in_vocab(cls, v: object) -> str:
        v = str(v or "none").strip().lower().replace(" ", "_")
        return v if v in VISUAL_HINTS else "none"

    @field_validator("flame", mode="before")
    @classmethod
    def _flame(cls, v: object) -> str:
        v = str(v or "unknown").strip().lower()
        return v if v in ("off", "low", "medium", "high") else "unknown"

    @field_validator("confidence", mode="before")
    @classmethod
    def _conf(cls, v: object) -> float:
        try:
            return max(0.0, min(1.0, float(v)))  # type: ignore[arg-type]
        except (TypeError, ValueError):
            return 0.5


# ---------------------------------------------------------------------------
# Agent output (draft) - no numbers allowed for quantities
# ---------------------------------------------------------------------------


class AdditionDraft(BaseModel):
    ingredient: str = Field(description="Ingredient name in English with the Hindi name in brackets, e.g. 'Rice (chawal)'")
    phrase_heard: str | None = Field(
        default=None,
        description="EXACT words copied from the transcript that describe the amount (e.g. 'थोड़ा सा घी', 'दो गिलास चावल' or 'chawal se dugna paani'). "
        "null if the cook said nothing about the amount. Never paraphrase, never invent.",
    )
    visual_hint: str | None = Field(
        default=None,
        description=f"One of {VISUAL_HINTS} copied from a frame observation near this step, or null.",
    )
    hint_frame_t: float | None = Field(default=None, description="t of the frame where the visual_hint was seen")


class StepDraft(BaseModel):
    title: str = Field(description="2-5 word title in English, e.g. 'Wash the rice'")
    instruction: str = Field(description="One or two short sentences in simple English a first-time cook can follow")
    cue: str | None = Field(
        default=None,
        description="How to know this step is done, in English, from what was said or seen (how it looks, sounds or smells, e.g. 'the wash water runs almost clear'). null if unknown.",
    )
    start_t: float = Field(description="Step start, seconds")
    end_t: float = Field(description="Step end, seconds")
    evidence_frame_t: float = Field(description="t of the single best frame that shows this step")
    flame: Flame = "unknown"
    duration_phrase: str | None = Field(default=None, description="EXACT transcript words about time, e.g. 'teen seeti aane do' or '2 minute ubaalna', or null")
    additions: list[AdditionDraft] = Field(default_factory=list)


class RecipeDraft(BaseModel):
    title: str = Field(description="Dish name in English with the home name in brackets, e.g. 'Pressure Cooker Rice (cooker wale chawal)'")
    summary: str = Field(description="One-line description in simple English")
    servings_phrase: str | None = Field(default=None, description="EXACT transcript words about servings, or null")
    steps: list[StepDraft] = Field(min_length=1)


# ---------------------------------------------------------------------------
# Final recipe (after verification)
# ---------------------------------------------------------------------------

QuantitySource = Literal["spoken", "visual", "rule", "user", "none"]


class Quantity(BaseModel):
    amount_min: float | None = None
    amount_max: float | None = None
    unit: str | None = None
    display: str
    display_en: str = ""
    metric: str | None = None
    source: QuantitySource
    rule_id: str | None = None
    explanation: str = ""
    evidence_quote: str | None = None
    evidence_frame_t: float | None = None
    needs_confirmation: bool = False


class Addition(BaseModel):
    ingredient: str
    quantity: Quantity


class Flag(BaseModel):
    code: str
    reason: str
    frame_t: float | None = None
    resolved: bool = False


class Step(BaseModel):
    index: int
    title: str
    instruction: str
    cue: str | None = None
    start_t: float
    end_t: float
    evidence_frame_t: float
    evidence_frame_key: str | None = None
    flame: Flame = "unknown"
    duration_hint: str | None = None
    whistles: int | None = Field(default=None, description="Pressure-cooker whistles counted from the cook's words ('teen seeti')")
    heard: list[dict] = Field(default_factory=list, description="Transcript lines said during this step: [{t, text}]")
    seen: dict | None = Field(default=None, description="What the vision model saw in the step's frame: {t, text}")
    additions: list[Addition] = Field(default_factory=list)
    flags: list[Flag] = Field(default_factory=list)
    confirmed: bool = False
    edited_by_user: bool = False

    @property
    def open_flags(self) -> list[Flag]:
        return [f for f in self.flags if not f.resolved]


class IngredientLine(BaseModel):
    ingredient: str
    quantities: list[Quantity]
    first_step: int


class Recipe(BaseModel):
    recipe_id: str
    title: str
    summary: str
    servings_hint: str | None = None
    video_duration: float
    ingredients: list[IngredientLine]
    steps: list[Step]
    stats: dict = Field(default_factory=dict)
    model_info: dict = Field(default_factory=dict)

    def open_flag_count(self) -> int:
        return sum(len(s.open_flags) for s in self.steps)


# ---------------------------------------------------------------------------
# API payloads
# ---------------------------------------------------------------------------


class AdditionEdit(BaseModel):
    index: int
    ingredient: str | None = None
    amount_min: float | None = Field(default=None, ge=0, le=10000)
    amount_max: float | None = Field(default=None, ge=0, le=10000)
    unit: str | None = None
    display: str | None = Field(default=None, max_length=120)


class StepEdit(BaseModel):
    title: str | None = Field(default=None, max_length=80)
    instruction: str | None = Field(default=None, max_length=600)
    cue: str | None = Field(default=None, max_length=300)
    additions: list[AdditionEdit] = Field(default_factory=list)
    confirm: bool = True
    note: str | None = Field(default=None, max_length=300)
