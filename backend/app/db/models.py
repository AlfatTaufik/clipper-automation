"""Model database (SQLite via SQLAlchemy 2.0)."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import JSON, DateTime, Float, ForeignKey, Integer, String, Text, create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship, sessionmaker

from app.config import get_settings


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class Job(Base):
    __tablename__ = "jobs"

    id: Mapped[str] = mapped_column(String(16), primary_key=True)
    source: Mapped[str] = mapped_column(Text)              # URL YouTube atau nama file upload
    source_path: Mapped[str | None] = mapped_column(Text)  # path lokal setelah upload
    status: Mapped[str] = mapped_column(String(16), default="queued", index=True)
    progress: Mapped[float] = mapped_column(Float, default=0.0)  # 0..1 untuk tahap saat ini
    message: Mapped[str] = mapped_column(Text, default="")
    error: Mapped[str | None] = mapped_column(Text)
    options: Mapped[dict] = mapped_column(JSON, default=dict)  # language, dur_min, dur_max, style, provider, campaign
    warnings: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)

    clips: Mapped[list["Clip"]] = relationship(back_populates="job", cascade="all, delete-orphan",
                                               order_by="Clip.index")


class Clip(Base):
    __tablename__ = "clips"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_id: Mapped[str] = mapped_column(ForeignKey("jobs.id"), index=True)
    index: Mapped[int] = mapped_column(Integer)
    start_time: Mapped[float] = mapped_column(Float)
    end_time: Mapped[float] = mapped_column(Float)
    title: Mapped[str] = mapped_column(Text)
    hook_score: Mapped[int] = mapped_column(Integer)
    reason: Mapped[str] = mapped_column(Text, default="")
    file_path: Mapped[str] = mapped_column(Text)
    crop: Mapped[dict] = mapped_column(JSON, default=dict)
    captions: Mapped[dict | None] = mapped_column(JSON, nullable=True)  # tiktok, reels, shorts_*, x
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    job: Mapped[Job] = relationship(back_populates="clips")


def _db_url() -> str:
    s = get_settings()
    return f"sqlite:///{s.storage / 'app.db'}"


engine = create_engine(_db_url(), connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(engine, expire_on_commit=False)


# Kolom yang ditambahkan setelah versi pertama: (tabel, kolom, tipe SQL)
_ADDED_COLUMNS = [("jobs", "warnings", "JSON"), ("clips", "captions", "JSON")]


def init_db() -> None:
    get_settings().storage.mkdir(parents=True, exist_ok=True)
    Base.metadata.create_all(engine)
    # Migrasi ringan untuk database lama: tambah kolom yang belum ada
    insp = inspect(engine)
    with engine.begin() as conn:
        for table, col, typ in _ADDED_COLUMNS:
            if col not in {c["name"] for c in insp.get_columns(table)}:
                conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {col} {typ}"))
