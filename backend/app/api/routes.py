"""Endpoint API: buat job, cek status (polling atau SSE), daftar klip, download."""
from __future__ import annotations

import asyncio
import io
import json
import re
import uuid
import zipfile
from pathlib import Path

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, Response, StreamingResponse
from pydantic import BaseModel

from app.config import get_settings
from app.db.models import Clip, Job, SessionLocal
from app.pipeline.captions import captions_text
from app.pipeline.models import CampaignBrief, ClipCaptions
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
    captions: dict | None = None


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
    warnings: list[str] = []


def _job_out(job: Job) -> JobOut:
    return JobOut(id=job.id, source=job.source, status=job.status, progress=job.progress,
                  message=job.message, error=job.error, options=job.options or {},
                  created_at=job.created_at.isoformat(), clip_count=len(job.clips),
                  warnings=job.warnings or [])


def _clip_out(c: Clip) -> ClipOut:
    return ClipOut(id=c.id, index=c.index, start_time=c.start_time, end_time=c.end_time,
                   duration=round(c.end_time - c.start_time, 2), title=c.title, hook_score=c.hook_score,
                   reason=c.reason, video_url=f"/api/clips/{c.id}/video",
                   download_url=f"/api/clips/{c.id}/video?download=1", captions=c.captions)


@router.post("/jobs", response_model=JobOut, status_code=201)
async def create_job(
    url: str | None = Form(None),
    file: UploadFile | None = File(None),
    language: str = Form("auto"),
    dur_min: int = Form(30),
    dur_max: int = Form(60),
    style: str = Form("bold-yellow"),
    provider: str | None = Form(None),
    mode: str = Form("viral"),
    campaign_name: str = Form(""),
    campaign_brief: str = Form(""),
    disclosure: str = Form("Iklan"),
    disclosure_seconds: float = Form(3.0),
    hashtags: str = Form(""),
    clip_count: int = Form(5),
    rate_per_1k: float = Form(0.0),
    min_payout: float = Form(0.0),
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

    if mode not in {"viral", "campaign"}:
        raise HTTPException(422, "mode harus viral atau campaign")
    campaign = None
    if mode == "campaign":
        if not (1 <= clip_count <= 15):
            raise HTTPException(422, "Jumlah klip kampanye harus 1-15")
        if not (0 <= disclosure_seconds <= 60):
            raise HTTPException(422, "Durasi label iklan harus 0-60 detik (0 = sepanjang klip)")
        tags = [t if t.startswith(("#", "@")) else f"#{t}" for t in re.split(r"[\s,]+", hashtags) if t]
        campaign = CampaignBrief(name=campaign_name.strip()[:120], brief=campaign_brief.strip()[:6000],
                                 disclosure=disclosure.strip()[:40], disclosure_seconds=disclosure_seconds,
                                 hashtags=tags[:20], clip_count=clip_count,
                                 rate_per_1k=max(0.0, rate_per_1k), min_payout=max(0.0, min_payout))
        campaign = {**campaign.model_dump(), "min_views": campaign.min_views}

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
                           "style": style, "provider": provider, "mode": mode, "campaign": campaign})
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


@router.get("/jobs/{job_id}/package")
def job_package(job_id: str):
    """ZIP siap unggah: semua klip (urut hook score) + caption per platform + ringkasan CSV."""
    import csv

    with SessionLocal() as db:
        job = db.get(Job, job_id)
        if job is None:
            raise HTTPException(404, "Job tidak ditemukan")
        if job.status != "completed":
            raise HTTPException(409, "Job belum selesai")
        clips = sorted(job.clips, key=lambda c: -c.hook_score)
        campaign = (job.options or {}).get("campaign") or {}

    buf = io.BytesIO()
    rows = io.StringIO()
    w = csv.writer(rows)
    w.writerow(["no", "file", "hook_score", "judul", "tiktok", "reels", "shorts_title",
                "shorts_description", "x", "link_posting", "waktu_posting"])
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as z:  # MP4 sudah terkompresi
        for n, c in enumerate(clips, 1):
            safe = re.sub(r"[^\w\- ]", "", c.title)[:40].strip() or "klip"
            name = f"{n:02d}_{safe}"
            if Path(c.file_path).exists():
                z.write(c.file_path, f"{name}.mp4")
            if c.captions:
                cap = ClipCaptions.model_validate(c.captions)
                z.writestr(f"{name}.txt", captions_text(c.title, cap))
                w.writerow([n, f"{name}.mp4", c.hook_score, c.title, cap.tiktok, cap.reels, cap.shorts_title,
                            cap.shorts_description, cap.x, "", ""])
            else:
                w.writerow([n, f"{name}.mp4", c.hook_score, c.title, "", "", "", "", "", "", ""])
        z.writestr("daftar_klip.csv", "\ufeff" + rows.getvalue())
        if campaign:
            z.writestr("brief_kampanye.txt",
                       f"{campaign.get('name', '')}\n\n{campaign.get('brief', '')}\n\n"
                       f"Hashtag wajib: {' '.join(campaign.get('hashtags', []))}\n"
                       + (f"Target: minimal {campaign['min_views']:,} views per klip supaya dibayar "
                          f"(min payout ${campaign.get('min_payout', 0):g} / ${campaign.get('rate_per_1k', 0):g} "
                          "per 1.000 views).\n" if campaign.get("min_views") else "")
                       +
                       "Ingat: kirim link ke kampanye segera setelah posting (sering maksimal 30 menit).\n")
    slug = re.sub(r"[^\w\-]", "_", campaign.get("name") or job_id)[:40]
    return Response(buf.getvalue(), media_type="application/zip",
                    headers={"Content-Disposition": f'attachment; filename="clipper_{slug}.zip"'})
