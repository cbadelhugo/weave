"""Validador de cortes con LLM (Claude).

Para cada propuesta de corte, extrae contexto del transcript (~8s antes y después)
y pregunta al LLM si el corte parte una oración o idea. Filtra los que sí.
"""
from __future__ import annotations

import json
from typing import Iterator

from .cuts import Cut, CutAnalysis
from .transcribe import Transcript
from . import llm


CONTEXT_WINDOW_S = 8.0
BATCH_SIZE = 25


def _context_for_cut(transcript: Transcript, cut: Cut) -> dict:
    """Texto antes (terminando en cut.start) y después (comenzando en cut.end)."""
    before, after = [], []
    for s in transcript.segments:
        if cut.start - CONTEXT_WINDOW_S <= s.end <= cut.start + 0.05:
            before.append(s.text.strip())
        if cut.end - 0.05 <= s.start <= cut.end + CONTEXT_WINDOW_S:
            after.append(s.text.strip())
    return {
        "before": " ".join(before),
        "after": " ".join(after),
    }


def _build_prompt(items: list[dict]) -> str:
    items_str = json.dumps(items, ensure_ascii=False, indent=2)
    return (
        "Eres editor de video. Estoy cortando muletillas, pausas y partes irrelevantes "
        "de un video largo. Para cada propuesta de corte te paso el texto JUSTO antes y "
        "JUSTO después del corte. Decide si saltar de 'before' a 'after' resulta en una "
        "oración completa y coherente, o si parte una idea/oración a la mitad.\n\n"
        "Marca 'keep_cut' = true si el corte está bien (la frase suena natural sin el "
        "tramo cortado), o false si parte una idea y debería descartarse el corte.\n\n"
        "Sé pragmático: muletillas, repeticiones y zoom-chatter SÍ se pueden cortar aunque "
        "rompan un poco la cadencia. Solo marca false si saltar de before→after deja la "
        "frase incomprensible o partida en mitad de una palabra/sujeto/predicado.\n\n"
        f"Cortes a evaluar:\n{items_str}\n\n"
        "Responde SOLO JSON: {\"decisions\": [{\"idx\": 0, \"keep_cut\": true}, ...]}"
    )


def _chunks(lst: list, n: int) -> Iterator[list]:
    for i in range(0, len(lst), n):
        yield lst[i:i + n]


SCHEMA = {
    "type": "object",
    "properties": {
        "decisions": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "idx": {"type": "integer"},
                    "keep_cut": {"type": "boolean"},
                },
                "required": ["idx", "keep_cut"],
            },
        }
    },
    "required": ["decisions"],
}


def validate_cuts_llm(analysis: CutAnalysis, transcript: Transcript,
                      model: str = "sonnet", verbose: bool = True,
                      checkpoint_path: "Path | None" = None) -> CutAnalysis:
    if not llm.is_available():
        if verbose:
            print("⚠️  Claude CLI no disponible — devuelvo cuts sin validar.")
        return analysis

    cuts = list(analysis.cuts)
    items = [
        {"idx": i, **_context_for_cut(transcript, c), "reason": c.reason}
        for i, c in enumerate(cuts)
    ]

    # Checkpoint: si existe, retomamos las decisiones anteriores.
    keep_mask = [True] * len(cuts)
    done_batches: set[int] = set()
    if checkpoint_path and checkpoint_path.exists():
        try:
            ck = json.loads(checkpoint_path.read_text())
            for i_str, v in ck.get("keep_mask", {}).items():
                i = int(i_str)
                if 0 <= i < len(keep_mask):
                    keep_mask[i] = bool(v)
            done_batches = set(ck.get("done_batches", []))
            if verbose:
                print(f"↻ Reanudando desde checkpoint: {len(done_batches)} batches ya hechos")
        except Exception:
            pass

    failed_batches = 0
    total_batches = (len(items) + BATCH_SIZE - 1) // BATCH_SIZE
    for batch_n, batch in enumerate(_chunks(items, BATCH_SIZE)):
        if batch_n in done_batches:
            continue
        prompt = _build_prompt(batch)
        resp = llm.ask_json(prompt, json_schema=SCHEMA, model=model, timeout=180)
        if not resp or "decisions" not in resp:
            failed_batches += 1
            if verbose:
                print(f"  batch {batch_n+1}/{total_batches}: LLM falló, mantengo cortes")
            continue
        for d in resp["decisions"]:
            i = d.get("idx")
            if isinstance(i, int) and 0 <= i < len(keep_mask):
                keep_mask[i] = bool(d.get("keep_cut", True))
        done_batches.add(batch_n)
        # Persistir checkpoint cada batch.
        if checkpoint_path:
            checkpoint_path.write_text(json.dumps({
                "keep_mask": {str(i): v for i, v in enumerate(keep_mask)},
                "done_batches": sorted(done_batches),
            }))
        if verbose:
            kept = sum(keep_mask[batch[0]["idx"]:batch[-1]["idx"] + 1])
            print(f"  batch {batch_n+1}/{total_batches}: {kept}/{len(batch)} cortes válidos")

    new_cuts = [c for c, k in zip(cuts, keep_mask) if k]
    cut_total = sum(c.end - c.start for c in new_cuts)
    if verbose:
        rejected = len(cuts) - len(new_cuts)
        print(f"\n  Descartados por LLM: {rejected}/{len(cuts)} cortes")
        if failed_batches:
            print(f"  ⚠️  {failed_batches} batches fallaron (cortes mantenidos por defecto)")
    return CutAnalysis(
        cuts=new_cuts,
        original_duration=analysis.original_duration,
        cut_duration=cut_total,
        final_duration=analysis.original_duration - cut_total,
    )
