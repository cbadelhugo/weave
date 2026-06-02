"""`weave transcribe` — wrapper local sobre whisper.cpp."""

from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, asdict
from pathlib import Path

from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn, TimeElapsedColumn

from . import config

console = Console()


@dataclass
class Segment:
    start: float  # seconds
    end: float
    text: str
    speaker: str | None = None  # diarization later


@dataclass
class Transcript:
    language: str
    duration: float
    segments: list[Segment]
    source_video: str

    def to_dict(self) -> dict:
        d = asdict(self)
        d["segments"] = [asdict(s) for s in self.segments]
        return d

    @classmethod
    def from_dict(cls, d: dict) -> "Transcript":
        return cls(
            language=d["language"],
            duration=d["duration"],
            segments=[Segment(**s) for s in d["segments"]],
            source_video=d["source_video"],
        )


def _extract_audio(video: Path, out_wav: Path, start: float | None, end: float | None) -> None:
    """Extrae audio mono 16kHz 16-bit del video. Whisper.cpp requiere este formato."""
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error"]
    if start is not None:
        cmd += ["-ss", str(start)]
    cmd += ["-i", str(video)]
    if end is not None:
        duration = end - (start or 0)
        cmd += ["-t", str(duration)]
    cmd += ["-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", str(out_wav)]
    subprocess.run(cmd, check=True)


def _run_whisper(wav: Path, out_base: Path, language: str, model: Path) -> None:
    """Corre whisper-cli y deja output JSON en {out_base}.json."""
    cmd = [
        str(config.WHISPER_BIN),
        "-m", str(model),
        "-f", str(wav),
        "-l", language,
        "-oj",                  # output JSON
        "-of", str(out_base),   # output file base (sin extensión)
        "--print-progress",
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"whisper-cli falló: {proc.stderr or proc.stdout}")


def _parse_whisper_json(json_path: Path, source_video: str, language: str) -> Transcript:
    """Parsea el JSON de whisper.cpp a Transcript."""
    raw = json.loads(json_path.read_text())
    segments: list[Segment] = []
    for s in raw.get("transcription", []):
        # whisper.cpp emite timestamps en formato hh:mm:ss,mmm o como offsets en ms
        offsets = s.get("offsets") or {}
        start = offsets.get("from", 0) / 1000.0
        end = offsets.get("to", 0) / 1000.0
        text = s.get("text", "").strip()
        if text:
            segments.append(Segment(start=start, end=end, text=text))
    duration = segments[-1].end if segments else 0.0
    return Transcript(
        language=raw.get("result", {}).get("language", language),
        duration=duration,
        segments=segments,
        source_video=source_video,
    )


def _write_srt(transcript: Transcript, srt_path: Path) -> None:
    def fmt(t: float) -> str:
        h = int(t // 3600); m = int((t % 3600) // 60); s = int(t % 60); ms = int((t - int(t)) * 1000)
        return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"
    lines = []
    for i, seg in enumerate(transcript.segments, 1):
        lines.append(f"{i}\n{fmt(seg.start)} --> {fmt(seg.end)}\n{seg.text}\n")
    srt_path.write_text("\n".join(lines))


def transcribe(
    video: Path,
    out_dir: Path,
    language: str = "es",
    start: float | None = None,
    end: float | None = None,
    model: Path | None = None,
) -> Transcript:
    """
    Transcribe un video con whisper.cpp local.

    Devuelve un Transcript y escribe en out_dir/:
      - transcript.json
      - transcript.srt
    """
    model = model or config.WHISPER_MODEL
    if not model.exists():
        raise FileNotFoundError(f"Modelo no encontrado: {model}. Corre `make model`.")
    if not config.WHISPER_BIN.exists():
        raise FileNotFoundError(f"whisper-cli no encontrado: {config.WHISPER_BIN}. Corre `make whisper`.")
    if not video.exists():
        raise FileNotFoundError(f"Video no encontrado: {video}")

    out_dir.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        wav = tmp_path / "audio.wav"
        whisper_base = tmp_path / "whisper-out"

        with Progress(SpinnerColumn(), TextColumn("[bold]{task.description}"), TimeElapsedColumn(), console=console) as pbar:
            t1 = pbar.add_task("Extrayendo audio…", total=None)
            _extract_audio(video, wav, start, end)
            pbar.remove_task(t1)

            t2 = pbar.add_task("Transcribiendo con Whisper (Metal)…", total=None)
            _run_whisper(wav, whisper_base, language, model)
            pbar.remove_task(t2)

        transcript = _parse_whisper_json(
            whisper_base.with_suffix(".json"),
            source_video=str(video),
            language=language,
        )

    # Si extrajimos un fragmento, sumamos el offset start a todos los timestamps
    if start:
        for s in transcript.segments:
            s.start += start
            s.end += start
        transcript.duration += start

    (out_dir / "transcript.json").write_text(json.dumps(transcript.to_dict(), ensure_ascii=False, indent=2))
    _write_srt(transcript, out_dir / "transcript.srt")

    return transcript
