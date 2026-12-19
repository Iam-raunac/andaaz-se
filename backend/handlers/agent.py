"""Pipeline step: run the Strands Agent, verify its draft, save the recipe for human review."""

from __future__ import annotations

import json
import logging

from andaaz import keys
from andaaz.agent import AgentSession, run_agent
from andaaz.schema import FrameObservation, TranscriptSegment
from andaaz.storage import get_json, now_iso, put_json, set_status
from andaaz.verifier import verify

log = logging.getLogger()
log.setLevel(logging.INFO)


def load_inputs(bucket: str, recipe_id: str, transcript_key: str, vision_keys: list[str]):
    transcript = get_json(transcript_key, bucket)
    segments = [TranscriptSegment(**s) for s in transcript.get("segments", [])]
    frames: list[FrameObservation] = []
    for key in vision_keys:
        frames.extend(FrameObservation(**o) for o in get_json(key, bucket)["observations"])
    frames.sort(key=lambda f: f.t)
    manifest = get_json(keys.frames_manifest_key(recipe_id), bucket)
    return segments, frames, float(manifest["duration"]), transcript.get("language")


def handler(event, _context):
    recipe_id = event["recipeId"]
    bucket = event["bucket"]
    vision_keys = [v["key"] for v in event["vision"]]
    set_status(recipe_id, "WRITING")

    segments, frames, duration, language = load_inputs(bucket, recipe_id, event["transcriptKey"], vision_keys)
    session = AgentSession(segments, frames, duration)
    draft, info = run_agent(session)
    recipe = verify(draft, recipe_id, segments, frames, duration, session.flags)
    recipe.model_info = {**info, "transcribe_language": language, "vision_model": event.get("visionModelId")}

    put_json(keys.agent_trace_key(recipe_id), {"trace": session.trace, "draft": draft.model_dump(), "info": info}, bucket)
    recipe_json = recipe.model_dump()
    put_json(keys.recipe_key(recipe_id), recipe_json, bucket)
    set_status(
        recipe_id,
        "REVIEW",
        recipeJson=json.dumps(recipe_json, ensure_ascii=False),
        title=recipe.title,
        openFlags=recipe.open_flag_count(),
        stepCount=len(recipe.steps),
        version=1,
        reviewReadyAt=now_iso(),
    )
    log.info("recipe %s ready: %d steps, %d open flags, stats %s", recipe_id, len(recipe.steps), recipe.open_flag_count(), recipe.stats)
    return {"recipeId": recipe_id, "steps": len(recipe.steps), "openFlags": recipe.open_flag_count()}
