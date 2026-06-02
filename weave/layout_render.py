"""Render aplicando layouts EpM dinámicos sobre un video crudo + segments.json.

Estrategia: para cada segmento, generar un MP4 con el layout aplicado.
Después concatenar. Esto evita filtergraphs gigantes que ffmpeg no maneja bien.

Layouts:
- Modo A (slide visible): fondo Invitada.png + slide PNG en placeholder grande +
  tile del speaker (cropeado del frame zoom arriba derecha) en placeholder pequeño.
- Modo B (cámara): fondo limpio + cámara grande centrada con crop dinámico (quita pillarbox).
"""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from pathlib import Path

from .slides import SlideSegment
from . import branding

import cv2
import numpy as np


def detect_content_bbox(video: Path, t_sec: float, label_crop: int = 45,
                        thresh: int = 50) -> tuple[int, int, int, int] | None:
    """Detecta el bbox de contenido (sin pillarbox negro) del avo en t_sec.

    Devuelve (x, y, w, h) recortando barras negras laterales/superiores e inferiores,
    más label_crop px extra abajo para tapar el label de Zoom. None si falla.

    thresh=50: las bandas de letterbox del avo son gris ~24-30 (no negro puro), así que
    un umbral de 30 las dejaba pasar como contenido → barra negra residual. 50 las separa.
    """
    tmp = Path(f"/tmp/_bbox_{int(t_sec*1000)}.png")
    r = subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{t_sec:.2f}", "-i", str(video),
         "-frames:v", "1", str(tmp)],
        capture_output=True,
    )
    if r.returncode != 0 or not tmp.exists():
        return None
    img = cv2.imread(str(tmp))
    tmp.unlink(missing_ok=True)
    if img is None:
        return None
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    h, w = gray.shape
    col_mean = gray.mean(axis=0)
    row_mean = gray.mean(axis=1)
    cols = np.where(col_mean > thresh)[0]
    rows = np.where(row_mean > thresh)[0]
    if len(cols) == 0 or len(rows) == 0:
        return None
    x0, x1 = int(cols[0]), int(cols[-1])
    y0, y1 = int(rows[0]), int(rows[-1])
    # Recorte extra abajo para el label de Zoom
    y1 = max(y0 + 10, y1 - label_crop)
    cw = (x1 - x0 + 1) // 2 * 2
    ch = (y1 - y0 + 1) // 2 * 2
    return (x0, y0, cw, ch)


# Coordenadas (sobre frame 1920x1080) — calibradas con SVG Invitada + visualmente con Hugo.
PLACEHOLDER_SPEAKER_X = 45
PLACEHOLDER_SPEAKER_Y = 413
PLACEHOLDER_SPEAKER_W = 452
PLACEHOLDER_SPEAKER_H = 254

PLACEHOLDER_SLIDE_X = 548
PLACEHOLDER_SLIDE_Y = 167
PLACEHOLDER_SLIDE_W = 1327
PLACEHOLDER_SLIDE_H = 746

# Modo B — área de cámara grande con margen lavanda visible alrededor.
CAM_B_X = 182
CAM_B_Y = 102
CAM_B_W = 1556
CAM_B_H = 875

# Tile del speaker en el frame zoom (arriba derecha). Asume 1362x720.
TILE_ZOOM_X = 1042
TILE_ZOOM_Y = 0
TILE_ZOOM_W = 320
TILE_ZOOM_H = 180


def _scale_fill(src_w: int, src_h: int, target_w: int, target_h: int) -> tuple[int, int, int, int]:
    """Calcula (scale_w, scale_h, crop_x, crop_y) para llenar target preservando aspect."""
    src_aspect = src_w / src_h
    target_aspect = target_w / target_h
    if src_aspect > target_aspect:
        # source más ancha → escalar por altura, crop horizontal
        scale_h = target_h
        scale_w = int(round(scale_h * src_aspect))
        crop_x = (scale_w - target_w) // 2
        crop_y = 0
    else:
        # source más alta → escalar por ancho, crop vertical
        scale_w = target_w
        scale_h = int(round(scale_w / src_aspect))
        crop_x = 0
        crop_y = (scale_h - target_h) // 2
    # pares para h264, redondeando HACIA ARRIBA: floor dejaba scale_w=1326 cuando
    # el target (PLACEHOLDER_SLIDE_W=1327) es impar → el crop posterior pedía 1327 sobre
    # 1326px y ffmpeg crasheaba (rompía mode C). Ceil-even garantiza scale >= target.
    scale_w = -(-scale_w // 2) * 2
    scale_h = -(-scale_h // 2) * 2
    return scale_w, scale_h, crop_x, crop_y


def filtergraph_for_segment(
    seg: SlideSegment,
    layout_invitada: Path,
    layout_fondo: Path,
    out_w: int = 1920,
    out_h: int = 1080,
) -> tuple[str, list[Path]]:
    """Construye el filtergraph y devuelve (filter_str, extra_inputs).

    Inputs orden: [0]=video crudo (segmento), [1]=layout, [2..]=slide_png si modo A.
    """
    if seg.mode == "A":
        # Inputs: [0] video, [1] Invitada, [2] slide_png
        slide_path = Path(seg.slide_png) if seg.slide_png else None
        extra_inputs = [layout_invitada]
        if slide_path:
            extra_inputs.append(slide_path)

        # Tile crop: para mode A usamos main video (PiP del speaker en la derecha del 1362x720).
        # avo NO sirve aquí porque cuando hay screenshare avo muestra el screenshare, no la cara.
        # Sobre-escala 1.45x + center crop para tapar pillarbox de speakers con cam portrait/cuadrado.
        tx, ty, tw, th = TILE_ZOOM_X, TILE_ZOOM_Y, TILE_ZOOM_W, TILE_ZOOM_H
        sw, sh, _scx, _scy = _scale_fill(tw, th, PLACEHOLDER_SPEAKER_W, PLACEHOLDER_SPEAKER_H)
        sw_zoom = int(sw * 1.45) // 2 * 2
        sh_zoom = int(sh * 1.45) // 2 * 2
        scx_zoom = (sw_zoom - PLACEHOLDER_SPEAKER_W) // 2
        scy_zoom = (sh_zoom - PLACEHOLDER_SPEAKER_H) // 2
        fg = (
            f"[0:v]crop={tw}:{th}:{tx}:{ty},"
            f"scale={sw_zoom}:{sh_zoom},"
            f"crop={PLACEHOLDER_SPEAKER_W}:{PLACEHOLDER_SPEAKER_H}:{scx_zoom}:{scy_zoom},"
            f"setsar=1[tileA];"
            f"[1:v]scale={out_w}:{out_h}[bgA];"
        )
        if slide_path:
            fg += (
                f"[2:v]scale={PLACEHOLDER_SLIDE_W}:{PLACEHOLDER_SLIDE_H},setsar=1[slideA];"
                f"[bgA][slideA]overlay={PLACEHOLDER_SLIDE_X}:{PLACEHOLDER_SLIDE_Y}[bg2];"
                f"[bg2][tileA]overlay={PLACEHOLDER_SPEAKER_X}:{PLACEHOLDER_SPEAKER_Y},format=yuv420p[v]"
            )
        else:
            # Sin slide match → solo tile sobre fondo Invitada (slide placeholder vacío)
            fg += f"[bgA][tileA]overlay={PLACEHOLDER_SPEAKER_X}:{PLACEHOLDER_SPEAKER_Y},format=yuv420p[v]"
        return fg, extra_inputs

    elif seg.mode == "C":
        # Mode C — hook con screenshare-as-slide + speaker-as-tile.
        extra_inputs = [layout_invitada]
        # Screenshare crop: default Karol G card; override por segmento si share_w>0.
        if getattr(seg, "share_w", 0) and getattr(seg, "share_h", 0):
            SHARE_X, SHARE_Y, SHARE_W, SHARE_H = seg.share_x, seg.share_y, seg.share_w, seg.share_h
        else:
            # Reel/clip Karol G: rectángulo del video sin el chrome blanco de Instagram/Netflix.
            SHARE_X, SHARE_Y, SHARE_W, SHARE_H = 130, 150, 760, 440
        sw_s, sh_s, scx_s, scy_s = _scale_fill(SHARE_W, SHARE_H, PLACEHOLDER_SLIDE_W, PLACEHOLDER_SLIDE_H)
        # Speaker tile = Andrea PiP face area (sin label Zoom abajo)
        cx, cy, cw, ch = seg.crop_x, seg.crop_y, seg.crop_w, seg.crop_h
        if cw == 0 or ch == 0:
            cx, cy, cw, ch = 1042, 0, 320, 180
        sw_t, sh_t, scx_t, scy_t = _scale_fill(cw, ch, PLACEHOLDER_SPEAKER_W, PLACEHOLDER_SPEAKER_H)
        fg = (
            f"[0:v]split=2[v0][v1];"
            f"[v0]crop={SHARE_W}:{SHARE_H}:{SHARE_X}:{SHARE_Y},"
            f"scale={sw_s}:{sh_s},crop={PLACEHOLDER_SLIDE_W}:{PLACEHOLDER_SLIDE_H}:{scx_s}:{scy_s},setsar=1[slideC];"
            f"[v1]crop={cw}:{ch}:{cx}:{cy},"
            f"scale={sw_t}:{sh_t},crop={PLACEHOLDER_SPEAKER_W}:{PLACEHOLDER_SPEAKER_H}:{scx_t}:{scy_t},setsar=1[tileC];"
            f"[1:v]scale={out_w}:{out_h}[bgC];"
            f"[bgC][slideC]overlay={PLACEHOLDER_SLIDE_X}:{PLACEHOLDER_SLIDE_Y}[bg2C];"
            f"[bg2C][tileC]overlay={PLACEHOLDER_SPEAKER_X}:{PLACEHOLDER_SPEAKER_Y},format=yuv420p[v]"
        )
        return fg, extra_inputs

    else:  # mode B
        # Inputs: [0] video, [1] fondo
        extra_inputs = [layout_fondo]
        # Crop dinámico antes de fill (ya viene resuelto desde render_segment para avo).
        cx, cy, cw, ch = seg.crop_x, seg.crop_y, seg.crop_w, seg.crop_h
        if cw == 0 or ch == 0:
            # fallback al frame entero (asume 1362x720)
            cx, cy, cw, ch = 0, 0, 1362, 720
        sw, sh, scx, scy = _scale_fill(cw, ch, CAM_B_W, CAM_B_H)
        fg = (
            f"[0:v]crop={cw}:{ch}:{cx}:{cy},"
            f"scale={sw}:{sh},crop={CAM_B_W}:{CAM_B_H}:{scx}:{scy},setsar=1[camB];"
            f"[1:v]scale={out_w}:{out_h}[bgB];"
            f"[bgB][camB]overlay={CAM_B_X}:{CAM_B_Y},format=yuv420p[v]"
        )
        return fg, extra_inputs


def render_segment(
    video: Path, seg: SlideSegment,
    layout_invitada: Path, layout_fondo: Path,
    out_path: Path, fps: int = 25,
    badges_dir: Path | None = None,
    video_gallery: Path | None = None,
) -> None:
    # Mode B con avo: avo muestra el speaker activo cuando no hay screenshare.
    # Mode A debe seguir usando main porque avo refleja el screenshare cuando hay slide.
    vs = getattr(seg, 'video_source', 'main')
    if vs in ('avo', 'gallery') and seg.mode == 'B' and video_gallery is not None:
        video = video_gallery
        # Detección dinámica de pillarbox: recorta barras negras + label Zoom.
        mid = (seg.start + seg.end) / 2.0
        bbox = detect_content_bbox(video, mid)
        if bbox:
            seg.crop_x, seg.crop_y, seg.crop_w, seg.crop_h = bbox

    fg, extras = filtergraph_for_segment(seg, layout_invitada, layout_fondo)

    # Badge overlay (si hay speaker)
    badge_path = None
    if seg.speaker and badges_dir:
        badge_path = badges_dir / f"{seg.speaker.replace(' ', '_')}.png"
        if not badge_path.exists():
            branding.make_badge(seg.speaker.upper(), badge_path, font_size=20, pad_x=20, pad_y=10)

    if badge_path:
        # Badge cruzando el borde inferior del área de contenido (estilo ICF Colombia).
        from PIL import Image as _Img
        bh = _Img.open(badge_path).size[1]
        if seg.mode in ("A", "C"):
            # Mode A y C ubican el tile del speaker en PLACEHOLDER_SPEAKER (45,413).
            bx = PLACEHOLDER_SPEAKER_X - 20
            by = PLACEHOLDER_SPEAKER_Y + PLACEHOLDER_SPEAKER_H - bh + 4  # tapa el label de Zoom
        else:
            bx = CAM_B_X + 10
            by = CAM_B_Y + CAM_B_H - bh + 6
        # Append badge as overlay
        extras = extras + [badge_path]
        badge_in_idx = 1 + len(extras) - 1  # último input es el badge (después de [0]=video y extras)
        # Reemplazar el último '[v]' por overlay del badge encima
        fg = fg.replace("[v]", "[vpre]") + f";[vpre][{badge_in_idx}:v]overlay={bx}:{by}[v]"

    duration = seg.end - seg.start
    cmd = [
        "ffmpeg", "-y", "-loglevel", "error",
        "-ss", f"{seg.start:.3f}", "-t", f"{duration:.3f}", "-i", str(video),
    ]
    for p in extras:
        cmd.extend(["-i", str(p)])
    cmd.extend([
        "-filter_complex", fg,
        "-map", "[v]", "-map", "0:a",
        "-r", str(fps),
        "-c:v", "libx264", "-preset", "faster", "-crf", "22",
        "-c:a", "aac", "-b:a", "192k",
        str(out_path),
    ])
    subprocess.run(cmd, check=True)


def render_all(
    video: Path, segments: list[SlideSegment],
    layout_invitada: Path, layout_fondo: Path,
    out_dir: Path, final_path: Path,
    fps: int = 25,
) -> Path:
    """Render cada segmento y concat al final."""
    out_dir.mkdir(parents=True, exist_ok=True)
    parts = []
    for i, seg in enumerate(segments):
        part = out_dir / f"seg_{i:04d}.mp4"
        render_segment(video, seg, layout_invitada, layout_fondo, part, fps=fps)
        parts.append(part)

    # concat
    concat_list = out_dir / "concat.txt"
    concat_list.write_text("\n".join(f"file '{p.resolve()}'" for p in parts))
    subprocess.run([
        "ffmpeg", "-y", "-loglevel", "error",
        "-f", "concat", "-safe", "0", "-i", str(concat_list),
        "-c", "copy", str(final_path),
    ], check=True)
    return final_path
