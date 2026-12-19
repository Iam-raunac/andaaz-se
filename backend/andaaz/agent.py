"""The "Jodna" step: a Strands Agent that merges what was SAID with what was SEEN.

The agent reads the timed transcript (Amazon Transcribe) and the frame timeline
(Nova 2 Lite), uses tools to zoom into time windows, and writes a step-by-step
recipe draft. It never writes a quantity number: it copies the exact words that
were said and the visual hint that was seen, and ``verifier.verify`` turns those
into quantities with deterministic rules.
"""

from __future__ import annotations

import json
import logging
import time
from typing import Any

from . import config, quantity_rules
from .schema import FrameObservation, RecipeDraft, TranscriptSegment
from .transcript import fmt_t, to_prompt_lines, window

log = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are "Andaaz Se", an assistant that writes down a family recipe from a home cooking video, \
so that a first-timer cooking alone (say, a grandchild in a hostel) can follow it.

You get two timelines of the SAME video:
  SAID: what the cook said (Amazon Transcribe, Hindi/Hinglish, often Devanagari script, may have errors),
  SAW:  what a vision model saw in still frames every few seconds (ingredient, action, flame, hand_quantity_hint).

Your job: merge them into clear, ordered cooking steps.

Rules you must follow:
1. One step = one thing the cook does (e.g. measure rice, wash rice, add water, close the cooker, wait for whistles, \
let the pressure go, open and serve). Keep the video order.
2. Write title, summary, instruction and cue in simple, clear ENGLISH, short sentences, like a friend explaining. \
Name ingredients in English with the Hindi name in brackets, e.g. "Rice (chawal)", "Water (paani)". \
Keep the cook's own Hindi words only where they are the point, in quotes (e.g. wash until the water is clear, "jitna ganda utni baar").
3. QUANTITIES: you must NEVER write a number or amount yourself. For each ingredient added in a step, fill an \
"addition" with:
     - phrase_heard: the EXACT words from SAID about the amount (copy them character by character, in the original script), \
or null if nothing was said about the amount;
     - visual_hint + hint_frame_t: the hand_quantity_hint value from a SAW frame inside the step, or null.
   Use the normalise_quantity tool to check what the rules will make of a phrase. Do not put amounts in the instruction text.
4. cue = how the cook knows the step is done: what it LOOKS, sounds or smells like (e.g. "the wash water runs almost clear", \
"water sits just above the rice", "the cooker whistles", "grains are soft and separate"). Take it from SAID or SAW only. \
Prefer what SAW shows, because that is what a first-timer can check with their own eyes. If neither shows it, use null.
5. evidence_frame_t = the t of the single SAW frame that best shows the step.
6. If SAID and SAW disagree (e.g. the cook says dal but the frame shows rice), or the frames are too blurry to know, \
call flag_uncertain for that step with a short English reason. Flag rather than guess.
7. duration_phrase / servings_phrase: EXACT words from SAID, or null. In a pressure cooker time is counted in whistles \
("teen seeti aane do", "do सीटी"): copy those words into duration_phrase of the step where the cooker is on the flame.
   Water for rice/dal is often said relative to the grain ("chawal se dugna paani", "ek ungli upar tak paani"): \
copy those words as phrase_heard of the water addition, exactly as said. The rules turn them into an amount.
8. Use the tools get_transcript, get_frames and find_said to look closely at any time window before you write a step.
9. Write steps only for the dish being cooked in this video. Food that was made earlier and is only served or shown \
(e.g. dal already cooked, kept on the side) gets no step and no ingredient; if the cook says it was made before, skip it.
"""


class AgentSession:
    """Holds the data for one recipe and records every tool call (shown in the UI as the agent trace)."""

    def __init__(self, segments: list[TranscriptSegment], frames: list[FrameObservation], duration: float):
        self.segments = segments
        self.frames = frames
        self.duration = duration
        self.flags: dict[int, list[dict]] = {}
        self.trace: list[dict] = []

    def record(self, tool: str, args: dict, result: Any) -> None:
        self.trace.append({"tool": tool, "args": args, "result_preview": str(result)[:400], "at": round(time.time(), 2)})

    # -- tool bodies (plain methods, unit-testable without an LLM) ------------
    def get_transcript(self, start_seconds: float, end_seconds: float) -> str:
        lines = to_prompt_lines(window(self.segments, start_seconds, end_seconds))
        out = "\n".join(lines) or "(nothing was said in this window)"
        self.record("get_transcript", {"start": start_seconds, "end": end_seconds}, out)
        return out

    def get_frames(self, start_seconds: float, end_seconds: float) -> str:
        sel = [f for f in self.frames if start_seconds <= f.t <= end_seconds]
        out = "\n".join(frame_line(f) for f in sel) or "(no frames in this window)"
        self.record("get_frames", {"start": start_seconds, "end": end_seconds}, out)
        return out

    def find_said(self, words: str) -> str:
        norm = quantity_rules.normalise_text(words)
        hits = [s for s in self.segments if norm and norm in quantity_rules.normalise_text(s.text)]
        out = "\n".join(to_prompt_lines(hits)) or f'"{words}" was not found word for word. Copy the spelling from the transcript.'
        self.record("find_said", {"words": words}, out)
        return out

    def normalise_quantity(self, phrase: str | None, ingredient: str, visual_hint: str | None = None) -> str:
        res = quantity_rules.resolve(phrase, ingredient, visual_hint)
        out = json.dumps(
            {"result": None, "note": "No rule matched; set phrase_heard to null and flag the step."}
            if res is None
            else {"display": res.display, "source": res.source, "rule_id": res.rule_id, "needs_confirmation": res.needs_confirmation},
            ensure_ascii=False,
        )
        self.record("normalise_quantity", {"phrase": phrase, "ingredient": ingredient, "visual_hint": visual_hint}, out)
        return out

    def flag_uncertain(self, step_number: int, reason: str, frame_t: float | None = None) -> str:
        idx = max(0, int(step_number) - 1)
        self.flags.setdefault(idx, []).append({"reason": reason[:300], "frame_t": frame_t})
        self.record("flag_uncertain", {"step_number": step_number, "reason": reason, "frame_t": frame_t}, "flagged")
        return f"Step {step_number} flagged: {reason}"


def frame_line(f: FrameObservation) -> str:
    parts = [f"[{fmt_t(f.t)} t={f.t:g}]", f.action or "-"]
    if f.ingredient:
        parts.append(f"ingredient={f.ingredient}")
    if f.hand_quantity_hint != "none":
        parts.append(f"hand_quantity_hint={f.hand_quantity_hint}")
    if f.flame != "unknown":
        parts.append(f"flame={f.flame}")
    if f.colour:
        parts.append(f"colour={f.colour}")
    if f.texture:
        parts.append(f"texture={f.texture}")
    parts.append(f"conf={f.confidence:.1f}")
    return " | ".join(parts)


def build_prompt(session: AgentSession) -> str:
    said = "\n".join(to_prompt_lines(session.segments)) or "(no speech found in the audio: write the steps from SAW only; every quantity will be flagged)"
    saw = "\n".join(frame_line(f) for f in session.frames)
    return (
        f"Video length: {session.duration:.1f} seconds ({fmt_t(session.duration)}).\n\n"
        f"=== SAID (transcript) ===\n{said}\n\n=== SAW (frames) ===\n{saw}\n\n"
        "Write the recipe draft now. Remember: exact quotes only, no numbers of your own, flag anything unsure."
    )


def make_tools(session: AgentSession) -> list:
    from strands import tool  # imported lazily: only the agent Lambda bundles strands

    @tool
    def get_transcript(start_seconds: float, end_seconds: float) -> str:
        """Get what the cook SAID between two times (seconds), with timestamps."""
        return session.get_transcript(start_seconds, end_seconds)

    @tool
    def get_frames(start_seconds: float, end_seconds: float) -> str:
        """Get what the vision model SAW in frames between two times (seconds)."""
        return session.get_frames(start_seconds, end_seconds)

    @tool
    def find_said(words: str) -> str:
        """Search the transcript for exact words and return the lines (with time) that contain them. Use it to copy phrase_heard exactly."""
        return session.find_said(words)

    @tool
    def normalise_quantity(ingredient: str, phrase: str | None = None, visual_hint: str | None = None) -> str:
        """Ask the fixed quantity rules what a spoken phrase (e.g. 'थोड़ा सा') and/or a visual hint (e.g. 'spoon_heaped') means for an ingredient. Rules, not AI."""
        return session.normalise_quantity(phrase, ingredient, visual_hint)

    @tool
    def flag_uncertain(step_number: int, reason: str, frame_t: float | None = None) -> str:
        """Flag a step (1-based number) that a human must confirm, with a short Hinglish reason and the frame time that shows the doubt."""
        return session.flag_uncertain(step_number, reason, frame_t)

    return [get_transcript, get_frames, find_said, normalise_quantity, flag_uncertain]


def run_agent(session: AgentSession, model_id: str | None = None, attempts: int = 2) -> tuple[RecipeDraft, dict]:
    """Run the Strands agent and return (draft, info). Retries once with a fresh agent on bad output."""
    from botocore.config import Config
    from strands import Agent
    from strands.models import BedrockModel
    from strands.types.exceptions import StructuredOutputException

    model_kwargs: dict[str, Any] = {
        "model_id": model_id or config.AGENT_MODEL_ID,
        "region_name": config.REGION,
        "temperature": 0.2,
        "max_tokens": 8000,
        "boto_client_config": Config(read_timeout=300, retries={"max_attempts": 6, "mode": "adaptive"}),
    }
    if config.GUARDRAIL_ID and config.GUARDRAIL_VERSION:
        model_kwargs.update(guardrail_id=config.GUARDRAIL_ID, guardrail_version=config.GUARDRAIL_VERSION, guardrail_trace="enabled")

    last_error: Exception | None = None
    for attempt in range(1, attempts + 1):
        agent = Agent(
            model=BedrockModel(**model_kwargs),
            system_prompt=SYSTEM_PROMPT,
            tools=make_tools(session),
            callback_handler=None,
        )
        started = time.time()
        try:
            result = agent(build_prompt(session), structured_output_model=RecipeDraft)
            draft = result.structured_output
            if draft is None:
                raise ValueError("agent returned no structured output")
            if not isinstance(draft, RecipeDraft):
                draft = RecipeDraft.model_validate(draft)
            info = {
                "model_id": model_kwargs["model_id"],
                "guardrail": bool(config.GUARDRAIL_ID),
                "attempt": attempt,
                "seconds": round(time.time() - started, 1),
                "tool_calls": len(session.trace),
                "usage": _usage(result),
            }
            return draft, info
        except (StructuredOutputException, ValueError) as exc:  # pydantic ValidationError is a ValueError
            last_error = exc
            log.warning("agent attempt %s failed: %s", attempt, exc)
            session.record("retry", {"attempt": attempt}, str(exc))
    raise RuntimeError(f"Strands agent failed after {attempts} attempts: {last_error}")


def _usage(result: Any) -> dict:
    try:
        usage = result.metrics.accumulated_usage
        return {k: usage.get(k) for k in ("inputTokens", "outputTokens", "totalTokens")}
    except Exception:  # metrics shape differs between strands versions; usage is only informational
        return {}
