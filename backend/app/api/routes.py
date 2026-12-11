"""Endpoint API: buat job, cek status (polling atau SSE), daftar klip, download."""
from __future__ import annotations

import asyncio
import json
import re
import uuid
from pathlib import Path

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel

from app.config import get_settings
from app.db.models import Clip, Job, SessionLocal
from app.worker import FINAL, worker

router = APIRouter(prefix="/api")
YOUTUBE_RE = re.compile(r"^https?://(www\.|m\.)?(youtube\.com/(watch\?v=|shorts/|live/)|youtu\.be/)[\w-]{6,}")
STYLES = {"bold-yellow", "clean-white", "green-pop"}


class ClipOut(BaseModel):
    id: int
    index: int
    start_time: float
    end_time: float
    duration: float
    title: str
    hook_score: int
    reason: str
    video_url: str
    download_url: str


class JobOut(BaseModel):
    id: str
    source: str
    status: str
    progress: float
    message: str
    error: str | None
    options: dict
    created_at: str
    clip_count: int


def _job_out(job: Job) -> JobOut:
    return JobOut(id=job.id, source=job.source, status=job.status, progress=job.progress,
                  message=job.message, error=job.error, options=job.options or {},
                  created_at=job.created_at.isoformat(), clip_count=len(job.clips))


def _clip_out(c: Clip) -> ClipOut:
    return ClipOut(id=c.id, index=c.index, start_time=c.start_time, end_time=c.end_time,
                   duration=round(c.end_time - c.start_time, 2), title=c.title, hook_score=c.hook_score,
                   reason=c.reason, video_url=f"/api/clips/{c.id}/video",
                   download_url=f"/api/clips/{c.id}/video?download=1")


@router.post("/jobs", response_model=JobOut, status_code=201)
async def create_job(
    url: str | None = Form(None),
    file: UploadFile | None = File(None),
    language: str = Form("auto"),
    dur_min: int = Form(30),
    dur_max: int = Form(60),
    style: str = Form("bold-yellow"),
    provider: str | None = Form(None),
):
    s = get_settings()
    if bool(url) == bool(file and file.filename):
        raise HTTPException(422, "Kirim salah satu: url YouTube atau file video")
    if not (5 <= dur_min < dur_max <= 180):
        raise HTTPException(422, "Durasi klip harus 5-180 detik dan min < max")
    if style not in STYLES:
        raise HTTPException(422, f"Gaya subtitle tidak dikenal. Pilihan: {', '.join(sorted(STYLES))}")
    if language not in {"auto", "id", "en"}:
        raise HTTPException(422, "Bahasa harus auto, id, atau en")

    job_id = uuid.uuid4().hex[:10]
    source_path = None
    if url:
        url = url.strip()
        if not YOUTUBE_RE.match(url):
            raise HTTPException(422, "URL harus link video YouTube")
        source = url
    else:
        if not (file.content_type or "").startswith("video/") and not file.filename.lower().endswith(
                (".mp4", ".mov", ".mkv", ".webm")):
            raise HTTPException(415, "File harus video (mp4, mov, mkv, webm)")
        dest = s.dir("raw") / f"upload_{job_id}{Path(file.filename).suffix.lower() or '.mp4'}"
        with dest.open("wb") as f:
            while chunk := await file.read(1024 * 1024):
                f.write(chunk)
        source, source_path = file.filename, str(dest)

    with SessionLocal() as db:
        job = Job(id=job_id, source=source, source_path=source_path, status="queued", message="Dalam antrean",
                  options={"language": language, "dur_min": dur_min, "dur_max": dur_max,
                           "style": style, "provider": provider})
        db.add(job)
        db.commit()
        db.refresh(job)
        out = _job_out(job)
    worker.notify()
    return out


@router.get("/jobs", response_model=list[JobOut])
def list_jobs(limit: int = 20):
    with SessionLocal() as db:
        return [_job_out(j) for j in db.query(Job).order_by(Job.created_at.desc()).limit(limit)]


@router.get("/jobs/{job_id}", response_model=JobOut)
def get_job(job_id: str):
    with SessionLocal() as db:
        job = db.get(Job, job_id)
        if job is None:
            raise HTTPException(404, "Job tidak ditemukan")
        return _job_out(job)


@router.get("/jobs/{job_id}/clips", response_model=list[ClipOut])
def get_clips(job_id: str):
    with SessionLocal() as db:
        job = db.get(Job, job_id)
        if job is None:
            raise HTTPException(404, "Job tidak ditemukan")
        return [_clip_out(c) for c in sorted(job.clips, key=lambda c: -c.hook_score)]


@router.get("/jobs/{job_id}/events")
async def job_events(job_id: str, request: Request):
    """Server-Sent Events: kirim status setiap kali berubah, tutup saat completed/failed."""
    if get_job(job_id) is None:
        raise HTTPException(404, "Job tidak ditemukan")

    async def stream():
        last = None
        while not await request.is_disconnected():
            job = get_job(job_id)
            payload = job.model_dump_json()
            if payload != last:
                last = payload
                yield f"event: status\ndata: {payload}\n\n"
            if job.status in FINAL:
                yield "event: end\ndata: {}\n\n"
                return
            await asyncio.sleep(0.5)

    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.get("/clips/{clip_id}/video")
def clip_video(clip_id: int, download: int = 0):
    with SessionLocal() as db:
        clip = db.get(Clip, clip_id)
        if clip is None or not Path(clip.file_path).exists():
            raise HTTPException(404, "Klip tidak ditemukan")
        safe = re.sub(r"[^\w\- ]", "", clip.title)[:50].strip() or f"clip_{clip.index}"
        return FileResponse(clip.file_path, media_type="video/mp4",
                            filename=f"{safe}.mp4" if download else None)
