"""Tahap 1: pipeline lewat command line.

Contoh:
  python cli.py video.mp4
  python cli.py "https://youtu.be/xxxx" --lang id --provider gemini
  python cli.py video.mp4 --provider mock --transcript transcript.json   # tanpa Whisper & tanpa API
  python cli.py materi.mp4 --campaign-brief brief.txt --campaign-name "Samsung SEA" --hashtags "#GalaxyAI" --count 8
"""
import argparse
import sys
import time

from app.pipeline.run import run_pipeline


def main() -> int:
    ap = argparse.ArgumentParser(description="Ubah video panjang jadi klip vertikal 9:16")
    ap.add_argument("source", help="Path MP4 lokal atau URL YouTube")
    ap.add_argument("--lang", default=None, help="auto | id | en")
    ap.add_argument("--provider", default=None, help="claude | claude_code | gemini | openai | mock (default dari .env)")
    ap.add_argument("--min", dest="dur_min", type=int, default=None, help="Durasi minimal klip (detik)")
    ap.add_argument("--max", dest="dur_max", type=int, default=None, help="Durasi maksimal klip (detik)")
    ap.add_argument("--style", default="bold-yellow", help="bold-yellow | clean-white | green-pop")
    ap.add_argument("--transcript", default=None, help="Pakai transkrip JSON yang sudah ada (lewati Whisper)")
    ap.add_argument("--keep-temp", action="store_true", help="Jangan hapus file sementara")
    ap.add_argument("--campaign-brief", default=None, help="File teks brief kampanye (mengaktifkan mode kampanye)")
    ap.add_argument("--campaign-name", default="", help="Nama kampanye")
    ap.add_argument("--hashtags", default="", help="Hashtag/mention wajib, dipisah spasi")
    ap.add_argument("--disclosure", default="Iklan", help="Teks label tanda iklan di awal klip")
    ap.add_argument("--count", type=int, default=5, help="Jumlah klip kampanye")
    a = ap.parse_args()

    campaign = None
    if a.campaign_brief:
        with open(a.campaign_brief, encoding="utf-8") as f:
            campaign = {"name": a.campaign_name, "brief": f.read(), "disclosure": a.disclosure,
                        "hashtags": a.hashtags.split(), "clip_count": a.count}

    t0 = time.time()

    def progress(stage: str, p: float, msg: str) -> None:
        print(f"[{time.time() - t0:6.1f}s] {stage:<12} {p * 100:5.1f}%  {msg}", flush=True)

    try:
        res = run_pipeline(a.source, language=a.lang, provider=a.provider, dur_min=a.dur_min,
                           dur_max=a.dur_max, subtitle_style=a.style, transcript_json=a.transcript,
                           keep_temp=a.keep_temp, campaign=campaign, on_progress=progress)
    except Exception as e:
        print(f"\nGAGAL: {e}", file=sys.stderr)
        return 1
    print(f"\nSelesai dalam {time.time() - t0:.1f} detik. Job {res.job_id}:")
    for c in res.clips:
        cd = c.candidate
        print(f"  #{c.index} [{cd.hook_score:3d}] {cd.start_time:7.1f}-{cd.end_time:7.1f}s  {cd.title}")
        print(f"       {c.path}  (wajah: {c.crop['faces_found']}/{c.crop['samples']} sampel)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
