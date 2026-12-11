# Clipper: platform clipping video otomatis

Video panjang (MP4 / link YouTube) → 3–5 klip vertikal 9:16 dengan subtitle word-by-word.

```
backend/   FastAPI + worker + pipeline (ingest, transkripsi, LLM, reframe, render)
frontend/  Next.js dashboard (Tahap 3)
storage/   raw / clips / temp (lokal, nanti bisa pindah ke S3/R2)
```

## Tahap 0: setup
```bash
cp .env.example .env            # default LLM_PROVIDER=claude_code (tanpa API key)
cd backend
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python scripts/check_env.py
```

### Pilihan LLM
| `LLM_PROVIDER` | Butuh | Catatan |
|---|---|---|
| `claude_code` | Claude Code terpasang dan sudah login (`claude` sekali) | Tanpa API key, memakai batas langganan Claude. Untuk pemakaian pribadi. |
| `claude` | `ANTHROPIC_API_KEY` | Bayar per token |
| `gemini` | `GEMINI_API_KEY` dari Google AI Studio | Ada paket gratis |
| `openai` | `OPENAI_API_KEY` | |
| `mock` | - | Hanya untuk tes pipeline |

## Tahap 1: pipeline CLI
```bash
cd backend
python cli.py video.mp4                         # pakai LLM_PROVIDER dari .env
python cli.py "https://youtu.be/xxxx" --lang id --provider gemini
python cli.py video.mp4 --provider mock         # tanpa API key (tes pipeline)
python cli.py video.mp4 --transcript t.json     # lewati Whisper, pakai transkrip yang ada
```
Hasil: `storage/clips/<job_id>/clip_XX.mp4` (1080x1920, H.264 High + AAC), `clips.json`, `transcript.json`.

Model Whisper bisa diisi nama (`small`) atau path folder model lokal di `WHISPER_MODEL`.
Deteksi wajah memakai OpenCV Haar (bawaan). Untuk MediaPipe, unduh `blaze_face_short_range.tflite`
dan isi path-nya di `MEDIAPIPE_FACE_MODEL`.

## Tahap 2: API + antrean
```bash
cd backend
uvicorn app.main:app --reload --port 8000
```
| Method | Endpoint | Keterangan |
|---|---|---|
| POST | `/api/jobs` | form: `url` (YouTube) **atau** `file` (video), `language`, `dur_min`, `dur_max`, `style`, `provider` |
| GET | `/api/jobs/{id}` | status: queued → downloading → transcribing → analyzing → rendering → completed / failed |
| GET | `/api/jobs/{id}/events` | progres real-time (Server-Sent Events) |
| GET | `/api/jobs/{id}/clips` | daftar klip, urut hook_score |
| GET | `/api/clips/{id}/video` | putar klip; `?download=1` untuk unduh |

Dokumentasi interaktif: http://localhost:8000/docs. Tes: `pip install -r requirements-dev.txt && pytest -q tests`.

## Tahap 3: dashboard
```bash
# terminal 1
cd backend && uvicorn app.main:app --reload --port 8000
# terminal 2
cd frontend && npm install && npm run dev
```
Buka http://localhost:3000, tempel link YouTube atau upload video, lalu pantau progresnya sampai klip muncul.

## Mode kampanye clipping
Untuk kampanye bayar per views (Content Rewards, Vyro, AyoKlip, dan sejenisnya).

Di dashboard, centang **Mode kampanye clipping**, lalu isi:
- nama kampanye, brief (salin dari halaman kampanye), dan hashtag/mention wajib;
- teks tanda iklan (default "Iklan") dan berapa detik tampil (0 = sepanjang klip);
- jumlah klip (1–15).

Hasilnya:
- klip yang dipilih sesuai brief, dengan label tanda iklan di pojok kiri atas;
- caption per platform (TikTok, Reels, Shorts judul + deskripsi, X) dengan tombol salin;
- **Unduh paket ZIP**: semua MP4, file `.txt` caption per klip, `daftar_klip.csv`
  (kolom link posting dan waktu posting untuk kamu isi), dan `brief_kampanye.txt`.

Lewat CLI:
```bash
python cli.py materi.mp4 --campaign-brief brief.txt --campaign-name "Nama" --hashtags "#tag @brand" --count 8
```
Mengunggah ke platform dan mengirim link ke kampanye tetap dilakukan sendiri.
Pakai materi resmi dari kampanye, bukan video orang lain tanpa izin.
