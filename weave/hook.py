"""`weave find-hook` — identifica candidatos a gancho del video.

Dos modos:
  - llm   (default si `claude` está disponible): semántico, identifica IDEAS COMPLETAS
  - heuristic (fallback): scoring por keywords, longitud, preguntas
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, asdict
from pathlib import Path

from . import llm
from .cuts import CutAnalysis, Cut
from .transcribe import Transcript, Segment


# ── Heurística fallback ────────────────────────────────────────────────────────

HOOK_KEYWORDS = [
    "nunca", "siempre", "secreto", "error", "verdad", "mentira", "increíble",
    "te voy a contar", "te voy a decir", "lo que nadie", "mira",
    "atención", "escucha", "imagina", "imagínate", "necesitas",
    "tienes que", "no sabías", "no sabes", "te sorprendería",
    "el problema es", "la realidad es", "la clave está",
    "déjame explicarte", "voy a", "lo más importante", "lo peor",
    "lo mejor", "el momento exacto", "todo cambió", "descubrí",
]
HOOK_RE = re.compile("|".join(re.escape(k) for k in HOOK_KEYWORDS), re.IGNORECASE)
QUESTION_RE = re.compile(r"\?", re.UNICODE)


@dataclass
class HookCandidate:
    start: float
    end: float
    text: str
    score: float
    reasons: list[str]

    def to_dict(self) -> dict:
        return asdict(self)


def _score_segment(seg: Segment, position_idx: int, total_segments: int) -> tuple[float, list[str]]:
    score = 0.0
    reasons: list[str] = []
    text = seg.text.strip()
    duration = seg.end - seg.start
    if 4 <= duration <= 15:
        score += 20; reasons.append(f"duración óptima ({duration:.1f}s)")
    elif 2 <= duration < 4 or 15 < duration <= 25:
        score += 8
    matches = HOOK_RE.findall(text)
    if matches:
        score += min(25, len(matches) * 10)
        reasons.append(f"palabras de impacto: {', '.join(set(m.lower() for m in matches))}")
    if QUESTION_RE.search(text):
        score += 18; reasons.append("pregunta directa al espectador")
    if position_idx < 3:
        score -= 15; reasons.append("muy temprano (probable intro)")
    if position_idx < total_segments * 0.33:
        score += 5
    if duration < 2:
        score -= 20
    if re.match(r"^(bueno|pues|entonces|este|eh+|em+)\b", text, re.IGNORECASE):
        score -= 10
    return max(0.0, min(100.0, score)), reasons


def find_candidates_heuristic(transcript: Transcript, top_n: int = 5) -> list[HookCandidate]:
    scored: list[HookCandidate] = []
    n = len(transcript.segments)
    for i, seg in enumerate(transcript.segments):
        score, reasons = _score_segment(seg, i, n)
        if score >= 25:
            scored.append(HookCandidate(start=seg.start, end=seg.end,
                                        text=seg.text.strip(), score=score, reasons=reasons))
    scored.sort(key=lambda c: c.score, reverse=True)
    return scored[:top_n]


# ── LLM-driven (semantic) ──────────────────────────────────────────────────────

def _kept_segments(transcript: Transcript, analysis: CutAnalysis | None) -> list[tuple[int, Segment]]:
    """Devuelve segmentos del transcript que NO caen dentro de los cortes propuestos."""
    if not analysis:
        return list(enumerate(transcript.segments))
    cut_ranges = sorted([(c.start, c.end) for c in analysis.cuts])
    kept: list[tuple[int, Segment]] = []
    for i, s in enumerate(transcript.segments):
        # Si el segmento se solapa con cualquier corte, lo saltamos
        center = (s.start + s.end) / 2
        in_cut = any(a <= center <= b for a, b in cut_ranges)
        if not in_cut:
            kept.append((i, s))
    return kept


def _build_chunks(kept: list[tuple[int, Segment]], target_seconds: float = 45.0) -> list[dict]:
    """Agrupa segmentos en chunks de ~target_seconds (ideas potencialmente completas)."""
    chunks: list[dict] = []
    cur: list[tuple[int, Segment]] = []
    cur_start = None
    for idx, seg in kept:
        if cur_start is None:
            cur_start = seg.start
        cur.append((idx, seg))
        dur = seg.end - cur_start
        if dur >= target_seconds:
            chunks.append({
                "id": len(chunks),
                "start": cur[0][1].start,
                "end": cur[-1][1].end,
                "text": " ".join(s.text.strip() for _, s in cur),
            })
            cur = []
            cur_start = None
    if cur:
        chunks.append({
            "id": len(chunks),
            "start": cur[0][1].start,
            "end": cur[-1][1].end,
            "text": " ".join(s.text.strip() for _, s in cur),
        })
    return chunks


def _llm_prompt(chunks: list[dict], top_n: int) -> str:
    chunk_lines = "\n".join(
        f"[{c['id']}] ({c['start']:.0f}s–{c['end']:.0f}s) {c['text']}"
        for c in chunks
    )
    return f"""Eres un editor de contenido educacional para YouTube. Te paso fragmentos consecutivos del transcript de un video tipo coaching/educacional (ya limpios de chatter de Zoom y muletillas). Tu tarea: identificar los {top_n} mejores GANCHOS para abrir el video.

CRITERIOS DE UN BUEN GANCHO EDUCACIONAL:
- Es una IDEA COMPLETA, no una frase suelta ni una pregunta sin desarrollo.
- Promete valor concreto: insight, reframe, anécdota poderosa, dato sorprendente, declaración contundente.
- Funciona descontextualizado — alguien que cae en el video debe entender el punto en los primeros 15-30 segundos.
- Genera curiosidad o impacto suficiente para que el espectador NO cierre el video.
- NO es una bienvenida, agradecimiento, pregunta logística ("¿me escuchan?"), ni una transición.

INSTRUCCIONES:
- Devuelve los mejores {top_n} ganchos en orden descendente de calidad.
- Cada gancho puede consolidar UNO o VARIOS chunks consecutivos (ideal: 1-3 chunks).
- Para cada uno, devuelve: el id del chunk inicial, el id del chunk final, un resumen breve de la idea (max 120 chars), y por qué funciona como gancho (max 200 chars).
- Score 0-100 según qué tan fuerte es como hook.

FRAGMENTOS:
{chunk_lines}
"""


_LLM_SCHEMA = {
    "type": "object",
    "properties": {
        "candidates": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "chunk_start": {"type": "integer"},
                    "chunk_end": {"type": "integer"},
                    "summary": {"type": "string"},
                    "why": {"type": "string"},
                    "score": {"type": "number"},
                },
                "required": ["chunk_start", "chunk_end", "summary", "why", "score"],
            },
        },
    },
    "required": ["candidates"],
}


def find_candidates_llm(
    transcript: Transcript,
    analysis: CutAnalysis | None = None,
    top_n: int = 5,
    model: str = "sonnet",
) -> list[HookCandidate] | None:
    """Usa Claude (CLI local) para identificar ganchos por idea completa.
    Returns None si Claude no disponible / falla."""
    if not llm.is_available():
        return None

    kept = _kept_segments(transcript, analysis)
    if not kept:
        return []
    chunks = _build_chunks(kept, target_seconds=45.0)
    if not chunks:
        return []

    prompt = _llm_prompt(chunks, top_n)
    res = llm.ask_json(prompt, json_schema=_LLM_SCHEMA, model=model, timeout=180)
    if not res or "candidates" not in res:
        return None

    chunk_by_id = {c["id"]: c for c in chunks}
    out: list[HookCandidate] = []
    for c in res["candidates"][:top_n]:
        cs = chunk_by_id.get(c["chunk_start"])
        ce = chunk_by_id.get(c["chunk_end"])
        if not cs or not ce:
            continue
        # Texto consolidado de chunk_start a chunk_end
        text_parts = [chunk_by_id[i]["text"] for i in range(c["chunk_start"], c["chunk_end"]+1) if i in chunk_by_id]
        out.append(HookCandidate(
            start=cs["start"],
            end=ce["end"],
            text=c["summary"] + " — " + " ".join(text_parts)[:240] + ("…" if len(" ".join(text_parts))>240 else ""),
            score=float(c.get("score", 0)),
            reasons=[c.get("why", "")],
        ))
    return out


def find_candidates(
    transcript: Transcript,
    analysis: CutAnalysis | None = None,
    top_n: int = 5,
    prefer_llm: bool = True,
) -> list[HookCandidate]:
    """Punto de entrada. Intenta LLM, cae a heurística si no funciona."""
    if prefer_llm and llm.is_available():
        result = find_candidates_llm(transcript, analysis=analysis, top_n=top_n)
        if result:
            return result
    return find_candidates_heuristic(transcript, top_n=top_n)


def write_candidates(candidates: list[HookCandidate], out_path: Path) -> None:
    out_path.write_text(json.dumps(
        [c.to_dict() for c in candidates],
        ensure_ascii=False, indent=2,
    ))
