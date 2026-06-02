"""`weave doctor` — verifica que el entorno está sano."""

from __future__ import annotations

import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from rich.console import Console
from rich.table import Table

from . import config

console = Console()


@dataclass
class Check:
    name: str
    ok: bool
    detail: str
    fix: str = ""


def _run(cmd: list[str]) -> tuple[bool, str]:
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
        return r.returncode == 0, (r.stdout or r.stderr).strip().splitlines()[0] if (r.stdout or r.stderr) else ""
    except Exception as e:
        return False, str(e)


def check_python() -> Check:
    v = sys.version_info
    ok = v >= (3, 11)
    return Check("Python ≥ 3.11", ok, f"{v.major}.{v.minor}.{v.micro}", "brew install python@3.13")


def check_ffmpeg() -> Check:
    path = shutil.which("ffmpeg")
    if not path:
        return Check("ffmpeg", False, "no encontrado", "brew install ffmpeg")
    ok, line = _run(["ffmpeg", "-version"])
    return Check("ffmpeg", ok, line[:80], "brew install ffmpeg")


def check_arch() -> Check:
    ok, line = _run(["uname", "-m"])
    is_arm = line.strip() == "arm64"
    return Check("Apple Silicon (arm64)", is_arm, line, "Weave asume M-series")


def check_whisper_bin() -> Check:
    p: Path = config.WHISPER_BIN
    ok = p.exists() and p.is_file()
    return Check(
        "whisper.cpp compilado",
        ok,
        str(p) if ok else "no compilado",
        "make whisper",
    )


def check_whisper_model() -> Check:
    p: Path = config.WHISPER_MODEL
    ok = p.exists() and p.stat().st_size > 100_000_000
    size = f"{p.stat().st_size / 1e9:.2f} GB" if p.exists() else "—"
    return Check(
        f"modelo {p.name}",
        ok,
        size,
        "make model",
    )


def check_dirs() -> Check:
    needed = [config.TEMPLATES, config.OUTPUT, config.MODELS, config.VENDOR]
    missing = [d.name for d in needed if not d.exists()]
    ok = not missing
    return Check(
        "carpetas del proyecto",
        ok,
        "todas presentes" if ok else f"faltan: {', '.join(missing)}",
        "se crean automáticamente al correr el setup",
    )


def run_all() -> list[Check]:
    return [
        check_python(),
        check_arch(),
        check_ffmpeg(),
        check_dirs(),
        check_whisper_bin(),
        check_whisper_model(),
    ]


def render(checks: list[Check]) -> int:
    table = Table(title="Weave Doctor", show_lines=False, header_style="bold")
    table.add_column("Estado", width=4)
    table.add_column("Check")
    table.add_column("Detalle", style="dim")
    table.add_column("Fix sugerido", style="yellow")

    failed = 0
    for c in checks:
        mark = "[green]✓[/]" if c.ok else "[red]✗[/]"
        table.add_row(mark, c.name, c.detail, "" if c.ok else c.fix)
        if not c.ok:
            failed += 1

    console.print(table)
    if failed:
        console.print(f"\n[red]✗ {failed} check(s) fallaron.[/] Revisa los fixes sugeridos arriba.\n")
        return 1
    console.print("\n[green]✓ Todo verde. Listo para arrancar Hito 1.[/]\n")
    return 0
