#!/usr/bin/env bash
# Builds the three Lambda bundles into infra/.build/ for Linux x86_64 + Python 3.12.
# Works on macOS (Intel or Apple Silicon), Linux and WSL: pip downloads Linux wheels, so no Docker is needed.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUT="$ROOT/infra/.build"
PY="${PYTHON:-python3}"

build() {
  local name="$1" req="$2"
  local dir="$OUT/$name"
  echo "==> building $name"
  rm -rf "$dir"
  mkdir -p "$dir"
  "$PY" -m pip install --quiet --disable-pip-version-check \
    --platform manylinux2014_x86_64 --platform manylinux_2_28_x86_64 \
    --implementation cp --python-version 3.12 --only-binary=:all: \
    --target "$dir" -r "$ROOT/backend/requirements/$req"
  cp -R "$ROOT/backend/andaaz" "$ROOT/backend/handlers" "$dir/"
  find "$dir" -name "__pycache__" -type d -prune -exec rm -rf {} +
  # boto3/botocore are large and only needed if newer than the Lambda runtime's; keep them (Bedrock + Polly APIs move fast)
  du -sh "$dir" | awk '{print "    size: "$1}'
}

build core core.txt
build extract extract.txt
build agent agent.txt
echo "Done. Bundles are in infra/.build/"
