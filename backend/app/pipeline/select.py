"""Pemilihan klip: panggil LLM lalu rapikan hasilnya agar aman dirender."""
from __future__ import annotations

from app.config import get_settings
from app.llm.providers import get_provider
from app.pipeline.models import CampaignBrief, ClipCandidate, Transcript


def _snap(t: float, bounds: list[float]) -> float:
    return min(bounds, key=lambda b: abs(b - t)) if bounds else t


def normalize_clips(clips: list[ClipCandidate], t: Transcript, dur_min: int, dur_max: int,
                    n_max: int) -> list[ClipCandidate]:
    """Snap ke batas kalimat, paksa durasi wajar, buang tumpang tindih, urutkan by hook_score."""
    starts = [s.start for s in t.segments]
    ends = [s.end for s in t.segments]
    hard_min, hard_max = dur_min * 0.5, dur_max * 1.5  # toleransi supaya kalimat tidak terpotong
    fixed: list[ClipCandidate] = []
    for c in sorted(clips, key=lambda c: -c.hook_score):
        start = _snap(max(0.0, c.start_time), starts)
        end = _snap(min(t.duration, c.end_time), ends)
        if end - start > hard_max:  # terlalu panjang: mundurkan end ke batas kalimat terakhir yang muat
            ok = [e for e in ends if start < e <= start + dur_max]
            end = max(ok) if ok else start + dur_max
        if end - start < hard_min:
            continue
        if any(start < f.end_time and end > f.start_time for f in fixed):
            continue
        fixed.append(c.model_copy(update={"start_time": round(start, 3), "end_time": round(end, 3)}))
        if len(fixed) >= n_max:
            break
    return fixed


def select_clips(t: Transcript, provider: str | None = None, dur_min: int | None = None,
                 dur_max: int | None = None, brief: CampaignBrief | None = None) -> list[ClipCandidate]:
    s = get_settings()
    dmin, dmax = dur_min or s.clip_min_seconds, dur_max or s.clip_max_seconds
    if brief:  # kampanye: jumlah klip dari brief (volume lebih penting)
        n_max = max(1, min(brief.clip_count, 15))
        n_min = max(1, n_max - 2)
    else:
        n_min, n_max = s.clip_count_min, s.clip_count_max
    raw = get_provider(provider).select_clips(t, n_min, n_max, dmin, dmax, brief)
    return normalize_clips(raw.clips, t, dmin, dmax, n_max)
