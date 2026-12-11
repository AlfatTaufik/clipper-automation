"""Generator subtitle .ass dengan highlight kata aktif (word-by-word).

Setiap baris berisi maksimal N kata. Untuk tiap kata, satu event Dialogue ditulis selama
kata itu diucapkan: kata aktif diberi warna highlight + sedikit membesar.
Posisi di ~68% tinggi layar, aman dari tombol/caption TikTok & Reels.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from app.pipeline.models import Word


@dataclass
class SubtitleStyle:
    font: str = "DejaVu Sans"
    size: int = 78
    primary: str = "&H00FFFFFF"     # putih (format ASS: &HAABBGGRR)
    highlight: str = "&H0000E5FF"   # kuning
    outline_color: str = "&H00000000"
    outline: int = 5
    shadow: int = 0
    bold: bool = True
    uppercase: bool = True
    words_per_line: int = 4
    margin_v: int = 620             # jarak dari bawah layar (px pada 1920)
    pop_scale: int = 112            # % ukuran kata aktif

    @classmethod
    def preset(cls, name: str) -> "SubtitleStyle":
        presets = {
            "bold-yellow": cls(),
            "clean-white": cls(highlight="&H00FFFFFF", uppercase=False, pop_scale=100, size=70,
                               primary="&H80FFFFFF"),
            "green-pop": cls(highlight="&H0066FF33", size=84, pop_scale=118),
        }
        return presets.get(name, cls())


def _ts(t: float) -> str:
    t = max(0.0, t)
    h, rem = divmod(t, 3600)
    m, s = divmod(rem, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"


def _escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("{", "(").replace("}", ")").replace("\n", " ")


def group_lines(words: list[Word], max_words: int, max_gap: float = 0.8) -> list[list[Word]]:
    """Kelompokkan kata jadi baris: pecah di max_words, jeda panjang, atau akhir kalimat."""
    lines, cur = [], []
    for w in words:
        if cur and (len(cur) >= max_words or w.start - cur[-1].end > max_gap
                    or cur[-1].text.endswith((".", "?", "!"))):
            lines.append(cur)
            cur = []
        cur.append(w)
    if cur:
        lines.append(cur)
    return lines


def build_ass(words: list[Word], clip_start: float, clip_end: float, width: int, height: int,
              style: SubtitleStyle, disclosure: str | None = None, disclosure_seconds: float = 3.0) -> str:
    """words memakai waktu absolut video sumber; output memakai waktu relatif klip."""
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Label,{style.font},{int(52 * height / 1920)},&H00FFFFFF,&H00FFFFFF,&H00202020,&H00202020,-1,0,0,0,100,100,1,0,3,14,0,7,{int(48 * width / 1080)},0,{int(150 * height / 1920)},1
Style: Main,{style.font},{style.size},{style.primary},{style.primary},{style.outline_color},&H80000000,{-1 if style.bold else 0},0,0,0,100,100,0,0,1,{style.outline},{style.shadow},2,60,60,{int(style.margin_v * height / 1920)},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    events = []
    rel = [Word(start=w.start - clip_start, end=w.end - clip_start, text=w.text)
           for w in words if w.end > clip_start and w.start < clip_end]
    duration = clip_end - clip_start
    if disclosure:  # label tanda iklan di pojok kiri atas, di bawah area status bar aplikasi
        until = duration if disclosure_seconds <= 0 else min(duration, disclosure_seconds)
        events.append(f"Dialogue: 1,{_ts(0)},{_ts(until)},Label,,0,0,0,,{_escape(disclosure)}")
    for line in group_lines(rel, style.words_per_line):
        texts = [_escape(w.text.upper() if style.uppercase else w.text) for w in line]
        for i, w in enumerate(line):
            start = w.start
            # Tahan kata aktif sampai kata berikutnya mulai, supaya tidak berkedip di sela kata
            end = line[i + 1].start if i + 1 < len(line) else w.end + 0.15
            start, end = max(0.0, start), min(duration, max(end, start + 0.08))
            parts = []
            for j, tx in enumerate(texts):
                if j == i:
                    parts.append(f"{{\\c{style.highlight}\\fscx{style.pop_scale}\\fscy{style.pop_scale}}}"
                                 f"{tx}{{\\c{style.primary}\\fscx100\\fscy100}}")
                else:
                    parts.append(tx)
            events.append(f"Dialogue: 0,{_ts(start)},{_ts(end)},Main,,0,0,0,,{' '.join(parts)}")
    return header + "\n".join(events) + "\n"


def write_ass(path: Path, *args, **kwargs) -> Path:
    path.write_text(build_ass(*args, **kwargs), encoding="utf-8")
    return path
