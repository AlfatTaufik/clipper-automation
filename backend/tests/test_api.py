"""Tes API end-to-end tanpa internet: Whisper dipalsukan, LLM memakai provider mock.

Jalankan dari folder backend:  STORAGE_DIR=/tmp/clipper-test pytest -q tests
"""
import json
import os
import subprocess
import time
from pathlib import Path

import pytest

os.environ.setdefault("STORAGE_DIR", "/tmp/clipper-test-storage")
os.environ["LLM_PROVIDER"] = "mock"

from fastapi.testclient import TestClient  # noqa: E402

from app.pipeline import run as run_mod  # noqa: E402
from app.pipeline.models import Segment, Transcript, Word  # noqa: E402


def fake_transcript(duration: float) -> Transcript:
    segs, t = [], 0.5
    words = "ini cara paling cepat belajar coding tanpa bingung sama sekali".split()
    while t < duration - 5:
        ws = []
        for w in words:
            ws.append(Word(start=round(t, 2), end=round(t + 0.35, 2), text=w))
            t += 0.4
        ws[-1].text += "."
        segs.append(Segment(start=ws[0].start, end=ws[-1].end, text=" ".join(w.text for w in ws), words=ws))
        t += 0.5
    return Transcript(language="id", duration=duration, segments=segs)


@pytest.fixture(scope="module")
def video(tmp_path_factory) -> Path:
    p = tmp_path_factory.mktemp("v") / "talk.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc2=size=1280x720:rate=25",
                    "-f", "lavfi", "-i", "sine=frequency=300", "-t", "60", "-c:v", "libx264", "-preset",
                    "ultrafast", "-c:a", "aac", "-shortest", str(p)], check=True)
    return p


@pytest.fixture(scope="module")
def client():
    run_mod.extract_audio = lambda video, out: Path(video)
    run_mod.transcribe = lambda audio, lang=None, on_progress=None: fake_transcript(60)
    from app.main import app
    with TestClient(app) as c:
        yield c


def test_validation(client):
    assert client.post("/api/jobs", data={"url": "https://example.com/x"}).status_code == 422
    assert client.post("/api/jobs", data={}).status_code == 422
    assert client.get("/api/jobs/nope").status_code == 404


def test_upload_job_end_to_end(client, video):
    with video.open("rb") as f:
        r = client.post("/api/jobs", files={"file": ("talk.mp4", f, "video/mp4")},
                        data={"dur_min": "10", "dur_max": "20", "style": "green-pop"})
    assert r.status_code == 201, r.text
    job_id = r.json()["id"]

    seen = set()
    deadline = time.time() + 240
    while time.time() < deadline:
        job = client.get(f"/api/jobs/{job_id}").json()
        seen.add(job["status"])
        if job["status"] in ("completed", "failed"):
            break
        time.sleep(0.5)
    assert job["status"] == "completed", job
    assert "rendering" in seen

    clips = client.get(f"/api/jobs/{job_id}/clips").json()
    assert 1 <= len(clips) <= 5
    assert all(10 * 0.5 <= c["duration"] <= 20 * 1.5 for c in clips)
    v = client.get(clips[0]["video_url"])
    assert v.status_code == 200 and v.headers["content-type"] == "video/mp4" and len(v.content) > 10_000

    # SSE: job sudah selesai, stream harus mengirim status lalu event end
    with client.stream("GET", f"/api/jobs/{job_id}/events") as s:
        body = "".join(s.iter_text())
    assert "event: status" in body and "event: end" in body
    assert json.loads(body.split("data: ")[1].split("\n")[0])["status"] == "completed"


def test_campaign_job_package(client, video):
    import io
    import zipfile

    with video.open("rb") as f:
        r = client.post("/api/jobs", files={"file": ("materi.mp4", f, "video/mp4")},
                        data={"dur_min": "8", "dur_max": "15", "mode": "campaign",
                              "campaign_name": "Tes Kampanye", "campaign_brief": "Tonjolkan cara belajar coding",
                              "hashtags": "GalaxyAI, @brandku", "disclosure": "Iklan", "clip_count": "3",
                              "rate_per_1k": "1", "min_payout": "2"})
    assert r.status_code == 201, r.text
    job_id = r.json()["id"]
    assert r.json()["options"]["campaign"]["hashtags"] == ["#GalaxyAI", "@brandku"]
    assert r.json()["options"]["campaign"]["min_views"] == 2000
    deadline = time.time() + 240
    while time.time() < deadline:
        job = client.get(f"/api/jobs/{job_id}").json()
        if job["status"] in ("completed", "failed"):
            break
        time.sleep(0.5)
    assert job["status"] == "completed", job

    clips = client.get(f"/api/jobs/{job_id}/clips").json()
    assert 1 <= len(clips) <= 3
    cap = clips[0]["captions"]
    assert cap and "#GalaxyAI" in cap["tiktok"] and "@brandku" in cap["x"]

    z = client.get(f"/api/jobs/{job_id}/package")
    assert z.status_code == 200 and z.headers["content-type"] == "application/zip"
    names = zipfile.ZipFile(io.BytesIO(z.content)).namelist()
    assert "daftar_klip.csv" in names and "brief_kampanye.txt" in names
    assert sum(n.endswith(".mp4") for n in names) == len(clips)
    assert sum(n.endswith(".txt") and n.startswith("0") for n in names) == len(clips)


def test_disclosure_label_in_ass():
    from app.render.subtitles import SubtitleStyle, build_ass
    words = [Word(start=1.0, end=1.3, text="halo")]
    ass = build_ass(words, 0.0, 10.0, 1080, 1920, SubtitleStyle(), disclosure="Iklan", disclosure_seconds=3)
    assert "Style: Label" in ass and ",Label,,0,0,0,,Iklan" in ass and "0:00:03.00" in ass
