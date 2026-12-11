"""Caption siap tempel per platform (TikTok, Reels, Shorts, X).

Kalau LLM gagal menulis caption, job tetap selesai dengan caption sederhana dari judul klip,
supaya klip yang sudah dirender tidak ikut gagal.
"""
from __future__ import annotations

import logging

from app.llm.providers import get_provider
from app.pipeline.models import CampaignBrief, ClipCandidate, ClipCaptions, Transcript

log = logging.getLogger("clipper.captions")


def _fallback(i: int, c: ClipCandidate, brief: CampaignBrief | None) -> ClipCaptions:
    tags = list(brief.hashtags) if brief else []
    if brief and brief.disclosure:
        tags.append("#" + brief.disclosure.strip("# ").replace(" ", "").lower())
    tail = (" " + " ".join(tags)) if tags else ""
    return ClipCaptions(index=i, tiktok=f"{c.title}{tail}", reels=f"{c.title}{tail}",
                        shorts_title=f"{c.title[:80]} #shorts", shorts_description=f"{c.title}{tail}",
                        x=f"{c.title}{tail}"[:250])


def write_captions(clips: list[ClipCandidate], t: Transcript, provider: str | None,
                   brief: CampaignBrief | None = None) -> tuple[list[ClipCaptions], str | None]:
    """Kembalikan (caption per klip sesuai urutan, pesan peringatan atau None)."""
    warning = None
    by_index: dict[int, ClipCaptions] = {}
    try:
        res = get_provider(provider).write_captions(clips, t, brief)
        by_index = {c.index: c for c in res.items}
    except Exception as e:  # caption tidak boleh menggagalkan job
        log.warning("Caption gagal: %s", e)
        warning = f"Caption otomatis gagal ({e}); dipakai caption sederhana dari judul."
    out = []
    for i, c in enumerate(clips, 1):
        cap = by_index.get(i) or _fallback(i, c, brief)
        if brief:  # pastikan hashtag wajib selalu ada walau LLM lupa
            missing = [h for h in brief.hashtags if h.lower() not in cap.tiktok.lower()]
            if missing:
                add = " " + " ".join(missing)
                cap = cap.model_copy(update={k: getattr(cap, k) + add
                                             for k in ("tiktok", "reels", "shorts_description", "x")})
        out.append(cap.model_copy(update={"index": i}))
    return out, warning


def captions_text(title: str, cap: ClipCaptions) -> str:
    return (f"{title}\n\n[TikTok]\n{cap.tiktok}\n\n[Instagram Reels]\n{cap.reels}\n\n"
            f"[YouTube Shorts - judul]\n{cap.shorts_title}\n\n[YouTube Shorts - deskripsi]\n"
            f"{cap.shorts_description}\n\n[X]\n{cap.x}\n")
