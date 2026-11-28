"""Optional English narration with Kokoro (open-weights text-to-speech).

Kokoro is optional. If it is not installed, rendering still works, just silently.
Setup: see README (needs the system package espeak-ng and Python 3.10-3.12).
"""
from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Callable

SAMPLE_RATE = 24000
Synth = Callable[[str, Path], float]  # (text, wav_path) -> duration in seconds


def kokoro_available() -> bool:
    return importlib.util.find_spec("kokoro") is not None and importlib.util.find_spec("soundfile") is not None


def make_kokoro_synth(voice: str = "af_heart") -> Synth:
    """Load Kokoro once and return a function that writes a WAV and returns its length."""
    import numpy as np
    import soundfile as sf
    from kokoro import KPipeline

    pipeline = KPipeline(lang_code="a")  # "a" = American English

    def synth(text: str, path: Path) -> float:
        chunks = []
        for _graphemes, _phonemes, audio in pipeline(text, voice=voice):
            chunks.append(np.asarray(audio, dtype="float32"))
        if not chunks:
            raise RuntimeError(f"Kokoro produced no audio for: {text!r}")
        samples = np.concatenate(chunks)
        sf.write(str(path), samples, SAMPLE_RATE)
        return len(samples) / SAMPLE_RATE

    return synth


def attach_narration(steps: list[dict], workdir: Path, synth: Synth) -> list[dict]:
    """Add "audio" (wav path) and "audio_seconds" to every step with caption text.
    The animation waits for each clip to finish, so voice and picture stay in sync."""
    workdir.mkdir(parents=True, exist_ok=True)
    out = []
    for index, step in enumerate(steps):
        step = dict(step)
        text = step.get("text", "").strip()
        if text:
            wav = workdir / f"step_{index:03d}.wav"
            step["audio_seconds"] = float(synth(text, wav))
            step["audio"] = str(wav)
        out.append(step)
    return out
