"""Abstraksi provider LLM untuk memilih momen viral.

Ganti provider lewat LLM_PROVIDER di .env: claude | gemini | openai | mock
"""
from __future__ import annotations

from abc import ABC, abstractmethod

from app.pipeline.models import ClipSelection, Transcript

SYSTEM_PROMPT = """Kamu editor video short-form (TikTok, Reels, Shorts) yang jago menemukan momen viral.
Dari transkrip ber-timestamp, pilih segmen yang:
- dibuka dengan hook kuat di 3 detik pertama (pertanyaan, klaim mengejutkan, emosi, konflik, angka);
- punya alur tuntas: mulai di awal kalimat dan selesai di akhir kalimat, tidak terpotong di tengah ide;
- bisa dipahami tanpa menonton sisa video;
- tidak saling tumpang tindih.
Gunakan timestamp persis dari transkrip. Judul dalam bahasa yang sama dengan transkrip, maksimal 60 karakter.
hook_score 1-100: seberapa besar kemungkinan penonton berhenti scroll dan menonton sampai habis."""


def build_user_prompt(t: Transcript, n_min: int, n_max: int, dur_min: int, dur_max: int) -> str:
    lines = [f"[{s.start:.1f}-{s.end:.1f}] {s.text}" for s in t.segments]
    return (
        f"Bahasa transkrip: {t.language}. Durasi video: {t.duration:.0f} detik.\n"
        f"Pilih {n_min} sampai {n_max} klip, masing-masing berdurasi {dur_min}-{dur_max} detik.\n"
        f"Jika video terlalu pendek, pilih sebanyak yang masuk akal.\n\n"
        "TRANSKRIP:\n" + "\n".join(lines)
    )


class LLMError(RuntimeError):
    pass


class LLMProvider(ABC):
    name: str = "base"

    @abstractmethod
    def select_clips(self, transcript: Transcript, n_min: int, n_max: int,
                     dur_min: int, dur_max: int) -> ClipSelection:
        ...
