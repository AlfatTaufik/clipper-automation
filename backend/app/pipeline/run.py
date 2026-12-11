"""Orkestrasi pipeline end-to-end. Dipakai oleh CLI (Tahap 1) dan worker (Tahap 2)."""
from __future__ import annotations

import json
import shutil
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from app.config import get_settings
from app.pipeline.ingest import extract_audio, ingest
from app.pipeline.models import ClipCandidate, Transcript
from app.pipeline.select import select_clips
from app.pipeline.transcribe import load_transcript, save_transcript, transcribe
from app.render.reframe import plan_crop
from app.render.renderer import render_clip
from app.render.subtitles import SubtitleStyle, write_ass

# Tahap status yang juga dipakai frontend
STAGES = ["downloading", "transcribing", "analyzing", "rendering", "completed", "failed"]

ProgressFn = Callable[[str, float, str], None]  # (stage, progress 0..1, pesan)


@dataclass
class ClipResult:
    index: int
    path: str
    candidate: ClipCandidate
    crop: dict = field(default_factory=dict)


@dataclass
class JobResult:
    job_id: str
    source: str
    transcript_path: str
    clips: list[ClipResult]


def _noop(stage: str, p: float, msg: str) -> None:
    pass


def run_pipeline(source: str, *, job_id: str | None = None, language: str | None = None,
                 provider: str | None = None, dur_min: int | None = None, dur_max: int | None = None,
                 subtitle_style: str = "bold-yellow", transcript_json: str | None = None,
                 keep_temp: bool = False, on_progress: ProgressFn = _noop) -> JobResult:
    s = get_settings()
    job_id = job_id or uuid.uuid4().hex[:10]
    temp = s.dir("temp") / job_id
    out_dir = s.dir("clips") / job_id
    temp.mkdir(parents=True, exist_ok=True)
    out_dir.mkdir(parents=True, exist_ok=True)
    try:
        on_progress("downloading", 0.0, "Menyiapkan video")
        info = ingest(source)
        on_progress("downloading", 1.0, f"Video {info.width}x{info.height}, {info.duration:.0f} detik")

        if transcript_json:
            transcript: Transcript = load_transcript(Path(transcript_json))
            on_progress("transcribing", 1.0, "Memakai transkrip yang sudah ada")
        else:
            on_progress("transcribing", 0.0, "Ekstrak audio")
            wav = extract_audio(info.path, temp)
            transcript = transcribe(str(wav), language,
                                    on_progress=lambda p: on_progress("transcribing", p, "Transkripsi"))
        transcript_path = out_dir / "transcript.json"
        save_transcript(transcript, transcript_path)

        on_progress("analyzing", 0.0, "Mencari momen menarik")
        clips = select_clips(transcript, provider, dur_min, dur_max)
        if not clips:
            raise RuntimeError("Tidak ada klip yang memenuhi syarat durasi")
        on_progress("analyzing", 1.0, f"{len(clips)} klip terpilih")

        style = SubtitleStyle.preset(subtitle_style)
        results: list[ClipResult] = []
        for i, c in enumerate(clips, 1):
            on_progress("rendering", (i - 1) / len(clips), f"Render klip {i}/{len(clips)}")
            plan = plan_crop(info.path, c.start_time, c.end_time, info.width, info.height)
            ass = write_ass(temp / f"clip_{i:02d}.ass", transcript.words_between(c.start_time, c.end_time),
                            c.start_time, c.end_time, s.output_width, s.output_height, style)
            out = render_clip(info.path, c.start_time, c.end_time, plan, ass,
                              out_dir / f"clip_{i:02d}.mp4", temp)
            results.append(ClipResult(i, str(out), c, {"faces_found": plan.faces_found,
                                                         "samples": plan.samples,
                                                         "static": plan.is_static}))
        (out_dir / "clips.json").write_text(json.dumps(
            [{"index": r.index, "file": Path(r.path).name, **r.candidate.model_dump(), "crop": r.crop}
             for r in results], indent=2, ensure_ascii=False), encoding="utf-8")
        on_progress("completed", 1.0, f"{len(results)} klip selesai")
        return JobResult(job_id, info.path, str(transcript_path), results)
    except Exception as e:
        on_progress("failed", 0.0, str(e))
        raise
    finally:
        if not keep_temp:
            shutil.rmtree(temp, ignore_errors=True)
