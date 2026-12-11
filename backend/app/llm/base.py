"""Abstraksi provider LLM: memilih momen viral dan menulis caption.

Ganti provider lewat LLM_PROVIDER di .env: claude | claude_code | gemini | openai | mock.
Setiap provider cukup mengimplementasikan complete_json(system, user, schema).
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import TypeVar

from pydantic import BaseModel

from app.pipeline.models import CampaignBrief, CaptionSet, ClipCandidate, ClipSelection, Transcript

T = TypeVar("T", bound=BaseModel)

SYSTEM_PROMPT = """Kamu editor video short-form (TikTok, Reels, Shorts) yang jago menemukan momen viral.
Dari transkrip ber-timestamp, pilih segmen yang:
- dibuka dengan hook kuat di 3 detik pertama (pertanyaan, klaim mengejutkan, emosi, konflik, angka);
- punya alur tuntas: mulai di awal kalimat dan selesai di akhir kalimat, tidak terpotong di tengah ide;
- bisa dipahami tanpa menonton sisa video;
- tidak saling tumpang tindih.
Gunakan timestamp persis dari transkrip. Judul dalam bahasa yang sama dengan transkrip, maksimal 60 karakter.
hook_score 1-100: seberapa besar kemungkinan penonton berhenti scroll dan menonton sampai habis."""

CAMPAIGN_RULES = """
Ini klip untuk KAMPANYE CLIPPING berbayar per views. Patuhi brief di bawah:
- utamakan momen yang menonjolkan pesan/produk/lagu yang diminta brief;
- hindari momen yang dilarang brief;
- tiap klip harus berbeda sudut/momennya supaya tidak dianggap duplikat."""

CAPTION_SYSTEM = """Kamu copywriter media sosial untuk TikTok, Instagram Reels, YouTube Shorts, dan X (Twitter).
Tulis caption yang memancing orang menonton sampai habis, natural, tanpa clickbait palsu.
Bahasa caption mengikuti bahasa transkrip. Jangan mengarang fakta yang tidak ada di klip.
Sertakan semua hashtag atau mention wajib dari brief di setiap caption.
Tanda iklan (mis. #iklan atau #ad) wajib ada di setiap caption kalau ada kampanye."""


def build_user_prompt(t: Transcript, n_min: int, n_max: int, dur_min: int, dur_max: int,
                      brief: CampaignBrief | None = None) -> str:
    lines = [f"[{s.start:.1f}-{s.end:.1f}] {s.text}" for s in t.segments]
    head = (
        f"Bahasa transkrip: {t.language}. Durasi video: {t.duration:.0f} detik.\n"
        f"Pilih {n_min} sampai {n_max} klip, masing-masing berdurasi {dur_min}-{dur_max} detik.\n"
        f"Jika video terlalu pendek, pilih sebanyak yang masuk akal.\n"
    )
    if brief:
        head += CAMPAIGN_RULES + f"\n\nNAMA KAMPANYE: {brief.name or '-'}\nBRIEF:\n{brief.brief or '-'}\n"
    return head + "\nTRANSKRIP:\n" + "\n".join(lines)


def build_caption_prompt(clips: list[ClipCandidate], t: Transcript, brief: CampaignBrief | None) -> str:
    parts = [f"Bahasa transkrip: {t.language}."]
    if brief:
        tags = " ".join(brief.hashtags) or "-"
        parts.append(f"KAMPANYE: {brief.name or '-'}\nBRIEF:\n{brief.brief or '-'}\n"
                     f"HASHTAG/MENTION WAJIB: {tags}\nTANDA IKLAN: {brief.disclosure or '-'}")
    for i, c in enumerate(clips, 1):
        text = " ".join(s.text for s in t.segments if s.end > c.start_time and s.start < c.end_time)
        parts.append(f"KLIP {i} (judul: {c.title}):\n{text}")
    parts.append(f"Tulis caption untuk {len(clips)} klip di atas, index sesuai nomor klip.")
    return "\n\n".join(parts)


class LLMError(RuntimeError):
    pass


class LLMProvider(ABC):
    name: str = "base"

    @abstractmethod
    def complete_json(self, system: str, user: str, schema: type[T]) -> T:
        """Kirim prompt dan kembalikan objek pydantic sesuai schema (strict JSON)."""

    def select_clips(self, transcript: Transcript, n_min: int, n_max: int, dur_min: int, dur_max: int,
                     brief: CampaignBrief | None = None) -> ClipSelection:
        return self.complete_json(SYSTEM_PROMPT,
                                  build_user_prompt(transcript, n_min, n_max, dur_min, dur_max, brief),
                                  ClipSelection)

    def write_captions(self, clips: list[ClipCandidate], transcript: Transcript,
                       brief: CampaignBrief | None = None) -> CaptionSet:
        return self.complete_json(CAPTION_SYSTEM, build_caption_prompt(clips, transcript, brief), CaptionSet)
