"""Smart reframe 16:9 -> 9:16.

Tahap 1: deteksi wajah pada sampel frame -> posisi crop horizontal yang dihaluskan
(median + EMA) -> dipakai FFmpeg sebagai crop dinamis lewat ekspresi piecewise-linear.
Fallback: center crop jika tidak ada wajah.

Detektor: MediaPipe Tasks (jika MEDIAPIPE_FACE_MODEL diisi) atau OpenCV Haar cascade (bawaan).
"""
from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

from app.config import get_settings


@dataclass
class CropPlan:
    crop_w: int
    crop_h: int
    # (waktu relatif terhadap awal klip, x kiri crop) setelah dihaluskan
    keyframes: list[tuple[float, int]]
    faces_found: int
    samples: int

    @property
    def is_static(self) -> bool:
        return len({x for _, x in self.keyframes}) <= 1

    def x_expr(self) -> str:
        """Ekspresi FFmpeg untuk x crop sebagai fungsi waktu t (interpolasi linear antar keyframe)."""
        kf = self.keyframes
        if self.is_static:
            return str(kf[0][1])
        expr = str(kf[-1][1])
        for (t0, x0), (t1, x1) in reversed(list(zip(kf, kf[1:]))):
            seg = f"{x0}+({x1 - x0})*(t-{t0:.3f})/{max(t1 - t0, 1e-3):.3f}"
            expr = f"if(lt(t,{t1:.3f}),{seg},{expr})"
        return expr


class FaceDetector:
    def __init__(self):
        s = get_settings()
        self._mp = None
        if s.mediapipe_face_model:
            from mediapipe.tasks.python import BaseOptions, vision
            opts = vision.FaceDetectorOptions(base_options=BaseOptions(model_asset_path=s.mediapipe_face_model),
                                              min_detection_confidence=0.5)
            self._mp = vision.FaceDetector.create_from_options(opts)
        self._haar = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")

    def detect(self, frame_bgr: np.ndarray) -> list[tuple[int, int, int, int]]:
        """Kembalikan list (x, y, w, h) wajah, terbesar dulu."""
        if self._mp is not None:
            import mediapipe as mp
            img = mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB))
            boxes = [(d.bounding_box.origin_x, d.bounding_box.origin_y, d.bounding_box.width, d.bounding_box.height)
                     for d in self._mp.detect(img).detections]
        else:
            h = frame_bgr.shape[0]
            scale = 480 / h if h > 480 else 1.0  # perkecil supaya cepat
            small = cv2.resize(frame_bgr, None, fx=scale, fy=scale) if scale != 1.0 else frame_bgr
            gray = cv2.equalizeHist(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY))
            found = self._haar.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=6, minSize=(40, 40))
            boxes = [tuple(int(v / scale) for v in b) for b in found]
        return sorted(boxes, key=lambda b: -b[2] * b[3])


def plan_crop(video_path: str, start: float, end: float, src_w: int, src_h: int,
              sample_every: float = 0.5, smooth: float = 0.15) -> CropPlan:
    s = get_settings()
    target_ratio = s.output_width / s.output_height
    crop_h = src_h
    crop_w = min(src_w, int(round(src_h * target_ratio / 2) * 2))
    max_x = src_w - crop_w
    center_x = max_x // 2
    if max_x <= 0:
        return CropPlan(crop_w, crop_h, [(0.0, 0)], 0, 0)

    detector = FaceDetector()
    cap = cv2.VideoCapture(video_path)
    times = np.arange(start, end, sample_every)
    raw: list[tuple[float, float | None]] = []
    for t in times:
        cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
        ok, frame = cap.read()
        if not ok:
            raw.append((t - start, None))
            continue
        faces = detector.detect(frame)
        raw.append((t - start, faces[0][0] + faces[0][2] / 2 if faces else None))
    cap.release()

    found = sum(1 for _, c in raw if c is not None)
    if found == 0:
        return CropPlan(crop_w, crop_h, [(0.0, center_x)], 0, len(raw))

    # Isi celah tanpa wajah dengan posisi terakhir yang diketahui (atau pertama yang diketahui)
    first = next(c for _, c in raw if c is not None)
    filled, last = [], first
    for t, c in raw:
        last = c if c is not None else last
        filled.append((t, last))
    xs = np.array([c for _, c in filled])
    # Median filter (buang loncatan deteksi palsu) lalu EMA (gerak kamera halus)
    k = 5
    padded = np.pad(xs, (k // 2, k // 2), mode="edge")
    med = np.array([np.median(padded[i:i + k]) for i in range(len(xs))])
    ema = [med[0]]
    for v in med[1:]:
        ema.append(ema[-1] + smooth * (v - ema[-1]))
    lefts = np.clip(np.array(ema) - crop_w / 2, 0, max_x).astype(int)

    # Dead zone: kalau gerakannya kecil (< 4% lebar), kunci kamera supaya tidak "goyang"
    if lefts.max() - lefts.min() < src_w * 0.04:
        return CropPlan(crop_w, crop_h, [(0.0, int(np.median(lefts)))], found, len(raw))
    keyframes = [(float(t), int(x)) for (t, _), x in zip(filled, lefts)]
    # Kurangi keyframe yang hampir sama supaya ekspresi FFmpeg tetap pendek
    reduced = [keyframes[0]]
    for t, x in keyframes[1:]:
        if abs(x - reduced[-1][1]) >= 6:
            reduced.append((t, x))
    if reduced[-1] != keyframes[-1]:
        reduced.append(keyframes[-1])
    return CropPlan(crop_w, crop_h, reduced[:400], found, len(raw))
