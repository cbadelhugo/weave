"""Weave CLI entry point."""

from __future__ import annotations

import os
import signal
import subprocess
import sys
from pathlib import Path

import click
from rich.console import Console


def _kill_children(*_args) -> None:
    """Mata todos los procesos hijos directos (ffmpeg) y termina.

    Tauri envía SIGTERM al cerrar la app. Sin este handler los ffmpegs quedan huérfanos.
    """
    try:
        subprocess.run(["pkill", "-TERM", "-P", str(os.getpid())],
                       capture_output=True, timeout=2)
    except Exception:
        pass
    sys.exit(143)


signal.signal(signal.SIGTERM, _kill_children)
signal.signal(signal.SIGINT, _kill_children)

from . import __version__, config
from . import cuts as cuts_mod
from . import doctor as doctor_mod
from . import hook as hook_mod
from . import pipeline as pipeline_mod
from . import render as render_mod
from . import to_premiere as to_premiere_mod
from . import transcribe as transcribe_mod

console = Console()


def _load_transcript(path: Path) -> transcribe_mod.Transcript:
    import json as _json
    return transcribe_mod.Transcript.from_dict(_json.loads(path.read_text()))


@click.group(help="Weave — AI-agent video editor, 100% local.")
@click.version_option(__version__, prog_name="weave")
def main() -> None:
    pass


@main.command(help="Verifica que el entorno está sano.")
def doctor() -> None:
    code = doctor_mod.render(doctor_mod.run_all())
    sys.exit(code)


@main.command(help="Transcribe un video con whisper.cpp local.")
@click.argument("video", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("--out", "out_dir", type=click.Path(path_type=Path), default=None,
              help="Directorio de salida (default: output/<nombre-video>/).")
@click.option("--lang", default="es", show_default=True, help="Código de idioma (es, en, etc.).")
@click.option("--start", type=float, default=None, help="Segundo de inicio (para fragmentos).")
@click.option("--end", type=float, default=None, help="Segundo de fin (para fragmentos).")
def transcribe(video: Path, out_dir: Path | None, lang: str, start: float | None, end: float | None) -> None:
    out_dir = out_dir or (config.OUTPUT / video.stem)
    t = transcribe_mod.transcribe(video=video, out_dir=out_dir, language=lang, start=start, end=end)
    console.print(f"\n[green]✓[/] Transcripción lista")
    console.print(f"  Idioma:    {t.language}")
    console.print(f"  Segmentos: {len(t.segments)}")
    console.print(f"  Duración:  {t.duration:.1f}s")
    console.print(f"  Output:    {out_dir}")
    console.print(f"            ├─ transcript.json")
    console.print(f"            └─ transcript.srt")


@main.command("analyze-cuts", help="Analiza un transcript y propone cortes.")
@click.argument("transcript_path", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("--out", "out_path", type=click.Path(path_type=Path), default=None,
              help="Archivo de salida (default: junto al transcript como cuts.json).")
@click.option("--profile", type=click.Choice(["conservative", "balanced", "aggressive"]),
              default="aggressive", show_default=True,
              help="Nivel de agresividad. 'aggressive' incluye detector de Zoom-chatter (default).")
def analyze_cuts(transcript_path: Path, out_path: Path | None, profile: str) -> None:
    t = _load_transcript(transcript_path)
    analysis = cuts_mod.analyze(t, profile=profile)
    out_path = out_path or (transcript_path.parent / "cuts.json")
    cuts_mod.write_analysis(analysis, out_path)
    console.print(f"\n[green]✓[/] Análisis de cortes")
    console.print(f"  Cortes propuestos: {len(analysis.cuts)}")
    console.print(f"  Duración original: {analysis.original_duration:.1f}s")
    console.print(f"  Duración cortada:  {analysis.cut_duration:.1f}s  ({analysis.reduction_pct:.1f}% del total)")
    console.print(f"  Duración final:    {analysis.final_duration:.1f}s")
    console.print(f"  Output:            {out_path}")
    # breakdown por razón
    by_reason: dict[str, int] = {}
    for c in analysis.cuts:
        by_reason[c.reason] = by_reason.get(c.reason, 0) + 1
    if by_reason:
        console.print("  Por razón: " + ", ".join(f"{k}={v}" for k, v in sorted(by_reason.items())))


@main.command("find-hook", help="Identifica los N mejores candidatos a gancho (LLM si disponible).")
@click.argument("transcript_path", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("--cuts-path", type=click.Path(exists=True, dir_okay=False, path_type=Path), default=None,
              help="cuts.json — si se pasa, el LLM ignora segmentos cortados antes de elegir gancho.")
@click.option("--out", "out_path", type=click.Path(path_type=Path), default=None,
              help="Archivo de salida (default: hook.json junto al transcript).")
@click.option("--top", "top_n", type=int, default=5, show_default=True, help="Cantidad de candidatos.")
@click.option("--no-llm", is_flag=True, help="Forzar heurística sin LLM.")
def find_hook(transcript_path: Path, cuts_path: Path | None, out_path: Path | None, top_n: int, no_llm: bool) -> None:
    import json as _json
    t = _load_transcript(transcript_path)
    analysis = None
    if cuts_path:
        raw = _json.loads(cuts_path.read_text())
        analysis = cuts_mod.CutAnalysis(
            cuts=[cuts_mod.Cut(**c) for c in raw["cuts"]],
            original_duration=raw["original_duration"],
            cut_duration=raw["cut_duration"],
            final_duration=raw["final_duration"],
        )
    candidates = hook_mod.find_candidates(t, analysis=analysis, top_n=top_n, prefer_llm=not no_llm)
    out_path = out_path or (transcript_path.parent / "hook.json")
    hook_mod.write_candidates(candidates, out_path)
    console.print(f"\n[green]✓[/] {len(candidates)} candidato(s) a gancho")
    for i, c in enumerate(candidates, 1):
        console.print(f"\n  [bold]#{i}[/] score={c.score:.0f}  [{c.start:.1f}s → {c.end:.1f}s]")
        console.print(f"      [italic]\"{c.text}\"[/]")
        for r in c.reasons:
            console.print(f"      · {r}")
    console.print(f"\n  Output: {out_path}")


@main.command("apply-cuts", help="Aplica un cuts.json (y opcional hook) a un video y renderiza MP4.")
@click.argument("video", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.argument("cuts_path", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("--hook-path", type=click.Path(exists=True, dir_okay=False, path_type=Path), default=None,
              help="hook.json. Si se pasa, mueve el primer candidato al inicio.")
@click.option("--hook-idx", type=int, default=0, show_default=True,
              help="Índice del candidato de hook a usar (0 = el mejor).")
@click.option("--out", "out_path", type=click.Path(path_type=Path), default=None,
              help="MP4 de salida (default: edited.mp4 junto al cuts.json).")
def apply_cuts(video: Path, cuts_path: Path, hook_path: Path | None, hook_idx: int, out_path: Path | None) -> None:
    import json as _json
    raw = _json.loads(cuts_path.read_text())
    cuts_list = [cuts_mod.Cut(**c) for c in raw["cuts"]]
    duration = raw["original_duration"]

    keeps = render_mod.compute_keep_segments(duration, cuts_list)
    keeps = render_mod.merge_adjacent(keeps, min_gap=0.5)

    if hook_path:
        hook_raw = _json.loads(hook_path.read_text())
        if hook_raw:
            hook = hook_mod.HookCandidate(**hook_raw[hook_idx])
            keeps = render_mod.reorder_for_hook(keeps, hook)
            console.print(f"[cyan]→[/] Gancho al inicio: \"{hook.text[:70]}…\" (score={hook.score:.0f})")
        else:
            console.print("[yellow]![/] hook.json vacío — sin reordenar")

    out_path = out_path or (cuts_path.parent / "edited.mp4")
    render_mod.render_video(video, keeps, out_path)

    total_kept = sum(k.duration for k in keeps)
    console.print(f"\n[green]✓[/] Video renderizado")
    console.print(f"  Tramos mantenidos: {len(keeps)}")
    console.print(f"  Duración final:    {total_kept:.1f}s ({total_kept/60:.1f} min)")
    console.print(f"  Output:            {out_path}")


@main.command("analyze", help="Análisis completo (transcribe + cuts + hook + reporte) SIN render.")
@click.argument("video", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("--out", "out_dir", type=click.Path(path_type=Path), default=None)
@click.option("--lang", default="es", show_default=True)
@click.option("--profile", type=click.Choice(["conservative", "balanced", "aggressive"]),
              default="aggressive", show_default=True)
@click.option("--no-hook", is_flag=True)
@click.option("--retranscribe", is_flag=True)
def analyze(video: Path, out_dir: Path | None, lang: str, profile: str, no_hook: bool, retranscribe: bool) -> None:
    result = pipeline_mod.analyze(
        video=video, out_dir=out_dir, language=lang, profile=profile,
        use_hook=not no_hook, reuse_transcript=not retranscribe,
    )
    console.print(f"\n[green]✓ Análisis listo (sin render).[/]")
    for k, v in result.items():
        console.print(f"  {k:<11} {v}")
    d = result["report"].rsplit("/", 1)[0]
    console.print(f"\n  Render proxy: [bold]weave preview <video> --analysis-dir {d}[/]")
    console.print(f"  Render final: [bold]weave render  <video> --analysis-dir {d}[/]")


@main.command("preview", help="Render proxy 480p para validación rápida.")
@click.argument("video", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("--analysis-dir", type=click.Path(exists=True, file_okay=False, path_type=Path), required=True)
@click.option("--hook-idx", type=int, default=0, show_default=True)
@click.option("--no-hook", is_flag=True)
def preview(video: Path, analysis_dir: Path, hook_idx: int, no_hook: bool) -> None:
    out = pipeline_mod.render_final(
        video=video, analysis_dir=analysis_dir,
        hook_idx=hook_idx, use_hook=not no_hook, proxy=True,
    )
    console.print(f"\n[green]✓ Preview proxy listo[/] → {out}")


@main.command("render", help="Render MP4 final (calidad alta).")
@click.argument("video", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("--analysis-dir", type=click.Path(exists=True, file_okay=False, path_type=Path), required=True)
@click.option("--out", "out_path", type=click.Path(path_type=Path), default=None)
@click.option("--hook-idx", type=int, default=0, show_default=True)
@click.option("--no-hook", is_flag=True)
def render_cmd(video: Path, analysis_dir: Path, out_path: Path | None, hook_idx: int, no_hook: bool) -> None:
    out = pipeline_mod.render_final(
        video=video, analysis_dir=analysis_dir, out_path=out_path,
        hook_idx=hook_idx, use_hook=not no_hook, proxy=False,
    )
    console.print(f"\n[green]✓ Render final listo[/] → {out}")


@main.command("to-premiere", help="Convierte un cuts.json a JSON para el panel CEP de Premiere.")
@click.argument("cuts_path", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("--fps", type=float, default=25.0, show_default=True,
              help="FPS de la secuencia Premiere. CRÍTICO: tiene que coincidir o los TC se desfasan.")
@click.option("--out", "out_path", type=click.Path(path_type=Path), default=None,
              help="JSON de salida. Default: cortes_pending.json junto al cuts.json (en la carpeta del proyecto).")
@click.option("--video-name", default="", help="Nombre del video (informativo, va al JSON).")
@click.option("--merge-gap", type=float, default=0.4, show_default=True,
              help="Fusiona cortes con gap menor a N segundos. Reduce ripple deletes en Premiere.")
def to_premiere(cuts_path: Path, fps: float, out_path: Path | None, video_name: str, merge_gap: float) -> None:
    import json as _json
    raw = _json.loads(cuts_path.read_text())
    analysis = cuts_mod.CutAnalysis(
        cuts=[cuts_mod.Cut(**c) for c in raw["cuts"]],
        original_duration=raw["original_duration"],
        cut_duration=raw["cut_duration"],
        final_duration=raw["final_duration"],
    )
    payload = to_premiere_mod.build_premiere_payload(
        analysis, fps=fps, video_name=video_name, merge_gap=merge_gap,
    )
    out_path = out_path or (cuts_path.parent / "cortes_pending.json")
    to_premiere_mod.write_payload(payload, Path(out_path))
    pointer = to_premiere_mod.update_pointer(Path(out_path))
    console.print(f"\n[green]✓[/] Bridge a Premiere listo")
    console.print(f"  Rangos:          {len(payload['ranges'])}  (merge_gap={merge_gap}s · originales={len(analysis.cuts)})")
    console.print(f"  FPS asumido:     {fps}")
    console.print(f"  Duración final:  {payload['final_duration']:.1f}s")
    console.print(f"  JSON:            {out_path}")
    console.print(f"  Pointer:         {pointer}")
    console.print(f"\n  En Premiere: Ventana → Extensiones → Cortes Weave → Premiere → Ejecutar")


if __name__ == "__main__":
    main()
