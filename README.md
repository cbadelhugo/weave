# Weave

**A local-first, AI-agent video editor for macOS.**

Weave turns a raw 2-hour recording (e.g. a Zoom talk) into a finished, branded video — automatically. Instead of cutting by hand in Premiere, an agent transcribes the recording, removes the dead weight, finds the strongest narrative opening, and renders a clean cut that a human only has to review and approve.

I built it to take ~6 hours of repetitive manual editing per video down to minutes. It is in production use, producing multiple finished videos a week.

> **Scope note:** this repository is the **core engine** (Python pipeline + Tauri/React UI). Client recordings, brand templates, and per-project batch scripts are intentionally excluded.

---

## What it does

1. **Transcribe** locally with Whisper (`whisper.cpp`, Metal-accelerated) — no cloud, no upload.
2. **Detect cuts** with refined heuristics: long pauses, filler words, false starts, repeated lines, and live-call chatter — across three aggressiveness profiles.
3. **Find the hook** — group the transcript into chunks and use an LLM (Claude) to score the strongest opening moment, with a heuristic fallback when offline. Reorder the edit to lead with it.
4. **Render** the final cut with FFmpeg — concurrent per-segment trimming + stream-copy concat, with hardware encoding. Exports an MP4 or a Premiere-bridge JSON for fine retouching.

Every decision is **auditable and reversible**: cuts are stored as data, can be rejected or edited in the UI, and never destructively applied.

## The interesting engineering

- **Hybrid LLM + heuristic design.** The hook finder and cut detector each have a deterministic heuristic core with the LLM as an *enhancement*, not a crutch — so the tool still works fully offline, and every decision is traceable to a reason.
- **Concurrent render pipeline (`weave/render.py`).** Rather than one monster FFmpeg `filter_complex`, each kept segment is trimmed in its own process and concatenated with stream-copy — measurably faster, and it sidesteps loop-boundary freezes. Hardware encoder auto-detection (`h264_videotoolbox` / `libx264`).
- **Local speech stack.** `whisper.cpp` transcription + forced alignment, with VAD-aware re-alignment for long instrumental/silent gaps.
- **Clean separation of concerns.** `transcribe → cuts → hook → render` are independent stages, so you can iterate on cut profiles without re-rendering, and the whole thing is driven from a Click CLI before any UI is involved.

## Stack

| Layer | Tech |
|---|---|
| Core | Python 3.12 · Click · Pydantic · Rich |
| Speech | `whisper.cpp` (Metal) · forced alignment |
| Vision | MediaPipe · OpenCV (speaker-tile detection) |
| Render | FFmpeg (concurrent trim + concat, HW encode) |
| LLM | Claude (hook detection, with heuristic fallback) |
| UI | Tauri 2 · React 19 · TypeScript |

## Architecture

```
weave/ (Python package, Click CLI)
  transcribe.py   → whisper.cpp (local)
  cuts.py         → heuristic cut detection (3 profiles)
  hook.py         → LLM + heuristic narrative-hook scoring
  render.py       → concurrent FFmpeg trim + concat + HW encode
  pipeline.py     → analyze · preview · render orchestration
  to_premiere.py  → JSON bridge for an Adobe Premiere panel
ui/ (Tauri + React)
  timeline · transcript panel · agent panel · preview
```

## Running it

```bash
make setup        # create venv, install deps
weave doctor      # verify ffmpeg / whisper / environment
weave analyze <video>     # transcribe + detect cuts + find hook
weave render <project>    # produce the final MP4
```

---

*Built by [Hugo Martín Badel](https://github.com/cbadelhugo) — AI-assisted development, end-to-end. Weave runs a real, ongoing content workflow.*
