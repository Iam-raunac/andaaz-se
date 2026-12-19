"""Small S3 / DynamoDB helpers."""

from __future__ import annotations

import json
import time
from functools import lru_cache
from typing import Any

import boto3
from botocore.config import Config

from . import config

_RETRY = Config(retries={"max_attempts": 6, "mode": "adaptive"})


@lru_cache(maxsize=None)
def client(name: str):
    return boto3.client(name, region_name=config.REGION, config=_RETRY)


@lru_cache(maxsize=None)
def table():
    return boto3.resource("dynamodb", region_name=config.REGION).Table(config.TABLE)


def get_json(key: str, bucket: str | None = None) -> Any:
    body = client("s3").get_object(Bucket=bucket or config.BUCKET, Key=key)["Body"].read()
    return json.loads(body)


def put_json(key: str, data: Any, bucket: str | None = None) -> None:
    client("s3").put_object(
        Bucket=bucket or config.BUCKET,
        Key=key,
        Body=json.dumps(data, ensure_ascii=False, indent=1).encode("utf-8"),
        ContentType="application/json; charset=utf-8",
    )


def presign_get(key: str, seconds: int | None = None, bucket: str | None = None) -> str:
    return client("s3").generate_presigned_url(
        "get_object",
        Params={"Bucket": bucket or config.BUCKET, "Key": key},
        ExpiresIn=seconds or config.PRESIGN_SECONDS,
    )


def now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def set_status(recipe_id: str, status: str, **extra: Any) -> None:
    """Update status (and any extra top-level attributes) of a recipe item."""
    names = {"#s": "status", "#u": "updatedAt"}
    values: dict[str, Any] = {":s": status, ":u": now_iso()}
    sets = ["#s = :s", "#u = :u"]
    for i, (k, v) in enumerate(extra.items()):
        names[f"#e{i}"] = k
        values[f":e{i}"] = v
        sets.append(f"#e{i} = :e{i}")
    table().update_item(
        Key={"recipeId": recipe_id},
        UpdateExpression="SET " + ", ".join(sets),
        ExpressionAttributeNames=names,
        ExpressionAttributeValues=values,
    )
