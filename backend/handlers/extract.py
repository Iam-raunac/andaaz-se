"""Step 1 of the pipeline: split the uploaded video into audio + sharp frames.

* audio  -> work/<id>/audio.flac (16 kHz mono, what Amazon Transcribe likes)
* frames -> one frame every FRAME_INTERVAL_SECONDS. Home videos are shaky, so
  for every interval we decode FRAME_CANDIDATES_PER_INTERVAL candidates and keep
  the sharpest one (highest edge variance). Frames are resized to 512 px.
* returns batches of frames for the Step Functions Map state (Nova calls).

ffmpeg comes from the imageio-ffmpeg wheel (a static Linux build), so no Docker
or Lambda layer is needed.
"""

from __future__ import annotations

import glob
import json
import logging
import os
import re
import shutil
import stat
import subprocess
import tempfile

from PIL import Image, ImageFilter, ImageStat

from andaaz import config, keys
from andaaz.storage import client, put_json, set_status

log = logging.getLogger()
log.setLevel(logging.INFO)


class VideoTooLong(Exception):
    pass


class NoVideoStream(Exception):
    pass


def ffmpeg_path() -> str:
    """Return a runnable ffmpeg. Lambda code dirs are read-only and zip files can
    lose the exec bit, so copy the bundled binary to /tmp once and chmod it."""
    explicit = os.environ.get("FFMPEG_BINARY")
    if explicit and os.path.exists(explicit):
        return explicit
    system = shutil.which("ffmpeg")
    try:
        import imageio_ffmpeg

        src = imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:  # binary missing or not executable from the read-only bundle
        src = None
        try:
            import imageio_ffmpeg

            cands = glob.glob(os.path.join(os.path.dirname(imageio_ffmpeg.__file__), "binaries", "ffmpeg*"))
            src = cands[0] if cands else None
        except ImportError:
            pass
    if src is None:
        if system:
            return system
        raise RuntimeError("ffmpeg not found")
    dst = "/tmp/ffmpeg"
    if not os.path.exists(dst):
        shutil.copyfile(src, dst)
        os.chmod(dst, os.stat(dst).st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return dst


def run(cmd: list[str]) -> subprocess.CompletedProcess:
    log.info("run: %s", " ".join(cmd[:12]))
    return subprocess.run(cmd, capture_output=True, text=True, check=False)


def probe(ffmpeg: str, path: str) -> dict:
    """Read duration and whether there is audio/video using `ffmpeg -i` (no ffprobe in the wheel)."""
    proc = run([ffmpeg, "-hide_banner", "-i", path])
    err = proc.stderr
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", err)
    duration = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3)) if m else 0.0
    return {"duration": duration, "has_audio": "Audio:" in err, "has_video": "Video:" in err}


def sharpness(path: str) -> float:
    with Image.open(path) as im:
        gray = im.convert("L")
        edges = gray.filter(ImageFilter.FIND_EDGES)
        return float(ImageStat.Stat(edges).var[0])


def extract_audio(ffmpeg: str, video: str, out: str) -> bool:
    proc = run([ffmpeg, "-hide_banner", "-y", "-i", video, "-vn", "-ac", "1", "-ar", "16000", "-c:a", "flac", out])
    return proc.returncode == 0 and os.path.exists(out) and os.path.getsize(out) > 1000


def extract_frames(ffmpeg: str, video: str, workdir: str, duration: float) -> list[dict]:
    """Decode candidates at (interval / candidates) fps and keep the sharpest per interval."""
    interval = config.FRAME_INTERVAL_SECONDS
    per = max(1, config.FRAME_CANDIDATES_PER_INTERVAL)
    fps = per / interval
    side = config.FRAME_MAX_SIDE
    pattern = os.path.join(workdir, "c_%05d.jpg")
    vf = f"fps={fps:.4f},scale='if(gt(iw,ih),{side},-2)':'if(gt(iw,ih),-2,{side})'"
    proc = run([ffmpeg, "-hide_banner", "-y", "-i", video, "-vf", vf, "-q:v", "3", pattern])
    if proc.returncode != 0:
        raise NoVideoStream(proc.stderr[-800:])
    cands = sorted(glob.glob(os.path.join(workdir, "c_*.jpg")))
    if not cands:
        raise NoVideoStream("no frames decoded")
    groups: dict[int, list[tuple[float, str]]] = {}
    for i, path in enumerate(cands):
        t = i / fps
        if t > duration + 0.5:
            break
        groups.setdefault(int(t // interval), []).append((t, path))
    picked = []
    for g in sorted(groups):
        best_t, best_path = max(groups[g], key=lambda tp: sharpness(tp[1]))
        picked.append({"t": round(best_t, 2), "path": best_path, "sharpness": round(sharpness(best_path), 1)})
    return picked


def handler(event, _context):
    bucket = event["bucket"]
    key = event["key"]
    recipe_id = event["recipeId"]
    tmp = tempfile.mkdtemp(prefix="andaaz-", dir="/tmp")
    try:
        ext = os.path.splitext(key)[1] or ".mp4"
        video = os.path.join(tmp, "video" + ext)
        client("s3").download_file(bucket, key, video)
        ffmpeg = ffmpeg_path()
        info = probe(ffmpeg, video)
        log.info("probe %s", info)
        if not info["has_video"]:
            raise NoVideoStream("This file has no video stream")
        if info["duration"] > config.MAX_VIDEO_SECONDS:
            raise VideoTooLong(f"The video is {info['duration']:.0f}s long; the limit is {config.MAX_VIDEO_SECONDS:.0f}s")

        audio_ok = False
        audio_key = keys.audio_key(recipe_id)
        if info["has_audio"]:
            audio_path = os.path.join(tmp, "audio.flac")
            audio_ok = extract_audio(ffmpeg, video, audio_path)
            if audio_ok:
                client("s3").upload_file(audio_path, bucket, audio_key, ExtraArgs={"ContentType": "audio/flac"})

        frames_dir = os.path.join(tmp, "frames")
        os.makedirs(frames_dir)
        picked = extract_frames(ffmpeg, video, frames_dir, info["duration"])
        frames = []
        for i, f in enumerate(picked):
            fkey = keys.frame_key(recipe_id, i)
            client("s3").upload_file(f["path"], bucket, fkey, ExtraArgs={"ContentType": "image/jpeg"})
            frames.append({"t": f["t"], "key": fkey, "sharpness": f["sharpness"]})
        put_json(keys.frames_manifest_key(recipe_id), {"duration": info["duration"], "frames": frames}, bucket)

        size = config.FRAMES_PER_BATCH
        batches = [
            {"recipeId": recipe_id, "bucket": bucket, "batchIndex": b, "frames": [{"t": f["t"], "key": f["key"]} for f in frames[i : i + size]]}
            for b, i in enumerate(range(0, len(frames), size))
        ]
        set_status(recipe_id, "ANALYSING", duration=str(round(info["duration"], 2)), frameCount=len(frames),
                   posterKey=frames[len(frames) // 3]["key"] if frames else None, hasAudio=audio_ok,
                   listenStatus="RUNNING" if audio_ok else "NO_AUDIO", watchStatus="RUNNING")
        result = {
            "duration": round(info["duration"], 2),
            "hasAudio": audio_ok,
            "audioUri": f"s3://{bucket}/{audio_key}" if audio_ok else None,
            "framesManifestKey": keys.frames_manifest_key(recipe_id),
            "frameCount": len(frames),
            "batches": batches,
        }
        log.info(json.dumps({k: v for k, v in result.items() if k != "batches"}))
        return result
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
