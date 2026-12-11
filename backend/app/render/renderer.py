"""Render satu klip: potong -> crop 9:16 -> scale 1080x1920 -> burn subtitle .ass -> H.264 + AAC.

Modul ini sengaja berdiri sendiri (input: path video, waktu, CropPlan, file .ass) supaya
nanti bisa diganti renderer lain (mis. Remotion) tanpa menyentuh pipeline.
"""
from __future__ import annotations

from pathlib import Path

from app.config import get_settings
from app.pipeline.ffmpeg_utils import pick_video_encoder, run
from app.render.reframe import CropPlan


def _filter_path(p: Path) -> str:
    # Escape path untuk filtergraph FFmpeg (penting di Windows: C\:/...)
    return str(p.resolve()).replace("\\", "/").replace(":", "\\:").replace("'", "\\'")


def render_clip(src: str, start: float, end: float, plan: CropPlan, ass_path: Path | None,
                out_path: Path, temp_dir: Path) -> Path:
    s = get_settings()
    ow, oh = s.output_width, s.output_height
    x = plan.x_expr()
    vf = [f"crop={plan.crop_w}:{plan.crop_h}:'{x}':0", f"scale={ow}:{oh}:flags=lanczos", "setsar=1"]
    if ass_path is not None:
        vf.append(f"ass='{_filter_path(ass_path)}'")
    # Ekspresi crop panjang ditulis ke file script supaya tidak melebihi batas command line
    script = temp_dir / (out_path.stem + ".filter")
    script.write_text(",".join(vf), encoding="utf-8")
    cmd = [s.ffmpeg_bin, "-y", "-hide_banner", "-loglevel", "error",
           "-ss", f"{start:.3f}", "-i", src, "-t", f"{end - start:.3f}",
           "-filter_script:v", str(script),
           *pick_video_encoder(), "-pix_fmt", "yuv420p", "-profile:v", "high",
           "-c:a", "aac", "-b:a", "160k", "-ar", "48000",
           "-movflags", "+faststart", str(out_path)]
    try:
        run(cmd, f"Render {out_path.name}")
    finally:
        script.unlink(missing_ok=True)
    return out_path
