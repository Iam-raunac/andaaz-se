import json

import boto3
import pytest
from moto import mock_aws

from helpers import chai_draft, chai_frames, chai_segments

BUCKET = "andaaz-test-media"
TABLE = "andaaz-test-recipes"
OWNER = "owner-sub-1"


def ev(method, path, body=None, sub=OWNER):
    e = {"rawPath": path, "requestContext": {"http": {"method": method}}, "body": json.dumps(body) if body is not None else None}
    if sub:
        e["requestContext"]["authorizer"] = {"jwt": {"claims": {"sub": sub}}}
    return e


@pytest.fixture
def aws():
    with mock_aws():
        s3 = boto3.client("s3", region_name="us-east-1")
        s3.create_bucket(Bucket=BUCKET)
        ddb = boto3.client("dynamodb", region_name="us-east-1")
        ddb.create_table(
            TableName=TABLE,
            BillingMode="PAY_PER_REQUEST",
            AttributeDefinitions=[{"AttributeName": n, "AttributeType": "S"} for n in ("recipeId", "ownerId", "createdAt", "shareToken")],
            KeySchema=[{"AttributeName": "recipeId", "KeyType": "HASH"}],
            GlobalSecondaryIndexes=[
                {"IndexName": "byOwner", "KeySchema": [{"AttributeName": "ownerId", "KeyType": "HASH"}, {"AttributeName": "createdAt", "KeyType": "RANGE"}], "Projection": {"ProjectionType": "ALL"}},
                {"IndexName": "byShareToken", "KeySchema": [{"AttributeName": "shareToken", "KeyType": "HASH"}], "Projection": {"ProjectionType": "ALL"}},
            ],
        )
        from andaaz import storage

        storage.client.cache_clear()
        storage.table.cache_clear()
        from handlers import api

        yield api


def call(api, *a, **kw):
    r = api.handler(ev(*a, **kw), None)
    return r["statusCode"], json.loads(r["body"])


def make_review_recipe(api, recipe_id):
    from andaaz import keys
    from andaaz.storage import put_json, set_status
    from andaaz.verifier import verify

    recipe = verify(chai_draft(), recipe_id, chai_segments(), chai_frames(), 80.0)
    put_json(keys.frames_manifest_key(recipe_id), {"duration": 80, "frames": [{"t": f.t, "key": f.key} for f in chai_frames()]})
    set_status(recipe_id, "REVIEW", recipeJson=json.dumps(recipe.model_dump(), ensure_ascii=False), title=recipe.title,
               openFlags=recipe.open_flag_count(), version=1)
    return recipe


def test_auth_required(aws):
    status, body = call(aws, "GET", "/recipes", sub=None)
    assert status == 401


def test_create_list_and_get(aws):
    status, body = call(aws, "POST", "/recipes", {"contentType": "video/mp4", "fileName": "chai.mp4", "size": 1000})
    assert status == 201
    rid = body["recipeId"]
    assert body["upload"]["fields"]["key"] == f"uploads/{OWNER}/{rid}/video.mp4"
    status, body = call(aws, "GET", "/recipes")
    assert status == 200 and body["recipes"][0]["status"] == "UPLOAD_PENDING"
    status, body = call(aws, "GET", f"/recipes/{rid}")
    assert status == 200 and "recipe" not in body
    # someone else cannot read it
    status, _ = call(aws, "GET", f"/recipes/{rid}", sub="intruder")
    assert status == 404


def test_rejects_bad_type_and_size(aws):
    assert call(aws, "POST", "/recipes", {"contentType": "image/png"})[0] == 400
    assert call(aws, "POST", "/recipes", {"contentType": "video/mp4", "size": 10**10})[0] == 400


def test_review_edit_approve_share_flow(aws):
    _, body = call(aws, "POST", "/recipes", {"contentType": "video/mp4"})
    rid = body["recipeId"]
    recipe = make_review_recipe(aws, rid)
    status, body = call(aws, "GET", f"/recipes/{rid}")
    assert status == 200 and body["recipe"]["title"] == "Adrak wali chai"
    assert len(body["frames"]) == len(chai_frames()) and body["frames"][0]["url"].startswith("https://")

    # cannot approve with open flags
    status, body = call(aws, "POST", f"/recipes/{rid}/approve")
    assert status == 409 and "confirm" in body["error"].lower()

    # confirm every flagged step, editing the ginger amount on step 2
    for step in recipe.steps:
        payload = {"confirm": True}
        if step.index == 1:
            payload["additions"] = [{"index": 0, "amount_min": 1, "unit": "inch"}]
            payload["cue"] = "Adrak ki tez khushboo aaye"
        status, body = call(aws, "PATCH", f"/recipes/{rid}/steps/{step.index}", payload)
        assert status == 200, body
    ginger = body["recipe"]["steps"][1]["additions"][0]["quantity"]
    assert ginger["source"] == "user" and ginger["display"] == "1 inch"
    assert body["recipe"]["steps"][1]["cue"] == "Adrak ki tez khushboo aaye"
    assert len(body["corrections"]) == len(recipe.steps)

    status, body = call(aws, "POST", f"/recipes/{rid}/approve")
    assert status == 200 and body["status"] == "APPROVED"

    status, body = call(aws, "POST", f"/recipes/{rid}/share")
    token = body["shareToken"]
    status, body = call(aws, "GET", f"/shared/{token}", sub=None)
    assert status == 200 and body["recipe"]["title"] == "Adrak wali chai"
    assert "videoUrl" not in body and "corrections" not in body


def test_bad_edit_is_rejected(aws):
    _, body = call(aws, "POST", "/recipes", {"contentType": "video/mp4"})
    rid = body["recipeId"]
    make_review_recipe(aws, rid)
    assert call(aws, "PATCH", f"/recipes/{rid}/steps/99", {"confirm": True})[0] == 404
    assert call(aws, "PATCH", f"/recipes/{rid}/steps/0", {"instruction": "x" * 1000})[0] == 400


def test_rules_public(aws):
    status, body = call(aws, "GET", "/rules", sub=None)
    assert status == 200 and any(r["rule_id"] == "R-SMALL-FAT" for r in body["rules"])


def test_delete_recipe(aws):
    from andaaz import keys
    from andaaz.storage import client

    _, body = call(aws, "POST", "/recipes", {"contentType": "video/mp4", "fileName": "chawal.mp4", "size": 1000})
    rid = body["recipeId"]
    make_review_recipe(aws, rid)
    s3 = client("s3")
    s3.put_object(Bucket=BUCKET, Key=f"uploads/{OWNER}/{rid}/video.mp4", Body=b"v")
    s3.put_object(Bucket=BUCKET, Key=keys.recipe_key(rid), Body=b"{}")
    # someone else cannot delete it
    assert call(aws, "DELETE", f"/recipes/{rid}", sub="someone-else")[0] == 404
    status, body = call(aws, "DELETE", f"/recipes/{rid}")
    assert status == 200 and body["deleted"] == rid
    assert call(aws, "GET", f"/recipes/{rid}")[0] == 404
    left = s3.list_objects_v2(Bucket=BUCKET).get("Contents", [])
    assert not [o["Key"] for o in left if rid in o["Key"]]
    _, listing = call(aws, "GET", "/recipes")
    assert all(r["recipeId"] != rid for r in listing["recipes"])


def test_delete_blocked_while_processing(aws):
    from andaaz.storage import set_status

    _, body = call(aws, "POST", "/recipes", {"contentType": "video/mp4"})
    rid = body["recipeId"]
    set_status(rid, "ANALYSING")
    assert call(aws, "DELETE", f"/recipes/{rid}")[0] == 409
