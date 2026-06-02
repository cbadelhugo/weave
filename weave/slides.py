"""Detección de slides en video Zoom con screenshare + matching contra PNGs.

Sirve para videos tipo "Llamada Café Ritual": grabación principal donde el
contenido alterna entre cara-sola del speaker y screenshare de Canva con
slide visible.

Output: segmentos {start, end, mode: 'A' (con slide) | 'B' (sin), slide_png}.
La capa de render aplicará layout EpM "Invitada" durante A y fondo limpio en B.
"""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass, asdict
from pathlib import Path

import cv2
import imagehash
import numpy as np
import pytesseract
from PIL import Image


# Heurística más robusta: cuando hay screenshare de Canva en Zoom, aparece un
# TILE del speaker en la esquina superior-derecha (siempre, ~24% ancho × 25% alto).
# Ese tile tiene una cara → bordes definidos. Cuando no hay screenshare, esa misma
# región es parte del cuarto/cara grande → mucho menos detalle de bordes.
SPEAKER_TILE_ROI_X_FRAC = 0.76     # inicia el tile en x = 76% del ancho
SPEAKER_TILE_ROI_Y_FRAC = 0.25     # tile termina en y = 25% del alto
SPEAKER_TILE_EDGE_MIN = 0.035      # fracción de pixels-borde dentro del tile


@dataclass
class SlideSegment:
    start: float
    end: float
    mode: str               # 'A' (con slide) | 'B' (sin slide)
    slide_png: str = ""     # path del PNG matched (solo en mode A)
    slide_score: float = 0  # hamming distance al PNG (menor = mejor)
    # Cropdetect dinámico — quita pillarbox del frame antes de meterlo al layout.
    crop_x: int = 0
    crop_y: int = 0
    crop_w: int = 0
    crop_h: int = 0
    # Nombre del speaker activo en este segmento (para badge brandeado).
    speaker: str = ""
    # Source video override: 'main' (con screenshare) o 'gallery' (cam grid only).
    video_source: str = "main"
    # Mode C: crop del screenshare (override del default Karol G). Si share_w=0, usa default.
    share_x: int = 0
    share_y: int = 0
    share_w: int = 0
    share_h: int = 0


def detect_content_bbox(frame_bgr: np.ndarray, dark_thresh: int = 85) -> tuple[int, int, int, int]:
    """Bbox del área no-pillarbox. Detecta barras laterales/horizontales oscuras.

    Threshold alto (60) — el pillarbox de Zoom suele ser gris medio, no negro puro.
    Devuelve (x, y, w, h). Si no detecta barras, devuelve frame completo.
    """
    h, w = frame_bgr.shape[:2]
    gray = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY)
    col_mean = gray.mean(axis=0)
    row_mean = gray.mean(axis=1)

    def first_above(arr):
        for i, v in enumerate(arr):
            if v > dark_thresh:
                return i
        return 0

    def last_above(arr):
        for i in range(len(arr) - 1, -1, -1):
            if arr[i] > dark_thresh:
                return i
        return len(arr) - 1

    x0 = first_above(col_mean)
    x1 = last_above(col_mean)
    y0 = first_above(row_mean)
    y1 = last_above(row_mean)

    # Sanity: si el bbox detectado es muy pequeño, devuelve completo (frame puede ser muy oscuro genuino).
    bw, bh = x1 - x0 + 1, y1 - y0 + 1
    if bw < w * 0.4 or bh < h * 0.4:
        return 0, 0, w, h
    # Redondear a pares (h264 prefiere dimensiones pares)
    x0 = x0 // 2 * 2
    y0 = y0 // 2 * 2
    bw = (bw // 2) * 2
    bh = (bh // 2) * 2
    return x0, y0, bw, bh


KNOWN_SPEAKERS_DEFAULT = [
    "Jane Doe",
    "Jane Doe",
    "Jane Doe",
    "Yadira Mera Carabali",
]


def fuzzy_match_speaker(raw: str, known: list[str]) -> str:
    """Devuelve el nombre conocido más cercano al texto OCR, o '' si ninguno cerca."""
    if not raw or not known:
        return ""
    from difflib import SequenceMatcher
    raw_l = raw.lower()
    best, best_score = "", 0.0
    for k in known:
        s = SequenceMatcher(None, raw_l, k.lower()).ratio()
        if s > best_score:
            best_score, best = s, k
    return best if best_score >= 0.55 else ""


def read_zoom_label(frame_bgr: np.ndarray, mode: str) -> str:
    """OCR del label de Zoom (nombre del speaker).

    En modo A (screenshare): label dentro del tile arriba-derecha, abajo izq del tile.
    En modo B (cámara): label abajo-izq del frame entero.
    """
    h, w = frame_bgr.shape[:2]
    if mode == "A":
        # tile en x=1042-1362, y=0-180 aprox (asume 1362x720)
        x0, y0 = int(w * 0.765), int(h * 0.20)
        x1, y1 = int(w * 0.92), int(h * 0.26)
    else:
        # Label en abajo-izq del frame
        x0, y0 = int(w * 0.0), int(h * 0.93)
        x1, y1 = int(w * 0.22), int(h * 0.995)
    roi = frame_bgr[y0:y1, x0:x1]
    if roi.size == 0:
        return ""
    # Pre-procesar: gris + scale up + threshold para mejor OCR
    gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
    gray = cv2.resize(gray, None, fx=3, fy=3, interpolation=cv2.INTER_CUBIC)
    _, bw = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    # OCR
    try:
        text = pytesseract.image_to_string(bw, config="--psm 7 -l eng")
    except Exception:
        return ""
    text = text.strip().replace("\n", " ")
    # Filtrar: solo letras + espacios, minimum 3 chars
    import re
    cleaned = re.sub(r"[^A-Za-zÁÉÍÓÚáéíóúÑñ ]", "", text).strip()
    cleaned = re.sub(r"\s+", " ", cleaned)
    if len(cleaned) < 3:
        return ""
    return cleaned


def is_screenshare_frame(frame_bgr: np.ndarray) -> bool:
    """True si el frame muestra screenshare (con tile del speaker arriba-der).

    Detección: densidad de bordes en la ROI esperada del tile speaker. Cuando
    hay screenshare, ese tile siempre está ahí con una cara → bordes definidos.
    Cuando es full-frame de speaker, esa misma ROI es parte del cuarto o de la
    cabeza → casi sin bordes definidos.
    """
    h, w = frame_bgr.shape[:2]
    tile = frame_bgr[: int(h * SPEAKER_TILE_ROI_Y_FRAC), int(w * SPEAKER_TILE_ROI_X_FRAC):, :]
    gray = cv2.cvtColor(tile, cv2.COLOR_BGR2GRAY)
    edges = cv2.Canny(gray, 60, 150)
    density = float(edges.mean() / 255.0)
    return density >= SPEAKER_TILE_EDGE_MIN


def extract_slide_region(frame_bgr: np.ndarray) -> np.ndarray:
    """Recorta SOLO la slide (excluyendo chrome del browser arriba y tile del speaker
    en la esquina sup-der). Calibrado para zoom+canva a 1362x720."""
    h, w = frame_bgr.shape[:2]
    top = int(h * 0.13)
    bottom = int(h * 0.97)
    left = int(w * 0.008)
    right = int(w * 0.76)   # antes 0.80, ahora 0.76 para no tomar tile speaker
    return frame_bgr[top:bottom, left:right]


def phash_of_image(pil_or_bgr) -> imagehash.ImageHash:
    if isinstance(pil_or_bgr, np.ndarray):
        rgb = cv2.cvtColor(pil_or_bgr, cv2.COLOR_BGR2RGB)
        img = Image.fromarray(rgb)
    else:
        img = pil_or_bgr
    return imagehash.phash(img, hash_size=16)


def build_slide_index(slides_dir: Path) -> list[tuple[Path, imagehash.ImageHash]]:
    """phash de cada PNG del directorio de slides."""
    pngs = sorted(slides_dir.glob("*.png"), key=lambda p: _natural_key(p.name))
    index = []
    for p in pngs:
        try:
            img = Image.open(p).convert("RGB")
            index.append((p, imagehash.phash(img, hash_size=16)))
        except Exception:
            continue
    return index


def _natural_key(s: str) -> tuple:
    import re
    return tuple((0, int(t)) if t.isdigit() else (1, t) for t in re.findall(r"\d+|\D+", s))


def match_slide(frame_bgr: np.ndarray, index: list[tuple[Path, imagehash.ImageHash]]
                ) -> tuple[Path | None, float]:
    if not index:
        return None, float("inf")
    region = extract_slide_region(frame_bgr)
    h = phash_of_image(region)
    best, best_dist = None, 999.0
    for path, idx_hash in index:
        d = h - idx_hash
        if d < best_dist:
            best_dist, best = d, path
    return best, float(best_dist)


def scan(video: Path, slides_dir: Path | None, sample_every: float = 1.0,
         match_threshold: int = 38) -> list[SlideSegment]:
    """Recorre el video, clasifica cada frame muestreado, fusiona consecutivos
    en segmentos. Si slides_dir, hace matching PNG por cambio de slide."""
    cap = cv2.VideoCapture(str(video))
    if not cap.isOpened():
        raise RuntimeError(f"no se pudo abrir {video}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    duration = total_frames / fps if total_frames else 0.0

    index = build_slide_index(slides_dir) if slides_dir else []

    step_frames = max(1, int(round(fps * sample_every)))
    samples = []  # (t, is_slide, png, dist, crop_bbox, speaker)

    for fi in range(0, total_frames, step_frames):
        cap.set(cv2.CAP_PROP_POS_FRAMES, fi)
        ok, frame = cap.read()
        if not ok:
            continue
        t = fi / fps
        is_slide = is_screenshare_frame(frame)
        png, dist = (None, 999.0)
        if is_slide and index:
            png, dist = match_slide(frame, index)
            if dist > match_threshold:
                png = None
        # Crop bbox sólo importa en mode B (frame entero es la cámara).
        crop = detect_content_bbox(frame) if not is_slide else (0, 0, frame.shape[1], frame.shape[0])
        # OCR del label del speaker
        mode = "A" if is_slide else "B"
        raw = read_zoom_label(frame, mode)
        speaker = fuzzy_match_speaker(raw, KNOWN_SPEAKERS_DEFAULT)
        samples.append((t, is_slide, png, dist, crop, speaker))

    cap.release()

    # Smoothing PNG: si un sample no tiene PNG match pero el anterior y posterior
    # cercanos sí tienen el MISMO PNG, asignar ese PNG al sample (stickiness).
    smoothed = []
    for i, (t, is_slide, png, dist, crop, spk) in enumerate(samples):
        if is_slide and png is None:
            prev_png = next((s[2] for s in reversed(samples[:i]) if s[1] and s[2] is not None), None)
            next_png = next((s[2] for s in samples[i+1:] if s[1] and s[2] is not None), None)
            if prev_png and prev_png == next_png:
                png = prev_png
                dist = 999.0
        smoothed.append((t, is_slide, png, dist, crop, spk))
    samples = smoothed

    # Smoothing SPEAKER: carry-forward del último nombre detectado si el sample no lo tiene.
    last_speaker = ""
    smoothed2 = []
    for t, is_slide, png, dist, crop, spk in samples:
        if not spk and last_speaker:
            spk = last_speaker
        elif spk:
            last_speaker = spk
        smoothed2.append((t, is_slide, png, dist, crop, spk))
    samples = smoothed2

    # Fusionar en segmentos. Mismo modo + mismo png + crop "similar" → mismo segmento.
    def _crop_close(a, b, tol: int = 20) -> bool:
        return all(abs(a[i] - b[i]) <= tol for i in range(4))

    segs: list[SlideSegment] = []
    for t, is_slide, png, dist, crop, spk in samples:
        mode = "A" if is_slide else "B"
        png_str = str(png) if png else ""
        if (segs and segs[-1].mode == mode and segs[-1].slide_png == png_str
                and _crop_close((segs[-1].crop_x, segs[-1].crop_y, segs[-1].crop_w, segs[-1].crop_h), crop)
                and segs[-1].speaker == spk):
            segs[-1].end = t + sample_every
        else:
            segs.append(SlideSegment(
                start=t, end=t + sample_every, mode=mode,
                slide_png=png_str, slide_score=dist if png else 0.0,
                crop_x=crop[0], crop_y=crop[1], crop_w=crop[2], crop_h=crop[3],
                speaker=spk,
            ))

    # Limpiar última cola al duration real
    if segs and duration:
        segs[-1].end = min(segs[-1].end, duration)

    return segs


def write_segments(segs: list[SlideSegment], out_path: Path) -> None:
    out_path.write_text(json.dumps(
        {"segments": [asdict(s) for s in segs]},
        indent=2, ensure_ascii=False,
    ))
