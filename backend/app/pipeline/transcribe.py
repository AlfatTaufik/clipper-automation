"""Transkripsi dengan faster-whisper (word-level timestamps)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Callable

from app.config import get_settings
from app.pipeline.models import Segment, Transcript, Word


def _device_and_compute() -> tuple[str, str]:
    s = get_settings()
    device = s.whisper_device
    if device == "auto":
        try:
            import ctranslate2
            device = "cuda" if ctranslate2.get_cuda_device_count() > 0 else "cpu"
        except Exception:
            device = "cpu"
    compute = s.whisper_compute_type
    if compute == "auto":
        compute = "float16" if device == "cuda" else "int8"
    return device, compute


def transcribe(audio_path: str, language: str | None = None,
               on_progress: Callable[[float], None] | None = None) -> Transcript:
    from faster_whisper import WhisperModel  # import berat, jadi lazy

    s = get_settings()
    device, compute = _device_and_compute()
    model = WhisperModel(s.whisper_model, device=device, compute_type=compute)
    lang = None if (language or s.default_language) in (None, "", "auto") else (language or s.default_language)
    seg_iter, info = model.transcribe(audio_path, language=lang, word_timestamps=True,
                                      vad_filter=True, beam_size=5)
    segments: list[Segment] = []
    for seg in seg_iter:
        words = [Word(start=round(w.start, 3), end=round(w.end, 3), text=w.word.strip())
                 for w in (seg.words or []) if w.word.strip()]
        segments.append(Segment(start=round(seg.start, 3), end=round(seg.end, 3),
                                text=seg.text.strip(), words=words))
        if on_progress and info.duration:
            on_progress(min(seg.end / info.duration, 1.0))
    return Transcript(language=info.language, duration=info.duration, segments=segments)


def save_transcript(t: Transcript, path: Path) -> None:
    path.write_text(t.model_dump_json(indent=2), encoding="utf-8")


def load_transcript(path: Path) -> Transcript:
    return Transcript.model_validate(json.loads(path.read_text(encoding="utf-8")))
