"""S3 key layout, in one place so every Lambda agrees."""

from __future__ import annotations

ALLOWED_VIDEO_TYPES = {
    "video/mp4": "mp4",
    "video/quicktime": "mov",
    "video/webm": "webm",
    "video/x-matroska": "mkv",
    "video/3gpp": "3gp",
}


def upload_key(owner_id: str, recipe_id: str, ext: str) -> str:
    # uploads/<ownerId>/<recipeId>/video.<ext>  (Step Functions splits on "/")
    return f"uploads/{owner_id}/{recipe_id}/video.{ext}"


def audio_key(recipe_id: str) -> str:
    return f"work/{recipe_id}/audio.flac"


def frame_key(recipe_id: str, index: int) -> str:
    return f"work/{recipe_id}/frames/{index:04d}.jpg"


def frames_manifest_key(recipe_id: str) -> str:
    return f"work/{recipe_id}/frames.json"


def transcribe_output_key(recipe_id: str) -> str:
    return f"work/{recipe_id}/transcribe.json"


def transcript_key(recipe_id: str) -> str:
    return f"work/{recipe_id}/transcript.json"


def vision_batch_key(recipe_id: str, batch_index: int) -> str:
    return f"work/{recipe_id}/vision/{batch_index:03d}.json"


def agent_trace_key(recipe_id: str) -> str:
    return f"work/{recipe_id}/agent_trace.json"


def recipe_key(recipe_id: str) -> str:
    return f"recipes/{recipe_id}.json"


def tts_key(recipe_id: str, step_index: int, digest: str) -> str:
    return f"tts/{recipe_id}/{step_index:02d}-{digest}.mp3"
