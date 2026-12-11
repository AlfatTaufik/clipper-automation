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


class VideoInfo(BaseModel):
    path: str
    duration: float
    width: int
    height: int
    fps: float
    has_audio: bool
