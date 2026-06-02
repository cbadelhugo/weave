"""`weave analyze` / `preview` / `render` — pipeline por fases.

Diseño: separar análisis (rápido, iterativo) de render (lento, final).
Las pantallas (H3), branding y captions se aplican ENTRE análisis y render final.
"""

from __future__ import annotations

import json
from pathlib import Path

from rich.console import Console

from . import config, cuts, hook, render, report, transcribe

console = Console()


def analyze(
    video: Path,
    out_dir: Path | None = None,
    language: str = "es",
    profile: str = "aggressive",
    use_hook: bool = True,
    reuse_transcript: bool = True,
) -> dict:
    """Fase de análisis: transcribe + cortes + gancho + reporte. SIN render de MP4.

    Output: transcript.json, transcript.srt, cuts.json, hook.json, report.html
    Tiempo típico: minutos (no horas). Iterar perfiles/hooks acá es barato.
    """
    out_dir = out_dir or (config.OUTPUT / video.stem)
    out_dir.mkdir(parents=True, exist_ok=True)

    transcript_path = out_dir / "transcript.json"

    if reuse_transcript and transcript_path.exists():
        console.print(f"[cyan]→[/] Reutilizando transcripción: {transcript_path}")
        t = transcribe.Transcript.from_dict(json.loads(transcript_path.read_text()))
    else:
        console.print(f"[cyan]→[/] Transcribiendo {video.name}…")
        t = transcribe.transcribe(video=video, out_dir=out_dir, language=language)

    console.print(f"[cyan]→[/] Analizando cortes (perfil: {profile})…")
    analysis = cuts.analyze(t, profile=profile)
    cuts.write_analysis(analysis, out_dir / "cuts.json")
    console.print(f"   {len(analysis.cuts)} cortes · reduce {analysis.reduction_pct:.1f}% · "
                  f"{analysis.original_duration/60:.1f}min → {analysis.final_duration/60:.1f}min")

    chosen = None
    candidates: list[hook.HookCandidate] = []
    if use_hook:
        from . import llm
        mode = "LLM" if llm.is_available() else "heurística"
        console.print(f"[cyan]→[/] Buscando gancho ({mode})…")
        candidates = hook.find_candidates(t, analysis=analysis, top_n=5)
        hook.write_candidates(candidates, out_dir / "hook.json")
        if candidates:
            chosen = candidates[0]
            console.print(f"   gancho top: score={chosen.score:.0f} · \"{chosen.text[:80]}…\"")
        else:
            console.print(f"   [yellow]sin candidatos — el video saldría sin reordenar[/]")

    report_out = out_dir / "report.html"
    report.render(
        transcript=t, analysis=analysis, candidates=candidates,
        chosen_hook=chosen, out_path=report_out,
        video_out=out_dir / "edited.mp4",  # placeholder; render llena el archivo después
        source_video=video,
    )
    console.print(f"[cyan]→[/] Reporte: {report_out}")

    return {
        "transcript": str(transcript_path),
        "cuts": str(out_dir / "cuts.json"),
        "hook": str(out_dir / "hook.json"),
        "report": str(report_out),
    }


def render_final(
    video: Path,
    analysis_dir: Path,
    out_path: Path | None = None,
    hook_idx: int = 0,
    use_hook: bool = True,
    proxy: bool = False,
) -> Path:
    """Fase de render: aplica cuts.json + hook.json a un MP4.

    `proxy=True` produce un MP4 480p de baja calidad para validación rápida.
    """
    raw_cuts = json.loads((analysis_dir / "cuts.json").read_text())
    cuts_list = [cuts.Cut(**c) for c in raw_cuts["cuts"]]
    duration = raw_cuts["original_duration"]

    edits_path = analysis_dir / "edits.json"
    if edits_path.exists():
        try:
            edits = json.loads(edits_path.read_text())
            rejected = set(int(i) for i in edits.get("rejected", []))
            overrides = edits.get("overrides", {}) or {}
            custom = [cuts.Cut(**c) for c in edits.get("custom_cuts", [])]

            # Aplica overrides (drag de bordes en timeline) sobre cuts originales
            if overrides:
                console.print(f"[cyan]→[/] edits.json: {len(overrides)} corte(s) ajustado(s) manualmente")
                for k, v in overrides.items():
                    idx = int(k)
                    if 0 <= idx < len(cuts_list):
                        orig = cuts_list[idx]
                        cuts_list[idx] = cuts.Cut(
                            start=float(v.get("start", orig.start)),
                            end=float(v.get("end", orig.end)),
                            reason=orig.reason,
                            detail=orig.detail,
                        )

            if rejected:
                kept_count = sum(1 for i in range(len(cuts_list)) if i not in rejected)
                console.print(f"[cyan]→[/] edits.json: {len(rejected)} corte(s) ignorado(s), "
                              f"{kept_count} aplicado(s)")
                cuts_list = [c for i, c in enumerate(cuts_list) if i not in rejected]
            if custom:
                console.print(f"[cyan]→[/] edits.json: +{len(custom)} corte(s) custom")
                cuts_list = cuts_list + custom
        except Exception as e:
            console.print(f"[yellow]![/] edits.json inválido ({e}) — usando cuts.json sin modificar")

    keeps = render.compute_keep_segments(duration, cuts_list)
    keeps = render.merge_adjacent(keeps, min_gap=0.5)

    if use_hook and (analysis_dir / "hook.json").exists():
        raw_hook = json.loads((analysis_dir / "hook.json").read_text())
        if raw_hook:
            chosen = hook.HookCandidate(**raw_hook[hook_idx])
            keeps = render.reorder_for_hook(keeps, chosen)
            console.print(f"[cyan]→[/] Hook al inicio: score={chosen.score:.0f} · "
                          f"\"{chosen.text[:70]}…\"")

    out_path = out_path or (analysis_dir / ("preview.mp4" if proxy else "edited.mp4"))
    console.print(f"[cyan]→[/] Renderizando {len(keeps)} tramos "
                  f"({'proxy 480p' if proxy else 'calidad final'})…")
    render.render_video(video, keeps, out_path, proxy=proxy)
    console.print(f"[cyan]→[/] {out_path}")
    return out_path
