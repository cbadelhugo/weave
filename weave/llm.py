"""Bridge a Claude (CLI local) — usado para decisiones semánticas como hook detection.

Usa el binario `claude` (Claude Code) que Hugo ya tiene instalado. Sin API key extra,
sin SDK Python. Opcional: si no hay `claude` en PATH, el módulo retorna None y el
caller hace fallback a heurística.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from typing import Any


def is_available() -> bool:
    return shutil.which("claude") is not None


def ask_json(prompt: str, json_schema: dict | None = None,
             model: str = "sonnet", timeout: int = 120) -> dict | None:
    """Llama al CLI claude con --print y devuelve la respuesta parseada como JSON.

    Args:
        prompt: el prompt del usuario.
        json_schema: si se pasa, el CLI valida estructura de salida.
        model: alias del modelo (sonnet, opus, haiku) o ID completo.
        timeout: segundos antes de abortar.

    Returns dict o None si falla (timeout, no instalado, error de parseo).
    """
    if not is_available():
        return None

    # NOTA: no usar --bare — exige ANTHROPIC_API_KEY. Sin él se usa el login OAuth.
    cmd = [
        "claude", "-p", prompt,
        "--model", model,
        "--output-format", "json",
        "--tools", "",  # sin herramientas, solo respuesta
        "--setting-sources", "user",  # user settings only, avoid project-specific hooks�
    ]
    if json_schema is not None:
        cmd += ["--json-schema", json.dumps(json_schema)]

    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return None
    if proc.returncode != 0:
        return None

    # claude --output-format json devuelve un wrapper.
    # Con --json-schema, la respuesta validada va en `structured_output`.
    # Sin schema, va en `result` (texto plano).
    try:
        outer = json.loads(proc.stdout)
    except json.JSONDecodeError:
        return None
    if not isinstance(outer, dict):
        return None

    if json_schema is not None:
        so = outer.get("structured_output")
        if so:
            return so
        # Fallback: a veces viene en `result` como string JSON
        result = outer.get("result")
        if result:
            try:
                return json.loads(result) if isinstance(result, str) else result
            except json.JSONDecodeError:
                return None
        return None

    result = outer.get("result")
    return {"text": result} if result else None
