"""HTTP API (API Gateway HTTP API, payload v2) for the Andaaz Se web app.

Auth: Cognito JWT authorizer on every route except /shared/{token} and /rules.
The caller's Cognito ``sub`` is the owner id; every recipe route checks it.
"""

from __future__ import annotations

import base64
import hashlib
import json
import logging
import re
import secrets
import time
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError
from pydantic import ValidationError

from andaaz import config, keys, quantity_rules
from andaaz.schema import Quantity, Recipe, StepEdit
from andaaz.storage import client, get_json, now_iso, presign_get, put_json, table
from andaaz.verifier import recompute_ingredients

log = logging.getLogger()
log.setLevel(logging.INFO)

MAX_UPLOAD_BYTES = 500 * 1024 * 1024
DAILY_LIMIT = 25
ID_RE = re.compile(r"^[0-9a-f-]{36}$")


class ApiError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


# ---------------------------------------------------------------------------
# plumbing
# ---------------------------------------------------------------------------


def respond(status: int, body: Any) -> dict:
    return {
        "statusCode": status,
        "headers": {"content-type": "application/json; charset=utf-8", "cache-control": "no-store"},
        "body": json.dumps(body, ensure_ascii=False, default=_json_default),
    }


def _json_default(o: Any):
    from decimal import Decimal

    if isinstance(o, Decimal):
        return int(o) if o == int(o) else float(o)
    raise TypeError(type(o))


def _body(event: dict) -> dict:
    raw = event.get("body") or "{}"
    if event.get("isBase64Encoded"):
        raw = base64.b64decode(raw).decode("utf-8")
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ApiError(400, "Body is not valid JSON") from exc
    if not isinstance(data, dict):
        raise ApiError(400, "Body must be a JSON object")
    return data


def _user(event: dict) -> str:
    claims = event.get("requestContext", {}).get("authorizer", {}).get("jwt", {}).get("claims", {})
    sub = claims.get("sub")
    if not sub:
        raise ApiError(401, "Please log in")
    return sub


def _load(recipe_id: str, owner: str | None) -> dict:
    if not ID_RE.match(recipe_id or ""):
        raise ApiError(400, "Wrong recipe id")
    item = table().get_item(Key={"recipeId": recipe_id}).get("Item")
    if not item or (owner is not None and item.get("ownerId") != owner):
        raise ApiError(404, "Recipe not found")
    return item


def _recipe(item: dict) -> Recipe:
    if not item.get("recipeJson"):
        raise ApiError(409, "The recipe is still being made")
    return Recipe.model_validate_json(item["recipeJson"])


def _save_recipe(item: dict, recipe: Recipe, extra: dict | None = None) -> int:
    """Write the recipe back with optimistic locking on ``version``."""
    old_version = int(item.get("version", 0))
    names = {"#r": "recipeJson", "#v": "version", "#u": "updatedAt", "#f": "openFlags", "#t": "title"}
    values: dict[str, Any] = {
        ":r": json.dumps(recipe.model_dump(), ensure_ascii=False),
        ":v": old_version + 1,
        ":old": old_version,
        ":u": now_iso(),
        ":f": recipe.open_flag_count(),
        ":t": recipe.title,
    }
    sets = ["#r = :r", "#v = :v", "#u = :u", "#f = :f", "#t = :t"]
    for i, (k, v) in enumerate((extra or {}).items()):
        names[f"#x{i}"] = k
        values[f":x{i}"] = v
        sets.append(f"#x{i} = :x{i}")
    try:
        table().update_item(
            Key={"recipeId": item["recipeId"]},
            UpdateExpression="SET " + ", ".join(sets),
            ConditionExpression="attribute_not_exists(#v) OR #v = :old",
            ExpressionAttributeNames=names,
            ExpressionAttributeValues=values,
        )
    except ClientError as exc:
        if exc.response["Error"]["Code"] == "ConditionalCheckFailedException":
            raise ApiError(409, "Someone else changed this recipe. Refresh the page.") from exc
        raise
    put_json(keys.recipe_key(item["recipeId"]), recipe.model_dump())
    return old_version + 1


def _frames(recipe_id: str) -> list[dict]:
    try:
        manifest = get_json(keys.frames_manifest_key(recipe_id))
    except ClientError:
        return []
    return [{"t": f["t"], "url": presign_get(f["key"])} for f in manifest.get("frames", [])]


def _summary(item: dict) -> dict:
    return {
        "recipeId": item["recipeId"],
        "status": item.get("status"),
        "title": item.get("title") or item.get("fileName") or "Nayi recipe",
        "createdAt": item.get("createdAt"),
        "updatedAt": item.get("updatedAt"),
        "openFlags": item.get("openFlags"),
        "stepCount": item.get("stepCount"),
        "posterUrl": presign_get(item["posterKey"]) if item.get("posterKey") else None,
        "error": item.get("error"),
    }


def _public_recipe(item: dict, include_private: bool) -> dict:
    out = _summary(item)
    out.update({
        "progress": {
            "listen": item.get("listenStatus"),
            "watch": item.get("watchStatus"),
        },
        "duration": item.get("duration"),
        "approvedAt": item.get("approvedAt"),
        "version": item.get("version", 0),
    })
    if item.get("recipeJson"):
        out["recipe"] = json.loads(item["recipeJson"])
        out["frames"] = _frames(item["recipeId"])
    if item.get("videoKey") and include_private:
        out["videoUrl"] = presign_get(item["videoKey"])
    if include_private:
        out["shareToken"] = item.get("shareToken")
        out["corrections"] = item.get("corrections", [])
    return out


# ---------------------------------------------------------------------------
# routes
# ---------------------------------------------------------------------------


def create_recipe(event: dict) -> dict:
    owner = _user(event)
    body = _body(event)
    content_type = str(body.get("contentType", "video/mp4")).lower()
    ext = keys.ALLOWED_VIDEO_TYPES.get(content_type)
    if not ext:
        raise ApiError(400, f"This video type is not supported: {content_type}. Please upload MP4 or MOV.")
    size = int(body.get("size") or 0)
    if size > MAX_UPLOAD_BYTES:
        raise ApiError(400, "The video must be smaller than 500 MB")

    since = (datetime.now(timezone.utc) - timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
    recent = table().query(
        IndexName="byOwner",
        KeyConditionExpression=Key("ownerId").eq(owner) & Key("createdAt").gte(since),
        Select="COUNT",
    )["Count"]
    if recent >= DAILY_LIMIT:
        raise ApiError(429, f"You have reached today's limit of {DAILY_LIMIT} videos. Try again tomorrow.")

    recipe_id = str(uuid.uuid4())
    video_key = keys.upload_key(owner, recipe_id, ext)
    file_name = str(body.get("fileName") or "")[:120]
    table().put_item(Item={
        "recipeId": recipe_id,
        "ownerId": owner,
        "createdAt": now_iso(),
        "updatedAt": now_iso(),
        "status": "UPLOAD_PENDING",
        "videoKey": video_key,
        "contentType": content_type,
        "fileName": file_name,
        "version": 0,
    })
    post = client("s3").generate_presigned_post(
        Bucket=config.BUCKET,
        Key=video_key,
        Fields={"Content-Type": content_type},
        Conditions=[{"Content-Type": content_type}, ["content-length-range", 1, MAX_UPLOAD_BYTES]],
        ExpiresIn=3600,
    )
    return respond(201, {"recipeId": recipe_id, "upload": post})


def list_recipes(event: dict) -> dict:
    owner = _user(event)
    items = table().query(
        IndexName="byOwner", KeyConditionExpression=Key("ownerId").eq(owner), ScanIndexForward=False, Limit=50
    )["Items"]
    return respond(200, {"recipes": [_summary(i) for i in items]})


def get_recipe(event: dict, recipe_id: str) -> dict:
    item = _load(recipe_id, _user(event))
    return respond(200, _public_recipe(item, include_private=True))


def get_trace(event: dict, recipe_id: str) -> dict:
    """Everything behind the recipe: transcript, frame descriptions, agent tool calls. Used by the 'Kaise bana' panel."""
    item = _load(recipe_id, _user(event))
    out: dict[str, Any] = {"recipeId": recipe_id}
    try:
        out["transcript"] = get_json(keys.transcript_key(recipe_id))
    except ClientError:
        out["transcript"] = None
    try:
        out["agent"] = get_json(keys.agent_trace_key(recipe_id))
    except ClientError:
        out["agent"] = None
    vision = []
    for i in range(0, int(item.get("frameCount") or 0)):
        try:
            vision.extend(get_json(keys.vision_batch_key(recipe_id, i))["observations"])
        except ClientError:
            break
    out["vision"] = vision
    out["executionArn"] = item.get("executionArn")
    return respond(200, out)


def edit_step(event: dict, recipe_id: str, step_index: str) -> dict:
    owner = _user(event)
    item = _load(recipe_id, owner)
    if item.get("status") not in ("REVIEW", "APPROVED"):
        raise ApiError(409, "This recipe cannot be edited right now")
    try:
        edit = StepEdit.model_validate(_body(event))
    except ValidationError as exc:
        raise ApiError(400, f"Galat edit: {exc.errors()[0]['msg']}") from exc
    recipe = _recipe(item)
    try:
        idx = int(step_index)
        step = recipe.steps[idx]
    except (ValueError, IndexError) as exc:
        raise ApiError(404, "Step not found") from exc

    before = step.model_dump()
    changed = False
    for field in ("title", "instruction", "cue"):
        val = getattr(edit, field)
        if val is not None and val.strip() and val.strip() != getattr(step, field):
            setattr(step, field, val.strip())
            changed = True
    for add_edit in edit.additions:
        if add_edit.index < 0 or add_edit.index >= len(step.additions):
            raise ApiError(400, "Wrong ingredient index")
        add = step.additions[add_edit.index]
        if add_edit.ingredient:
            add.ingredient = add_edit.ingredient.strip()
        if add_edit.display or add_edit.amount_min is not None:
            unit = add_edit.unit if add_edit.unit in quantity_rules.UNITS else add.quantity.unit
            lo = add_edit.amount_min if add_edit.amount_min is not None else add.quantity.amount_min
            hi = add_edit.amount_max if add_edit.amount_max is not None else lo
            display = (add_edit.display or "").strip()
            if not display and lo is not None and unit:
                rng = f"{lo:g}" if lo == hi else f"{lo:g}–{hi:g}"
                display = f"{rng} {quantity_rules.UNITS[unit][0]}"
            add.quantity = Quantity(
                amount_min=lo, amount_max=hi, unit=unit, display=display or add.quantity.display,
                display_en=display or add.quantity.display_en, source="user", rule_id="USER",
                explanation="Family ne confirm/badla", evidence_quote=add.quantity.evidence_quote,
                evidence_frame_t=add.quantity.evidence_frame_t, needs_confirmation=False,
            )
        changed = True
    if edit.confirm:
        for f in step.flags:
            f.resolved = True
        for add in step.additions:
            add.quantity.needs_confirmation = False
        step.confirmed = True
    if changed:
        step.edited_by_user = True
    recompute_ingredients(recipe)

    correction = {
        "at": now_iso(), "step": idx, "note": edit.note,
        "before": {k: before[k] for k in ("title", "instruction", "cue")},
        "after": {"title": step.title, "instruction": step.instruction, "cue": step.cue},
        "quantities": [a.quantity.display for a in step.additions],
    }
    corrections = list(item.get("corrections", []))[-49:] + [correction]
    version = _save_recipe(item, recipe, {"corrections": corrections})
    item.update({"recipeJson": json.dumps(recipe.model_dump(), ensure_ascii=False), "version": version,
                 "openFlags": recipe.open_flag_count(), "corrections": corrections})
    return respond(200, _public_recipe(item, include_private=True))


def approve(event: dict, recipe_id: str) -> dict:
    item = _load(recipe_id, _user(event))
    if item.get("status") != "REVIEW":
        raise ApiError(409, f"A recipe in status {item.get('status')} cannot be approved")
    recipe = _recipe(item)
    pending = [s.index + 1 for s in recipe.steps if s.open_flags]
    if pending:
        raise ApiError(409, f"Confirm these steps first: {', '.join(map(str, pending))}")
    _save_recipe(item, recipe, {"status": "APPROVED", "approvedAt": now_iso()})
    item = _load(recipe_id, None)
    return respond(200, _public_recipe(item, include_private=True))


def speak(event: dict, recipe_id: str) -> dict:
    item = _load(recipe_id, _user(event))
    return respond(200, _speak(item, _body(event)))


def _speak(item: dict, body: dict) -> dict:
    recipe = _recipe(item)
    try:
        step = recipe.steps[int(body.get("step", 0))]
    except (ValueError, IndexError) as exc:
        raise ApiError(404, "Step not found") from exc
    parts = [f"Step {step.index + 1}. {step.title}.", step.instruction]
    for add in step.additions:
        parts.append(f"{add.ingredient}: {add.quantity.display}.")
    if step.cue:
        parts.append(f"You know it is done when: {step.cue}")
    text = " ".join(parts)[:2500]
    digest = hashlib.sha256(f"{config.POLLY_VOICE}|{config.POLLY_LANGUAGE}|{text}".encode()).hexdigest()[:16]
    key = keys.tts_key(item["recipeId"], step.index, digest)
    s3 = client("s3")
    try:
        s3.head_object(Bucket=config.BUCKET, Key=key)
    except ClientError:
        audio = client("polly").synthesize_speech(
            Text=text, OutputFormat="mp3", VoiceId=config.POLLY_VOICE, Engine=config.POLLY_ENGINE,
            LanguageCode=config.POLLY_LANGUAGE,
        )["AudioStream"].read()
        s3.put_object(Bucket=config.BUCKET, Key=key, Body=audio, ContentType="audio/mpeg")
    return {"audioUrl": presign_get(key), "text": text}


def share(event: dict, recipe_id: str) -> dict:
    item = _load(recipe_id, _user(event))
    if item.get("status") != "APPROVED":
        raise ApiError(409, "Approve the recipe before sharing it")
    token = item.get("shareToken") or secrets.token_urlsafe(12)
    table().update_item(
        Key={"recipeId": recipe_id},
        UpdateExpression="SET shareToken = :t",
        ExpressionAttributeValues={":t": token},
    )
    return respond(200, {"shareToken": token})


BUSY_STATUSES = {"EXTRACTING", "ANALYSING", "WRITING"}


def delete_recipe(event: dict, recipe_id: str) -> dict:
    """Delete a recipe and everything stored for it: the video, frames, transcript, audio and the share link."""
    owner = _user(event)
    item = _load(recipe_id, owner)
    if item.get("status") in BUSY_STATUSES:
        raise ApiError(409, "The recipe is still being made. Delete it once it has finished.")
    s3 = client("s3")
    prefixes = [f"uploads/{owner}/{recipe_id}/", f"work/{recipe_id}/", f"tts/{recipe_id}/"]
    doomed = [{"Key": keys.recipe_key(recipe_id)}]
    for prefix in prefixes:
        for page in s3.get_paginator("list_objects_v2").paginate(Bucket=config.BUCKET, Prefix=prefix):
            doomed.extend({"Key": o["Key"]} for o in page.get("Contents", []))
    for i in range(0, len(doomed), 1000):
        s3.delete_objects(Bucket=config.BUCKET, Delete={"Objects": doomed[i:i + 1000], "Quiet": True})
    table().delete_item(Key={"recipeId": recipe_id})
    return respond(200, {"deleted": recipe_id, "objects": len(doomed)})


def _by_token(token: str) -> dict:
    if not re.match(r"^[A-Za-z0-9_-]{8,40}$", token or ""):
        raise ApiError(404, "This link is not valid")
    items = table().query(IndexName="byShareToken", KeyConditionExpression=Key("shareToken").eq(token), Limit=1)["Items"]
    if not items or items[0].get("status") != "APPROVED":
        raise ApiError(404, "Recipe not found")
    return _load(items[0]["recipeId"], None)


def shared(_event: dict, token: str) -> dict:
    return respond(200, _public_recipe(_by_token(token), include_private=False))


def shared_speak(event: dict, token: str) -> dict:
    return respond(200, _speak(_by_token(token), _body(event)))


def rules(_event: dict) -> dict:
    return respond(200, {"rules": quantity_rules.explain_rules_table(), "visualHints": quantity_rules.VISUAL_HINTS})


ROUTES = [
    ("GET", re.compile(r"^/recipes$"), list_recipes),
    ("POST", re.compile(r"^/recipes$"), create_recipe),
    ("GET", re.compile(r"^/recipes/([^/]+)$"), get_recipe),
    ("DELETE", re.compile(r"^/recipes/([^/]+)$"), delete_recipe),
    ("GET", re.compile(r"^/recipes/([^/]+)/trace$"), get_trace),
    ("PATCH", re.compile(r"^/recipes/([^/]+)/steps/(\d+)$"), edit_step),
    ("POST", re.compile(r"^/recipes/([^/]+)/approve$"), approve),
    ("POST", re.compile(r"^/recipes/([^/]+)/speak$"), speak),
    ("POST", re.compile(r"^/recipes/([^/]+)/share$"), share),
    ("GET", re.compile(r"^/shared/([^/]+)$"), shared),
    ("POST", re.compile(r"^/shared/([^/]+)/speak$"), shared_speak),
    ("GET", re.compile(r"^/rules$"), rules),
]


def handler(event, _context):
    method = event.get("requestContext", {}).get("http", {}).get("method", "GET")
    path = event.get("rawPath", "/")
    started = time.time()
    try:
        for m, pattern, fn in ROUTES:
            match = pattern.match(path)
            if match and m == method:
                return fn(event, *match.groups())
        raise ApiError(404, "Route not found")
    except ApiError as exc:
        return respond(exc.status, {"error": exc.message})
    except Exception:
        log.exception("unhandled error on %s %s", method, path)
        return respond(500, {"error": "Something went wrong. Please try again in a minute."})
    finally:
        log.info("%s %s %.0fms", method, path, (time.time() - started) * 1000)
