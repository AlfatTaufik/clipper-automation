"""Ingest: salin file lokal atau download dari YouTube dengan yt-dlp."""
from __future__ import annotations

import re
import shutil
import subprocess
import sys
import uuid
from pathlib import Path

from app.config import get_settings
from app.pipeline.ffmpeg_utils import FFmpegError, probe, run
from app.pipeline.models import VideoInfo


class IngestError(RuntimeError):
    pass


def _is_url(src: str) -> bool:
    return bool(re.match(r"^https?://", src))


def _ytdlp_cmd() -> list[str]:
    s = get_settings()
    if shutil.which(s.ytdlp_bin):
        return [s.ytdlp_bin]
    return [sys.executable, "-m", "yt_dlp"]  # pakai modul Python kalau binary tidak ada di PATH


def download_youtube(url: str, out_dir: Path) -> Path:
    s = get_settings()
    out_tpl = str(out_dir / f"{uuid.uuid4().hex[:8]}.%(ext)s")
    cmd = [*_ytdlp_cmd(), "-f", "bv*[height<=1080][ext=mp4]+ba[ext=m4a]/b[height<=1080]/b",
           "--merge-output-format", "mp4", "--no-playlist",
           "--match-filter", f"duration <= {s.max_source_minutes * 60}",
           "-o", out_tpl, "--print", "after_move:filepath", url]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        err = proc.stderr.strip().splitlines()[-1] if proc.stderr.strip() else "unknown error"
        hint = ""
        if "Sign in to confirm" in proc.stderr or "bot" in proc.stderr.lower():
            hint = " (YouTube meminta verifikasi bot; coba dari jaringan lain atau pakai --cookies)"
        elif "Private video" in proc.stderr or "unavailable" in proc.stderr.lower():
            hint = " (video privat atau tidak tersedia)"
        raise IngestError(f"Download YouTube gagal: {err}{hint}")
    path = proc.stdout.strip().splitlines()[-1] if proc.stdout.strip() else ""
    if not path or not Path(path).exists():
        raise IngestError("Video dilewati: kemungkinan lebih panjang dari MAX_SOURCE_MINUTES")
    return Path(path)


def ingest(source: str) -> VideoInfo:
    """Kembalikan VideoInfo untuk file di storage/raw."""
    s = get_settings()
    raw = s.dir("raw")
    if _is_url(source):
        path = download_youtube(source, raw)
    else:
        src = Path(source).expanduser().resolve()
        if not src.exists():
            raise IngestError(f"File tidak ditemukan: {src}")
        path = raw / f"{uuid.uuid4().hex[:8]}{src.suffix.lower() or '.mp4'}"
        shutil.copy2(src, path)
    try:
        info = probe(str(path))
    except FFmpegError as e:
        raise IngestError(f"File bukan video yang valid: {e}") from e
    if info.duration > s.max_source_minutes * 60:
        raise IngestError(f"Video {info.duration/60:.1f} menit, melebihi batas {s.max_source_minutes} menit")
    if not info.has_audio:
        raise IngestError("Video tidak punya audio, jadi tidak bisa ditranskripsi")
    return info


def extract_audio(video_path: str, out_dir: Path) -> Path:
    """Audio WAV 16 kHz mono untuk Whisper."""
    s = get_settings()
    wav = out_dir / (Path(video_path).stem + ".wav")
    run([s.ffmpeg_bin, "-y", "-hide_banner", "-loglevel", "error", "-i", video_path,
         "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(wav)], "Ekstrak audio")
    return wav
