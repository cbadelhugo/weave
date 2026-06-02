"""Reporte HTML de una edición de Weave."""

from __future__ import annotations

import html
from pathlib import Path

from .cuts import CutAnalysis
from .hook import HookCandidate
from .transcribe import Transcript


def _fmt_time(t: float) -> str:
    h = int(t // 3600); m = int((t % 3600) // 60); s = t - (h * 3600) - (m * 60)
    if h:
        return f"{h}:{m:02d}:{s:05.2f}"
    return f"{m}:{s:05.2f}"


def _reason_label(r: str) -> str:
    return {
        "pause": "Pausa larga",
        "muletilla": "Muletilla",
        "false_start": "Arranque falso",
        "repetition": "Repetición",
        "short_utterance": "Frase corta",
        "low_density": "Baja densidad",
        "zoom_chatter": "Chatter Zoom",
        "mixed": "Mixto",
    }.get(r, r)


def render(
    transcript: Transcript,
    analysis: CutAnalysis,
    candidates: list[HookCandidate],
    chosen_hook: HookCandidate | None,
    out_path: Path,
    video_out: Path,
    source_video: Path,
) -> None:
    """Genera un reporte HTML autocontenido de la edición."""

    reason_pill_class = {
        "zoom_chatter": "lila", "pause": "", "muletilla": "warn",
        "false_start": "rose", "repetition": "danger", "low_density": "",
        "mixed": "",
    }
    cuts_rows = "\n".join(
        f'<tr><td class="mono">{_fmt_time(c.start)} → {_fmt_time(c.end)}</td>'
        f'<td><span class="mono">{c.duration:.1f}s</span></td>'
        f'<td><span class="pill {reason_pill_class.get(c.reason, "")}">{html.escape(_reason_label(c.reason))}</span></td>'
        f"<td class='detail'>{html.escape(c.detail)}</td></tr>"
        for c in analysis.cuts
    )

    if chosen_hook:
        hook_block = f"""
        <div class="hook-chosen">
          <div class="label">Gancho elegido (score {chosen_hook.score:.0f})</div>
          <p class="hook-text">"{html.escape(chosen_hook.text)}"</p>
          <div class="hook-meta">{_fmt_time(chosen_hook.start)} → {_fmt_time(chosen_hook.end)}</div>
          <ul class="reasons">{''.join(f'<li>{html.escape(r)}</li>' for r in chosen_hook.reasons)}</ul>
        </div>
        """
    else:
        hook_block = '<p class="muted">No se encontró ningún candidato con score suficiente.</p>'

    other_candidates = ""
    if len(candidates) > 1:
        rows = "\n".join(
            f"<tr><td>#{i+1}</td><td>{c.score:.0f}</td>"
            f"<td>{_fmt_time(c.start)}</td>"
            f"<td>{html.escape(c.text)}</td></tr>"
            for i, c in enumerate(candidates) if c is not chosen_hook
        )
        other_candidates = f"""
        <h2>Otros candidatos</h2>
        <table><thead><tr><th>#</th><th>Score</th><th>Tiempo</th><th>Texto</th></tr></thead>
        <tbody>{rows}</tbody></table>
        """

    video_rel = video_out.name if video_out.parent == out_path.parent else str(video_out)

    doc = f"""<!doctype html>
<html lang="es"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Weave — Edición de {html.escape(source_video.name)}</title>
<style>
  :root{{
    --bg:#0E0F12;--surface:#16181D;--elevated:#1C1F26;
    --line:#2A2D36;--line-soft:rgba(255,255,255,.06);
    --ink:#F5F6F8;--ink-2:#A4A8B5;--ink-3:#6C7080;
    --lime:#C9F84A;--lime-soft:rgba(201,248,74,.14);
    --lila:#A99DFB;--lila-soft:rgba(169,157,251,.14);
    --rose:#FF8A9E;--warn:#FFC857;--danger:#FF6B5C;
    --mono:"SF Mono",ui-monospace,Menlo,Consolas,monospace;
  }}
  *{{box-sizing:border-box}}
  body{{margin:0;background:var(--bg);color:var(--ink);
    font:15px/1.55 -apple-system,BlinkMacSystemFont,"SF Pro Display","Inter",system-ui,sans-serif;
    -webkit-font-smoothing:antialiased}}
  main{{max-width:920px;margin:0 auto;padding:56px 28px 120px}}
  .brand{{display:flex;align-items:center;gap:10px;margin-bottom:24px}}
  .mark{{width:32px;height:32px;border-radius:9px;background:var(--lime);display:grid;place-items:center;color:var(--bg);font-weight:800;letter-spacing:-.03em}}
  .brand .name{{font-weight:700;font-size:15px}}
  .tag{{display:inline-block;font-size:11px;letter-spacing:.14em;text-transform:uppercase;
    color:var(--lime);background:var(--lime-soft);padding:5px 11px;border-radius:999px;font-weight:600}}
  h1{{font-size:40px;line-height:1.1;margin:14px 0 4px;letter-spacing:-.025em;font-weight:700}}
  .sub{{color:var(--ink-2);font-size:13px;font-family:var(--mono);margin-bottom:28px}}
  h2{{margin:48px 0 18px;font-size:13px;text-transform:uppercase;letter-spacing:.14em;color:var(--ink-2);font-weight:700}}
  .stats{{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin:20px 0 8px}}
  .stat{{background:var(--surface);border:1px solid var(--line);border-radius:14px;padding:18px 20px}}
  .stat.hero{{background:var(--lime);color:var(--bg);border-color:var(--lime)}}
  .stat .v{{font-size:30px;font-weight:700;letter-spacing:-.025em;line-height:1}}
  .stat.hero .v{{color:var(--bg)}}
  .stat .k{{font-size:11px;color:var(--ink-3);text-transform:uppercase;letter-spacing:.07em;margin-top:8px;font-weight:600}}
  .stat.hero .k{{color:rgba(14,15,18,.7)}}
  table{{width:100%;border-collapse:collapse;background:var(--surface);
    border:1px solid var(--line);border-radius:14px;overflow:hidden;font-size:14px;margin:16px 0}}
  th,td{{padding:11px 16px;text-align:left;border-bottom:1px solid var(--line-soft);vertical-align:top}}
  th{{background:var(--elevated);font-weight:700;font-size:11px;text-transform:uppercase;letter-spacing:.08em;color:var(--ink-3)}}
  tr:last-child td{{border-bottom:none}}
  td.detail{{color:var(--ink-3);font-style:italic;max-width:280px}}
  .pill{{display:inline-block;padding:3px 10px;border-radius:999px;font-size:11px;
    font-weight:600;background:var(--elevated);color:var(--ink-2);letter-spacing:.02em}}
  .pill.lila{{background:var(--lila-soft);color:var(--lila)}}
  .pill.lime{{background:var(--lime-soft);color:var(--lime)}}
  .pill.rose{{background:rgba(255,138,158,.15);color:var(--rose)}}
  .pill.warn{{background:rgba(255,200,87,.15);color:var(--warn)}}
  .pill.danger{{background:rgba(255,107,92,.15);color:var(--danger)}}
  .mono{{font-family:var(--mono);font-size:12.5px;color:var(--ink-2)}}
  .hook-chosen{{background:linear-gradient(180deg,var(--lime-soft),transparent),var(--surface);
    border:1px solid rgba(201,248,74,.3);
    border-radius:16px;padding:20px 24px;margin:18px 0}}
  .hook-chosen .label{{font-size:11px;letter-spacing:.1em;text-transform:uppercase;color:var(--lime);font-weight:700}}
  .hook-text{{font-size:20px;font-weight:600;margin:10px 0;line-height:1.35;letter-spacing:-.01em}}
  .hook-meta{{font-family:var(--mono);font-size:12.5px;color:var(--ink-3);margin-bottom:8px}}
  .reasons{{margin:14px 0 0;padding-left:18px;font-size:13px;color:var(--ink-2)}}
  .reasons li{{margin:3px 0}}
  .video-link{{display:inline-flex;align-items:center;gap:8px;background:var(--lime);color:var(--bg);
    padding:11px 20px;border-radius:11px;text-decoration:none;font-weight:700;margin:6px 0 4px;font-size:14px}}
  .video-link:hover{{filter:brightness(1.08)}}
  .muted{{color:var(--ink-3)}}
  code{{font-family:var(--mono);background:var(--elevated);padding:1px 6px;border-radius:4px;font-size:.9em;color:var(--lime)}}
</style></head><body><main>
<div class="brand"><div class="mark">W</div><div class="name">Weave</div></div>

<span class="tag">Reporte de edición</span>
<h1>{html.escape(source_video.name)}</h1>
<div class="sub">{transcript.language.upper()} · {len(transcript.segments)} segmentos transcritos</div>

<a class="video-link" href="{html.escape(video_rel)}">▶ Abrir MP4 editado</a>

<h2>Resumen</h2>
<div class="stats">
  <div class="stat"><div class="v">{analysis.original_duration/60:.1f}<span style="font-size:18px"> min</span></div><div class="k">Duración original</div></div>
  <div class="stat hero"><div class="v">{analysis.final_duration/60:.1f}<span style="font-size:18px"> min</span></div><div class="k">Duración final</div></div>
  <div class="stat"><div class="v">{analysis.reduction_pct:.0f}<span style="font-size:18px">%</span></div><div class="k">Reducción</div></div>
  <div class="stat"><div class="v">{len(analysis.cuts)}</div><div class="k">Cortes aplicados</div></div>
</div>

<h2>Gancho</h2>
{hook_block}

{other_candidates}

<h2>Cortes aplicados <span class="muted" style="font-size:12px;font-weight:600">· {len(analysis.cuts)}</span></h2>
<table><thead><tr><th>Rango</th><th>Duración</th><th>Razón</th><th>Detalle</th></tr></thead>
<tbody>{cuts_rows}</tbody></table>

</main></body></html>
"""
    out_path.write_text(doc)
