"""Pembungkus FFmpeg/ffprobe dengan pesan error yang jelas."""
from __future__ import annotations

import json
import shutil
import subprocess
from functools import lru_cache

from app.config import get_settings
from app.pipeline.models import VideoInfo


class FFmpegError(RuntimeError):
    pass


def run(cmd: list[str], what: str) -> subprocess.CompletedProcess:
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        tail = "\n".join(proc.stderr.strip().splitlines()[-8:])
        raise FFmpegError(f"{what} gagal (exit {proc.returncode}):\n{tail}")
    return proc


def probe(path: str) -> VideoInfo:
    s = get_settings()
    if not shutil.which(s.ffprobe_bin):
        raise FFmpegError(f"ffprobe tidak ditemukan ({s.ffprobe_bin}). Cek FFPROBE_BIN di .env")
    out = run([s.ffprobe_bin, "-v", "error", "-print_format", "json", "-show_streams", "-show_format", path],
              "Membaca info video (ffprobe)").stdout
    data = json.loads(out)
    v = next((st for st in data["streams"] if st["codec_type"] == "video"), None)
    if v is None:
        raise FFmpegError("File tidak berisi stream video")
    num, den = (v.get("avg_frame_rate") or "30/1").split("/")
    fps = float(num) / float(den) if float(den) else 30.0
    return VideoInfo(
        path=path,
        duration=float(data["format"].get("duration") or v.get("duration") or 0),
        width=int(v["width"]), height=int(v["height"]), fps=fps,
        has_audio=any(st["codec_type"] == "audio" for st in data["streams"]),
    )


@lru_cache
def pick_video_encoder() -> list[str]:
    """Pilih encoder H.264 tercepat yang benar-benar jalan; fallback ke libx264 (CPU)."""
    s = get_settings()
    candidates = {
        "nvenc": ["h264_nvenc", "-preset", "p5", "-cq", "21"],
        "qsv": ["h264_qsv", "-global_quality", "21"],
        "videotoolbox": ["h264_videotoolbox", "-q:v", "65"],
    }
    order = [s.hwaccel] if s.hwaccel in candidates else (list(candidates) if s.hwaccel == "auto" else [])
    for name in order:
        args = candidates[name]
        test = subprocess.run(
            [s.ffmpeg_bin, "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
             "testsrc=size=1080x1920:rate=30", "-t", "0.5", "-c:v", *args, "-f", "null", "-"],
            capture_output=True)
        if test.returncode == 0:
            return ["-c:v", *args]
    return ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20"]
