"""Rutas y configuración compartida del proyecto."""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VENDOR = ROOT / "vendor"
MODELS = ROOT / "models"
TEMPLATES = ROOT / "templates"
OUTPUT = ROOT / "output"

WHISPER_BIN = VENDOR / "whisper.cpp" / "build" / "bin" / "whisper-cli"
WHISPER_MODEL = MODELS / "ggml-large-v3-turbo.bin"
