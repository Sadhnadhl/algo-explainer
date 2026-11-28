"""Runs Manim on the pre-written scene (explainer/scene.py)."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from .algorithms import generate_steps
from .narration import Synth, attach_narration, kokoro_available, make_kokoro_synth
from .schema import Plan

SCENE_FILE = Path(__file__).with_name("scene.py")
QUALITY_FLAGS = {"l": "-ql", "m": "-qm", "h": "-qh"}  # 480p15, 720p30, 1080p60


class RenderError(RuntimeError):
    pass


@dataclass
class RenderResult:
    video: Path
    warnings: list[str] = field(default_factory=list)


def check_tools() -> list[str]:
    """Human-readable list of problems with the local install (empty = fine)."""
    problems = []
    if shutil.which("ffmpeg") is None:
        problems.append("ffmpeg is not installed (Manim needs it to write video).")
    try:
        import manim  # noqa: F401
    except Exception as exc:  # ImportError or a broken cairo/pango
        problems.append(f"Manim cannot be imported: {exc}")
    return problems


def render_video(
    plan: Plan,
    out_dir: Path,
    quality: str = "l",
    synth: Optional[Synth] = None,
    job_name: Optional[str] = None,
) -> RenderResult:
    """Render `plan` to an mp4 inside out_dir and return its path."""
    if quality not in QUALITY_FLAGS:
        raise RenderError(f"quality must be one of {sorted(QUALITY_FLAGS)}")
    problems = check_tools()
    if problems:
        raise RenderError(" ".join(problems))

    job_name = job_name or f"video_{uuid.uuid4().hex[:8]}"
    work = Path(out_dir) / job_name
    work.mkdir(parents=True, exist_ok=True)
    warnings: list[str] = []

    steps = generate_steps(plan)
    if plan.narrate:
        if synth is None and kokoro_available():
            try:
                synth = make_kokoro_synth()
            except Exception as exc:
                warnings.append(f"Narration skipped: Kokoro failed to start ({exc}).")
        elif synth is None:
            warnings.append("Narration skipped: Kokoro is not installed (see README step 7).")
        if synth is not None:
            steps = attach_narration(steps, work / "audio", synth)

    render_plan = {**plan.model_dump(), "steps": steps}
    plan_path = work / "render_plan.json"
    plan_path.write_text(json.dumps(render_plan, indent=2), encoding="utf-8")

    media_dir = work / "media"
    output_name = "explainer"
    cmd = [
        sys.executable, "-m", "manim", "render", QUALITY_FLAGS[quality],
        "--media_dir", str(media_dir), "--disable_caching",
        "-o", output_name, str(SCENE_FILE), "AlgorithmScene",
    ]
    env = {**os.environ, "ALGO_RENDER_PLAN": str(plan_path), "PYTHONWARNINGS": "ignore"}
    proc = subprocess.run(cmd, env=env, capture_output=True, text=True, cwd=work)
    if proc.returncode != 0:
        tail = "\n".join((proc.stderr or proc.stdout).strip().splitlines()[-15:])
        raise RenderError(f"Manim failed:\n{tail}")

    found = sorted(media_dir.rglob(f"{output_name}.mp4"))
    if not found:
        raise RenderError("Manim finished but no video file was found.")
    final = work / f"{output_name}.mp4"
    shutil.copy(found[0], final)
    return RenderResult(final, warnings)
