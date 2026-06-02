"""Bridge weave→Premiere CEP.

Convierte un cuts.json (segundos) al formato que `cortes-premiere-cep`
espera: lista de rangos con TC `HH:MM:SS:FF` y FPS de secuencia.

El CEP lee este JSON desde un path fijo (default ~/Desktop/cortes_pending.json)
y aplica ripple deletes sin que Hugo edite código.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from .cuts import Cut, CutAnalysis

POINTER_FILE = Path.home() / ".weave" / "premiere_pointer.txt"


def update_pointer(json_path: Path) -> Path:
    """Escribe el path absoluto del JSON activo en un pointer que el CEP lee.

    El CEP siempre lee POINTER_FILE → ruta → JSON real. Así el JSON vive
    en la carpeta del proyecto y nada queda flotando en el Desktop.
    """
    POINTER_FILE.parent.mkdir(parents=True, exist_ok=True)
    POINTER_FILE.write_text(str(json_path.resolve()))
    return POINTER_FILE


def seconds_to_tc(seconds: float, fps: float) -> str:
    """Convierte segundos a timecode HH:MM:SS:FF (no drop-frame).

    Trunca a frame inferior, que es lo que extract() de QE espera para
    cortar limpio al inicio del frame.
    """
    if seconds < 0:
        seconds = 0.0
    total_frames = int(round(seconds * fps))
    frames = total_frames % int(round(fps))
    total_seconds = total_frames // int(round(fps))
    s = total_seconds % 60
    m = (total_seconds // 60) % 60
    h = total_seconds // 3600
    return f"{h:02d}:{m:02d}:{s:02d}:{frames:02d}"


@dataclass
class PremiereRange:
    i: str
    o: str
    reason: str = ""


def merge_close_cuts(cuts: list[Cut], min_gap_seconds: float) -> list[Cut]:
    """Fusiona cortes cuyo gap entre fin del anterior e inicio del siguiente
    sea menor que `min_gap_seconds`. Reduce drásticamente el número de
    ripple deletes en Premiere sin perder tramos significativos en medio.

    Razón categorizada como 'mixed' si combina razones distintas.
    """
    if not cuts:
        return []
    ordered = sorted(cuts, key=lambda c: c.start)
    merged: list[Cut] = [Cut(start=ordered[0].start, end=ordered[0].end,
                             reason=ordered[0].reason, detail=ordered[0].detail)]
    for c in ordered[1:]:
        last = merged[-1]
        if c.start - last.end <= min_gap_seconds:
            last.end = max(last.end, c.end)
            if c.reason != last.reason:
                last.reason = "mixed"
        else:
            merged.append(Cut(start=c.start, end=c.end, reason=c.reason, detail=c.detail))
    return merged


def build_premiere_payload(
    analysis: CutAnalysis,
    fps: float,
    video_name: str = "",
    merge_gap: float = 0.0,
) -> dict:
    cuts_for_premiere = analysis.cuts
    if merge_gap > 0:
        cuts_for_premiere = merge_close_cuts(list(analysis.cuts), merge_gap)
    ranges = []
    for c in cuts_for_premiere:
        ranges.append({
            "i": seconds_to_tc(c.start, fps),
            "o": seconds_to_tc(c.end, fps),
            "reason": c.reason,
        })
    return {
        "version": 1,
        "fps": fps,
        "video": video_name,
        "original_duration": analysis.original_duration,
        "cut_duration": analysis.cut_duration,
        "final_duration": analysis.final_duration,
        "ranges": ranges,
    }


def write_payload(payload: dict, out_path: Path) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False))
    return out_path
