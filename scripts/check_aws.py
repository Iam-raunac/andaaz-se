#!/usr/bin/env python3
"""Day-1 smoke test: are Bedrock (Nova 2 Lite), Transcribe and Polly reachable from your account?

    python3 scripts/check_aws.py            # uses your default AWS CLI profile, us-east-1
    python3 scripts/check_aws.py --image some.jpg
"""

import argparse
import sys

import boto3

MODEL = "us.amazon.nova-2-lite-v1:0"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--region", default="us-east-1")
    ap.add_argument("--image", help="optional JPEG to test image input")
    args = ap.parse_args()
    ok = True

    print(f"Account: {boto3.client('sts').get_caller_identity()['Account']}  region: {args.region}")

    br = boto3.client("bedrock-runtime", region_name=args.region)
    content = [{"text": "Ek line mein batao: adrak wali chai mein kya kya daalte hain?"}]
    if args.image:
        with open(args.image, "rb") as fh:
            content = [{"image": {"format": "jpeg", "source": {"bytes": fh.read()}}}, {"text": "Is photo mein kya ho raha hai? Ek line."}]
    try:
        r = br.converse(modelId=MODEL, messages=[{"role": "user", "content": content}], inferenceConfig={"maxTokens": 200})
        print("[OK] Bedrock Nova 2 Lite:", r["output"]["message"]["content"][0]["text"].strip()[:200])
    except Exception as exc:  # report every failure, keep checking the rest
        ok = False
        print("[FAIL] Bedrock Nova 2 Lite:", exc)
        print("       Bedrock console (us-east-1) -> Playground -> Nova 2 Lite chalao ek baar; IAM user ko AmazonBedrockFullAccess do.")

    try:
        boto3.client("transcribe", region_name=args.region).list_transcription_jobs(MaxResults=1)
        print("[OK] Transcribe reachable (hi-IN supported for batch jobs)")
    except Exception as exc:
        ok = False
        print("[FAIL] Transcribe:", exc)

    try:
        audio = boto3.client("polly", region_name=args.region).synthesize_speech(
            Text="Namaste! Andaaz Se taiyaar hai.", VoiceId="Kajal", Engine="neural", LanguageCode="en-IN", OutputFormat="mp3"
        )["AudioStream"].read()
        print(f"[OK] Polly Kajal: {len(audio)} bytes of audio")
    except Exception as exc:
        ok = False
        print("[FAIL] Polly:", exc)

    print("\nSab theek hai, deploy karo!" if ok else "\nUpar ke FAIL theek karo, phir deploy.")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
