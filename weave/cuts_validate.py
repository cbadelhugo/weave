"""Validador semántico de cortes.

Whisper segmenta el audio en frases cortas (segments con start/end). Un corte
"sano" debe alinearse a los bordes entre segments (entre frases), NUNCA caer
dentro de un segment (eso parte una idea a la mitad).

Estrategias:
  - SNAP: si el corte está cerca de una frontera (±tolerance), ajustarlo a la frontera.
  - SHRINK: si el corte cae dentro de un segment, recortar el corte para que solo
    cubra los segments enteros que caen dentro de él (puede quedar vacío → descartar).
"""
from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

from .cuts import Cut, CutAnalysis
from .transcribe import Transcript


def _segment_boundaries(transcript: Transcript) -> list[tuple[float, float]]:
    """Devuelve la lista de (start, end) de cada segment del transcript, ordenada."""
    return sorted([(s.start, s.end) for s in transcript.segments], key=lambda x: x[0])


def validate_cut(cut: Cut, boundaries: list[tuple[float, float]], snap_tol: float = 0.3
                 ) -> Cut | None:
    """Recorta un cut para que NO caiga dentro de ningún segment del transcript.

    - Si cut.start cae dentro de un segment, lo mueve al segment.end (snap forward).
    - Si cut.end cae dentro de un segment, lo mueve al segment.start (snap backward).
    - Si después el cut tiene duración < 50ms, lo descarta (devuelve None).
    """
    s, e = cut.start, cut.end
    for bs, be in boundaries:
        if be <= s:
            continue
        if bs >= e:
            break
        # Hay overlap entre cut y el segment [bs, be]
        if bs < s < be:
            # cut empieza adentro del segment → mover start al final del segment
            s = be
        if bs < e < be:
            # cut termina adentro del segment → mover end al inicio del segment
            e = bs
    if e - s < 0.05:
        return None
    return Cut(start=s, end=e, reason=cut.reason + "+validated", detail=cut.detail)


def validate_cuts(analysis: CutAnalysis, transcript: Transcript) -> CutAnalysis:
    boundaries = _segment_boundaries(transcript)
    new_cuts: list[Cut] = []
    for c in analysis.cuts:
        vc = validate_cut(c, boundaries)
        if vc is not None:
            new_cuts.append(vc)
    cut_total = sum(c.end - c.start for c in new_cuts)
    return CutAnalysis(
        cuts=new_cuts,
        original_duration=analysis.original_duration,
        cut_duration=cut_total,
        final_duration=analysis.original_duration - cut_total,
    )
