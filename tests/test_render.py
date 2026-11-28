"""Real Manim render. Slower (a few seconds each); skipped if Manim/ffmpeg are missing."""
import json
import shutil
import subprocess

import pytest

from explainer.render import check_tools, render_video
from explainer.schema import Plan

pytestmark = pytest.mark.skipif(bool(check_tools()), reason="Manim or ffmpeg not installed")


def duration(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                         capture_output=True, text=True).stdout
    return float(out)


@pytest.mark.parametrize("plan", [
    Plan(algorithm="bubble_sort", array=[5, 2, 8, 1]),
    Plan(algorithm="selection_sort", array=[3, 3, 1], order="descending", speed="fast"),
    Plan(algorithm="insertion_sort", array=[9, 1, 5, 2]),
    Plan(algorithm="binary_search", array=[1, 3, 5, 7, 9], target=4),
])
def test_each_algorithm_renders_a_video(plan, tmp_path):
    result = render_video(plan, tmp_path)
    assert result.video.exists() and duration(result.video) > 3


def test_narration_audio_is_mixed_in_and_stretches_the_video(tmp_path):
    """Uses a fake voice (a silent WAV of fixed length) so no Kokoro install is needed."""
    import numpy as np
    import soundfile as sf

    def fake_synth(text, path):
        sf.write(str(path), np.zeros(24000 * 2, dtype="float32"), 24000)  # 2 s per line
        return 2.0

    plan = Plan(algorithm="bubble_sort", array=[2, 1], narrate=True, speed="fast")
    silent = render_video(plan.model_copy(update={"narrate": False}), tmp_path, job_name="a")
    spoken = render_video(plan, tmp_path, synth=fake_synth, job_name="b")
    streams = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type", "-of", "csv=p=0",
                              str(spoken.video)], capture_output=True, text=True).stdout
    assert "audio" in streams
    assert duration(spoken.video) > duration(silent.video) + 3  # waited for each 2 s clip


def test_missing_kokoro_is_a_warning_not_a_crash(tmp_path, monkeypatch):
    monkeypatch.setattr("explainer.render.kokoro_available", lambda: False)
    plan = Plan(algorithm="bubble_sort", array=[2, 1], narrate=True, speed="fast")
    result = render_video(plan, tmp_path)
    assert result.video.exists() and any("Kokoro" in w for w in result.warnings)
