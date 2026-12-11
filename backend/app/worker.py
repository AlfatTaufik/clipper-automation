"""Worker latar belakang ringan: antrean di SQLite, satu thread pemroses.

Render video itu berat untuk CPU, jadi satu job dikerjakan sekali waktu (WORKER_CONCURRENCY=1).
Job yang tertinggal di status non-final saat server mati akan diantrekan ulang saat start.
Untuk skala besar, modul ini bisa diganti Celery + Redis tanpa mengubah API.
"""
from __future__ import annotations

import logging
import threading
import time

from app.db.models import Clip, Job, SessionLocal
from app.pipeline.run import run_pipeline

log = logging.getLogger("clipper.worker")
FINAL = {"completed", "failed"}


class Worker:
    def __init__(self, poll_interval: float = 1.0):
        self.poll_interval = poll_interval
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        with SessionLocal() as db:  # pulihkan job yang terputus
            for job in db.query(Job).filter(Job.status.notin_(FINAL | {"queued"})).all():
                job.status, job.progress, job.message = "queued", 0.0, "Diantrekan ulang setelah restart"
            db.commit()
        self._thread = threading.Thread(target=self._loop, name="clipper-worker", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()

    def notify(self) -> None:
        self._wake.set()

    def _next_job_id(self) -> str | None:
        with SessionLocal() as db:
            job = db.query(Job).filter(Job.status == "queued").order_by(Job.created_at).first()
            if job is None:
                return None
            job.status, job.message = "downloading", "Mulai diproses"
            db.commit()
            return job.id

    def _loop(self) -> None:
        while not self._stop.is_set():
            job_id = self._next_job_id()
            if job_id is None:
                self._wake.wait(self.poll_interval)
                self._wake.clear()
                continue
            self.process(job_id)

    @staticmethod
    def _update(job_id: str, **fields) -> None:
        with SessionLocal() as db:
            job = db.get(Job, job_id)
            for k, v in fields.items():
                setattr(job, k, v)
            db.commit()

    def process(self, job_id: str) -> None:
        with SessionLocal() as db:
            job = db.get(Job, job_id)
            source, opts = job.source_path or job.source, dict(job.options or {})

        last = {"t": 0.0}

        def progress(stage: str, p: float, msg: str) -> None:
            # Batasi tulis ke DB maksimal ~4x per detik, kecuali saat ganti tahap
            if stage in FINAL:  # status akhir ditulis worker setelah klip tersimpan di DB
                return
            now = time.monotonic()
            if stage in FINAL or p in (0.0, 1.0) or now - last["t"] > 0.25:
                last["t"] = now
                self._update(job_id, status=stage, progress=round(p, 3), message=msg)

        try:
            res = run_pipeline(source, job_id=job_id, language=opts.get("language"),
                               provider=opts.get("provider"), dur_min=opts.get("dur_min"),
                               dur_max=opts.get("dur_max"),
                               subtitle_style=opts.get("style") or "bold-yellow",
                               campaign=opts.get("campaign"), on_progress=progress)
        except Exception as e:  # pesan error ditampilkan apa adanya ke user
            log.exception("Job %s gagal", job_id)
            self._update(job_id, status="failed", error=str(e), message="Gagal")
            return
        with SessionLocal() as db:
            for c in res.clips:
                cd = c.candidate
                db.add(Clip(job_id=job_id, index=c.index, start_time=cd.start_time, end_time=cd.end_time,
                            title=cd.title, hook_score=cd.hook_score, reason=cd.reason,
                            file_path=c.path, crop=c.crop,
                            captions=c.captions.model_dump() if c.captions else None))
            job = db.get(Job, job_id)
            job.warnings = res.warnings
            job.status, job.progress, job.message = "completed", 1.0, f"{len(res.clips)} klip selesai"
            db.commit()


worker = Worker()
