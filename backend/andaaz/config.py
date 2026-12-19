"""Runtime settings, read from Lambda environment variables (set by the CDK stack)."""

from __future__ import annotations

import os

REGION = os.environ.get("AWS_REGION", "us-east-1")
BUCKET = os.environ.get("MEDIA_BUCKET", "")
TABLE = os.environ.get("RECIPES_TABLE", "")

# Bedrock. us-east-1 has no in-region endpoint for Nova 2 Lite, so we use the US
# cross-region inference profile (routes to us-east-1 / us-east-2 / us-west-2).
VISION_MODEL_ID = os.environ.get("VISION_MODEL_ID", "us.amazon.nova-2-lite-v1:0")
AGENT_MODEL_ID = os.environ.get("AGENT_MODEL_ID", "us.amazon.nova-2-lite-v1:0")
GUARDRAIL_ID = os.environ.get("GUARDRAIL_ID") or None
GUARDRAIL_VERSION = os.environ.get("GUARDRAIL_VERSION") or None

# Video processing
FRAME_INTERVAL_SECONDS = float(os.environ.get("FRAME_INTERVAL_SECONDS", "2"))
FRAME_CANDIDATES_PER_INTERVAL = int(os.environ.get("FRAME_CANDIDATES_PER_INTERVAL", "4"))
FRAME_MAX_SIDE = int(os.environ.get("FRAME_MAX_SIDE", "512"))
FRAMES_PER_BATCH = int(os.environ.get("FRAMES_PER_BATCH", "8"))
MAX_VIDEO_SECONDS = float(os.environ.get("MAX_VIDEO_SECONDS", "420"))

# Polly. Kajal (neural) is bilingual en-IN/hi-IN; the recipe text is Roman-script Hinglish,
# which reads most naturally with LanguageCode en-IN.
POLLY_VOICE = os.environ.get("POLLY_VOICE", "Kajal")
POLLY_ENGINE = os.environ.get("POLLY_ENGINE", "neural")
POLLY_LANGUAGE = os.environ.get("POLLY_LANGUAGE", "en-IN")

PRESIGN_SECONDS = int(os.environ.get("PRESIGN_SECONDS", "3600"))
