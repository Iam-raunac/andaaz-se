"""Pipeline step: Transcribe JSON -> clean timed segments (work/<id>/transcript.json)."""

from __future__ import annotations

import logging

from andaaz import keys
from andaaz.storage import get_json, put_json
from andaaz.transcript import detected_language, parse_transcribe_json

log = logging.getLogger()
log.setLevel(logging.INFO)


def handler(event, _context):
    recipe_id = event["recipeId"]
    bucket = event["bucket"]
    out_key = keys.transcript_key(recipe_id)
    if not event.get("hasAudio", True):
        put_json(out_key, {"language": None, "segments": [], "note": "video had no audio"}, bucket)
        return {"transcriptKey": out_key, "segmentCount": 0, "language": None}
    doc = get_json(keys.transcribe_output_key(recipe_id), bucket)
    segments = parse_transcribe_json(doc)
    language = detected_language(doc) or event.get("languageCode")
    put_json(out_key, {"language": language, "segments": [s.model_dump() for s in segments]}, bucket)
    log.info("recipe %s: %d segments, language %s", recipe_id, len(segments), language)
    return {"transcriptKey": out_key, "segmentCount": len(segments), "language": language}
