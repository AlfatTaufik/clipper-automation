"""Tahap 0: cek environment. Jalankan: python backend/scripts/check_env.py"""
import importlib, platform, shutil, subprocess, sys, os

def ver(cmd):
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
        return (out.stdout or out.stderr).splitlines()[0]
    except Exception as e:
        return f"TIDAK ADA ({e.__class__.__name__})"

print("== Sistem ==")
print("OS        :", platform.platform())
print("CPU cores :", os.cpu_count())
print("Python    :", sys.version.split()[0])
print("Node.js   :", ver(["node", "--version"]))
print("FFmpeg    :", ver(["ffmpeg", "-version"]))
print("yt-dlp    :", ver([sys.executable, "-m", "yt_dlp", "--version"]))

print("\n== GPU / hardware encoder ==")
print("nvidia-smi:", "ada" if shutil.which("nvidia-smi") else "tidak ada")
enc = subprocess.run(["ffmpeg", "-hide_banner", "-encoders"], capture_output=True, text=True).stdout if shutil.which("ffmpeg") else ""
def works(name):
    # encoder bisa "ada" di build FFmpeg tapi gagal kalau hardware-nya tidak ada, jadi uji encode 1 detik
    r = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=640x360:rate=30",
                        "-t", "1", "-c:v", name, "-f", "null", "-"], capture_output=True, text=True)
    return r.returncode == 0
for name in ["h264_nvenc", "h264_qsv", "h264_videotoolbox", "h264_amf", "libx264"]:
    status = ("BISA DIPAKAI" if works(name) else "ada, tapi gagal (tidak ada hardware)") if name in enc else "tidak ada"
    print(f"{name:18}:", status)

print("\n== Library Python ==")
for mod in ["fastapi", "sqlalchemy", "faster_whisper", "yt_dlp", "cv2", "mediapipe", "google.genai", "openai"]:
    try:
        importlib.import_module(mod); print(f"{mod:15}: OK")
    except Exception as e:
        print(f"{mod:15}: BELUM ({e.__class__.__name__})")
