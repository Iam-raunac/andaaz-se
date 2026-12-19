"""Pipeline step (inside a Map state): describe one batch of frames with Nova 2 Lite."""

from __future__ import annotations

import logging

from botocore.exceptions import ClientError

from andaaz import config, keys
from andaaz.storage import client, put_json
from andaaz.vision import describe_frames

log = logging.getLogger()
log.setLevel(logging.INFO)


class BedrockThrottled(Exception):
    """Raised so Step Functions can retry with backoff (matched by name in the state machine)."""


def handler(event, _context):
    recipe_id = event["recipeId"]
    bucket = event["bucket"]
    batch_index = int(event["batchIndex"])
    frames = event["frames"]
    s3 = client("s3")
    images = [s3.get_object(Bucket=bucket, Key=f["key"])["Body"].read() for f in frames]
    try:
        observations, usage = describe_frames(client("bedrock-runtime"), config.VISION_MODEL_ID, frames, images)
    except ClientError as exc:
        code = exc.response.get("Error", {}).get("Code", "")
        if code in ("ThrottlingException", "ServiceUnavailableException", "ModelNotReadyException"):
            raise BedrockThrottled(str(exc)) from exc
        raise
    out_key = keys.vision_batch_key(recipe_id, batch_index)
    put_json(out_key, {"batchIndex": batch_index, "modelId": config.VISION_MODEL_ID, "usage": usage,
                       "observations": [o.model_dump() for o in observations]}, bucket)
    described = sum(1 for o in observations if o.confidence > 0)
    log.info("batch %s: %d/%d frames described, usage %s", batch_index, described, len(frames), usage)
    return {"key": out_key, "frames": len(frames), "described": described}
