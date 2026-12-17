"""Struktur data yang dipakai bersama oleh seluruh pipeline."""
from __future__ import annotations

from pydantic import BaseModel, Field


class Word(BaseModel):
    start: float
    end: float
    text: str


class Segment(BaseModel):
    start: float
    end: float
    text: str
    words: list[Word] = Field(default_factory=list)


class Transcript(BaseModel):
    language: str
    duration: float
    segments: list[Segment]

    @property
    def words(self) -> list[Word]:
        return [w for s in self.segments for w in s.words]

    def words_between(self, start: float, end: float) -> list[Word]:
        return [w for w in self.words if w.start >= start - 0.05 and w.end <= end + 0.05]


class ClipCandidate(BaseModel):
    """Satu klip yang dipilih LLM (format strict JSON)."""
    start_time: float = Field(description="Detik mulai klip di video sumber")
    end_time: float = Field(description="Detik selesai klip di video sumber")
    title: str = Field(description="Judul pendek yang menarik untuk klip")
    hook_score: int = Field(ge=1, le=100, description="Seberapa kuat hook-nya, 1-100")
    reason: str = Field(description="Alasan singkat kenapa momen ini menarik")


class ClipSelection(BaseModel):
    clips: list[ClipCandidate]


class CampaignBrief(BaseModel):
    """Brief kampanye clipping (Content Rewards, Vyro, AyoKlip, dll.), diisi user."""
    name: str = ""
    brief: str = ""                      # aturan, pesan utama, larangan, dari halaman kampanye
    disclosure: str = "Iklan"            # label tanda iklan yang ditempel di awal klip
    disclosure_seconds: float = 3.0      # 0 = tampil sepanjang klip
    hashtags: list[str] = Field(default_factory=list)  # hashtag/mention wajib dari brief
    clip_count: int = 5
    rate_per_1k: float = 0.0             # bayaran per 1.000 views (USD), dari halaman kampanye
    min_payout: float = 0.0              # minimal bayar per klip (USD); di bawah ini klip tidak dibayar

    @property
    def min_views(self) -> int:
        """Views minimal supaya klip dibayar: min_payout / rate x 1000."""
        return round(self.min_payout / self.rate_per_1k * 1000) if self.rate_per_1k > 0 else 0


class ClipCaptions(BaseModel):
    """Caption siap tempel untuk satu klip."""
    index: int = Field(description="Nomor klip, mulai dari 1")
    tiktok: str = Field(description="Caption TikTok, maksimal 150 karakter, termasuk hashtag")
    reels: str = Field(description="Caption Instagram Reels, 1-3 kalimat plus hashtag")
    shorts_title: str = Field(description="Judul YouTube Shorts, maksimal 90 karakter, akhiri dengan #shorts")
    shorts_description: str = Field(description="Deskripsi YouTube Shorts, 1-2 kalimat plus hashtag")
    x: str = Field(description="Teks post X (Twitter), maksimal 250 karakter termasuk hashtag")


class CaptionSet(BaseModel):
    items: list[ClipCaptions]


class VideoInfo(BaseModel):
    path: str
    duration: float
    width: int
    height: int
    fps: float
    has_audio: bool
