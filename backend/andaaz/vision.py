"""Nova 2 Lite frame descriptions ("Dekhna").

Nova 2 Lite ignores the audio of a video, so we do not send it the video at all.
We send a batch of still frames (each labelled with its timestamp) through the
Bedrock Converse API and ask for a fixed JSON shape per frame. Quantities are
NOT asked for as numbers: Nova picks one value from a closed list of visual
hints (``VISUAL_HINTS``), which the deterministic rules later turn into a range.
"""

from __future__ import annotations

import json
import re
from typing import Any

from pydantic import ValidationError

from .quantity_rules import VISUAL_HINTS
from .schema import FrameObservation

SYSTEM_PROMPT = """You are the eyes of a cooking assistant. You look at still frames from a home cooking video \
recorded in an Indian kitchen (the cook speaks Hindi/Hinglish; you never hear the audio).
For EVERY frame you are given, describe only what is visible. Be literal. Never guess an amount as a number.
Return ONLY a JSON array, one object per frame, in the same order, with exactly these keys:
  "t": the frame timestamp in seconds (copy it from the label),
  "ingredient": the ingredient being added or handled in this frame in simple lowercase words, Hindi name first if obvious \
(e.g. "chawal (rice)", "paani (water)", "dal (lentils)", "namak (salt)", "ghee"), or null,
  "action": short present-tense action, max 8 words (e.g. "measuring rice with steel glass", "washing rice under tap", \
"closing pressure cooker lid", "steam coming from cooker whistle", "opening cooker, rice is cooked"),
  "vessel": the vessel or tool in focus (e.g. "pressure cooker", "steel glass", "katori", "thali", "kadhai"), or null,
  "colour": colour of the food/liquid in the pan, or null,
  "texture": texture or state (e.g. "raw grains", "cloudy wash water", "water above rice", "whistle steam", \
"fluffy cooked grains", "rolling boil", "thick"), or null,
  "flame": one of "off","low","medium","high","unknown" (judge by visible flame size; "unknown" if not visible),
  "hand_quantity_hint": exactly one of %s describing how much is being added in THIS frame ("none" if nothing is being added),
  "visible_text": any readable label text, or null,
  "confidence": 0 to 1, how sure you are about ingredient and action.
A steel glass/tumbler counts as a glass, a small steel bowl as a katori. Steam or a whistle from a pressure cooker \
is an action, not an ingredient.
Frames may be blurry or shaky: say "unknown"/null rather than guessing.""" % json.dumps(VISUAL_HINTS)


def build_messages(frames: list[dict[str, Any]], images: list[bytes], context_hint: str | None = None) -> list[dict]:
    content: list[dict] = []
    intro = f"There are {len(frames)} frames, in time order."
    if context_hint:
        intro += f" Context: {context_hint}"
    content.append({"text": intro})
    for frame, img in zip(frames, images):
        content.append({"text": f"Frame at t={frame['t']:.1f} seconds:"})
        content.append({"image": {"format": "jpeg", "source": {"bytes": img}}})
    content.append({"text": "Return the JSON array now. No prose, no markdown."})
    return [{"role": "user", "content": content}]


_JSON_ARRAY = re.compile(r"\[.*\]", re.DOTALL)


def parse_observations(text: str, frames: list[dict[str, Any]]) -> list[FrameObservation]:
    """Parse the model reply; tolerate code fences and stray prose; align to frames by t."""
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned)
    match = _JSON_ARRAY.search(cleaned)
    raw: list[Any] = []
    if match:
        try:
            raw = json.loads(match.group(0))
        except json.JSONDecodeError:
            raw = []
    by_t: dict[float, FrameObservation] = {}
    for i, obj in enumerate(raw if isinstance(raw, list) else []):
        if not isinstance(obj, dict):
            continue
        if "t" not in obj and i < len(frames):
            obj["t"] = frames[i]["t"]
        try:
            obs = FrameObservation(**obj)
        except ValidationError:
            continue
        # snap to the nearest real frame time
        nearest = min(frames, key=lambda f: abs(f["t"] - obs.t))
        obs.t = nearest["t"]
        obs.key = nearest["key"]
        by_t[obs.t] = obs
    out = []
    for f in frames:
        out.append(
            by_t.get(f["t"])
            or FrameObservation(t=f["t"], key=f["key"], action="(no description)", confidence=0.0)
        )
    return out


def describe_frames(bedrock_runtime, model_id: str, frames: list[dict[str, Any]], images: list[bytes]) -> tuple[list[FrameObservation], dict]:
    resp = bedrock_runtime.converse(
        modelId=model_id,
        system=[{"text": SYSTEM_PROMPT}],
        messages=build_messages(frames, images),
        inferenceConfig={"maxTokens": 4000, "temperature": 0},
    )
    text = "".join(block.get("text", "") for block in resp["output"]["message"]["content"])
    usage = resp.get("usage", {})
    return parse_observations(text, frames), usage
