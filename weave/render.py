"""`weave apply-cuts` — aplica cut list al video con ffmpeg.

Estrategia para velocidad en videos largos con muchos cortes:
1. Por cada KeepSegment, hacer un trim individual con re-encode rápido
   (cada trim corre en su propio proceso ffmpeg, cortos y rápidos).
2. Concatenar todos los segmentos con el concat demuxer (stream copy).

Esto evita un filter_complex monstruoso que vuelve CPU-bound al ffmpeg
único y tarda más que la duración real del video.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path

from rich.console import Console
from rich.progress import (BarColumn, MofNCompleteColumn, Progress, SpinnerColumn,
                            TextColumn, TimeElapsedColumn)

from .cuts import Cut
from .hook import HookCandidate

console = Console()


@dataclass
class KeepSegment:
    start: float
    end: float

    @property
    def duration(self) -> float:
        return self.end - self.start


def compute_keep_segments(duration: float, cuts: list[Cut]) -> list[KeepSegment]:
    """Tramos a mantener (complemento de los cortes), filtrando muy cortos."""
    keeps: list[KeepSegment] = []
    cursor = 0.0
    for c in sorted(cuts, key=lambda x: x.start):
        if c.start > cursor:
            keeps.append(KeepSegment(cursor, c.start))
        cursor = max(cursor, c.end)
    if cursor < duration:
        keeps.append(KeepSegment(cursor, duration))
    return [k for k in keeps if k.duration >= 0.3]


def merge_adjacent(keeps: list[KeepSegment], min_gap: float = 0.5) -> list[KeepSegment]:
    """Fusiona keeps que están muy cerca (separación < min_gap) — reduce N de tramos."""
    if not keeps:
        return []
    merged = [keeps[0]]
    for k in keeps[1:]:
        if k.start - merged[-1].end < min_gap:
            merged[-1] = KeepSegment(merged[-1].start, k.end)
        else:
            merged.append(k)
    return merged


def reorder_for_hook(keeps: list[KeepSegment], hook: HookCandidate, pad: float = 0.2) -> list[KeepSegment]:
    """Extrae el hook como primer segmento."""
    hook_seg = KeepSegment(max(0.0, hook.start - pad), hook.end + pad)
    new_keeps: list[KeepSegment] = []
    for k in keeps:
        if k.end <= hook_seg.start or k.start >= hook_seg.end:
            new_keeps.append(k); continue
        if k.start < hook_seg.start:
            new_keeps.append(KeepSegment(k.start, hook_seg.start))
        if k.end > hook_seg.end:
            new_keeps.append(KeepSegment(hook_seg.end, k.end))
    new_keeps = [k for k in new_keeps if k.duration >= 0.3]
    return [hook_seg] + new_keeps


def _has_hw_encoder() -> bool:
    try:
        r = subprocess.run(["ffmpeg", "-hide_banner", "-encoders"],
                           capture_output=True, text=True, timeout=5)
        return "h264_videotoolbox" in r.stdout
    except Exception:
        return False


def _encoder_args(proxy: bool = False) -> list[str]:
    """Bitrate y codec. `proxy=True` baja a 1M y 480p para validación rápida."""
    if proxy:
        if _has_hw_encoder():
            return ["-vf", "scale=-2:480", "-c:v", "h264_videotoolbox", "-b:v", "1M",
                    "-c:a", "aac", "-b:a", "96k"]
        return ["-vf", "scale=-2:480", "-c:v", "libx264", "-preset", "ultrafast",
                "-crf", "28", "-c:a", "aac", "-b:a", "96k"]
    # Calidad final: bitrate 3M suficiente para 720p/1080p talking-head.
    if _has_hw_encoder():
        return ["-c:v", "h264_videotoolbox", "-b:v", "3M", "-c:a", "aac", "-b:a", "160k"]
    return ["-c:v", "libx264", "-preset", "fast", "-crf", "22", "-c:a", "aac", "-b:a", "160k"]


def _extract_segment(video: Path, seg: KeepSegment, out_path: Path, proxy: bool = False) -> None:
    """Extrae un solo tramo con re-encode rápido (precisión al frame)."""
    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-ss", f"{seg.start:.3f}", "-i", str(video),
        "-t", f"{seg.duration:.3f}",
        *_encoder_args(proxy=proxy),
        "-pix_fmt", "yuv420p",
        "-movflags", "+faststart",
        str(out_path),
    ]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"ffmpeg trim falló para {seg.start:.2f}-{seg.end:.2f}:\n{r.stderr}")


def _concat_segments(segment_files: list[Path], out_path: Path) -> None:
    """Concatena con el demuxer concat (stream copy, sin re-encode)."""
    list_file = out_path.parent / "_concat_list.txt"
    list_file.write_text("\n".join(f"file '{p.resolve()}'" for p in segment_files))
    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-f", "concat", "-safe", "0",
        "-i", str(list_file),
        "-c", "copy",
        "-movflags", "+faststart",
        str(out_path),
    ]
    r = subprocess.run(cmd, capture_output=True, text=True)
    list_file.unlink(missing_ok=True)
    if r.returncode != 0:
        raise RuntimeError(f"ffmpeg concat falló:\n{r.stderr}")


def _emit_progress(stage: str, current: int, total: int) -> None:
    """Línea machine-readable que el frontend Tauri parsea para la barra."""
    print(f"PROGRESS {stage} {current}/{total}", flush=True)


def render_video(video: Path, keeps: list[KeepSegment], out_path: Path,
                 parallel: int = 4, proxy: bool = False) -> None:
    """Renderiza un MP4 con todos los KeepSegments concatenados.

    `proxy=True` produce un MP4 480p de baja calidad (mucho más rápido).
    NO fusiona aquí — el llamador fusiona antes de cualquier reordenamiento.
    """
    if not keeps:
        raise ValueError("No hay tramos a mantener.")
    out_path.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="weave-render-") as tmp:
        tmp_path = Path(tmp)
        segment_files = [tmp_path / f"seg_{i:04d}.mp4" for i in range(len(keeps))]
        label = "proxy 480p" if proxy else "calidad final"

        with Progress(
            SpinnerColumn(),
            TextColumn("[bold]{task.description}"),
            BarColumn(bar_width=40),
            MofNCompleteColumn(),
            TimeElapsedColumn(),
            console=console,
        ) as pbar:
            task = pbar.add_task(f"Extrayendo {len(keeps)} tramos ({label})…", total=len(keeps))
            done = 0
            _emit_progress("extract", 0, len(keeps))
            with ThreadPoolExecutor(max_workers=parallel) as ex:
                futures = {
                    ex.submit(_extract_segment, video, seg, segment_files[i], proxy): i
                    for i, seg in enumerate(keeps)
                }
                for f in as_completed(futures):
                    f.result()
                    pbar.advance(task)
                    done += 1
                    _emit_progress("extract", done, len(keeps))

        _emit_progress("concat", 0, 1)
        with Progress(SpinnerColumn(), TextColumn("[bold]Concatenando…"),
                      TimeElapsedColumn(), console=console) as pbar:
            pbar.add_task("concat", total=None)
            _concat_segments(segment_files, out_path)
        _emit_progress("concat", 1, 1)
