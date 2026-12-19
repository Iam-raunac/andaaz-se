#!/usr/bin/env python3
"""Run the deployed pipeline on a video WITHOUT the web app (good for testing and for the demo backup).

    python3 scripts/process_video.py path/to/chai.mp4

It uploads to s3://<MediaBucket>/uploads/cli-test/<uuid>/video.mp4, which triggers
Step Functions through EventBridge, then polls DynamoDB and prints the recipe.
Stack outputs are read from CloudFormation (stack name AndaazSe).
"""

import argparse
import json
import mimetypes
import os
import sys
import time
import uuid

import boto3

TYPES = {".mp4": "video/mp4", ".mov": "video/quicktime", ".webm": "video/webm", ".mkv": "video/x-matroska", ".3gp": "video/3gpp"}


def outputs(stack: str, region: str) -> dict:
    cf = boto3.client("cloudformation", region_name=region)
    out = cf.describe_stacks(StackName=stack)["Stacks"][0]["Outputs"]
    return {o["OutputKey"]: o["OutputValue"] for o in out}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("video")
    ap.add_argument("--stack", default="AndaazSe")
    ap.add_argument("--region", default="us-east-1")
    ap.add_argument("--owner", default="cli-test", help="ownerId to store (use your Cognito sub to see it in the web app)")
    args = ap.parse_args()

    o = outputs(args.stack, args.region)
    bucket, table_name = o["MediaBucketName"], o["RecipesTableName"]
    ext = os.path.splitext(args.video)[1].lower()
    ctype = TYPES.get(ext) or mimetypes.guess_type(args.video)[0] or "video/mp4"
    recipe_id = str(uuid.uuid4())
    key = f"uploads/{args.owner}/{recipe_id}/video{ext or '.mp4'}"

    print(f"Uploading to s3://{bucket}/{key} ...")
    boto3.client("s3", region_name=args.region).upload_file(args.video, bucket, key, ExtraArgs={"ContentType": ctype})
    print(f"recipeId = {recipe_id}\nStep Functions console: https://{args.region}.console.aws.amazon.com/states/home?region={args.region}#/statemachines/view/{o['StateMachineArn']}")

    table = boto3.resource("dynamodb", region_name=args.region).Table(table_name)
    last = None
    started = time.time()
    while True:
        item = table.get_item(Key={"recipeId": recipe_id}).get("Item") or {}
        status = item.get("status", "WAITING_FOR_EVENT")
        line = f"{status} listen={item.get('listenStatus', '-')} watch={item.get('watchStatus', '-')}"
        if line != last:
            print(f"[{time.time() - started:5.0f}s] {line}")
            last = line
        if status in ("REVIEW", "APPROVED"):
            recipe = json.loads(item["recipeJson"])
            print(f"\n== {recipe['title']} ==\n{recipe['summary']}\n")
            for s in recipe["steps"]:
                print(f"{s['index'] + 1}. {s['title']}: {s['instruction']}")
                for a in s["additions"]:
                    q = a["quantity"]
                    print(f"     - {a['ingredient']}: {q['display']}  [{q['source']}, {q.get('rule_id')}]")
                if s.get("cue"):
                    print(f"     pehchaan: {s['cue']}")
                for f in s["flags"]:
                    print(f"     ! {f['reason']}")
            print(f"\nstats: {json.dumps(recipe['stats'], ensure_ascii=False)}")
            return 0
        if status == "FAILED":
            print("FAILED:", item.get("error"))
            return 1
        if time.time() - started > 1800:
            print("timeout")
            return 1
        time.sleep(5)


if __name__ == "__main__":
    sys.exit(main())
