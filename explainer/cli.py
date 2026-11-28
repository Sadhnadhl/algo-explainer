"""Command-line entry point. Good for testing Manim before you start the web app.

    python -m explainer.cli "bubble sort 5 2 8 1"
    python -m explainer.cli --json my_plan.json --quality m
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import config
from .planner import make_gemini_llm, plan_from_prompt, rule_based_plan
from .render import RenderError, render_video
from .schema import validate_plan_text


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Turn a request or a JSON plan into an animated video.")
    ap.add_argument("request", nargs="?", help='e.g. "bubble sort 5 2 8 1"')
    ap.add_argument("--json", type=Path, help="path to a hand-written plan JSON file")
    ap.add_argument("--quality", choices=["l", "m", "h"], default="l", help="l=480p (fast), m=720p, h=1080p")
    ap.add_argument("--narrate", action="store_true", help="add Kokoro narration (if installed)")
    ap.add_argument("--out", type=Path, default=config.OUTPUT_DIR)
    args = ap.parse_args(argv)

    if args.json:
        plan, errors = validate_plan_text(args.json.read_text(encoding="utf-8"))
    elif args.request:
        if config.GEMINI_API_KEY:
            result = plan_from_prompt(args.request, make_gemini_llm(config.GEMINI_API_KEY, config.GEMINI_MODEL))
            plan, errors = result.plan, result.errors
            print(f"Gemini plan ready after {result.attempts} attempt(s).")
        else:
            print("No GEMINI_API_KEY set - using the simple offline parser.")
            plan, errors = rule_based_plan(args.request)
    else:
        ap.error("give a request or --json")

    if plan is None:
        print("Plan is not valid:", *[f"  - {e}" for e in errors], sep="\n")
        return 2
    if args.narrate:
        plan = plan.model_copy(update={"narrate": True})

    print("Plan:", plan.model_dump_json())
    try:
        result = render_video(plan, args.out, quality=args.quality)
    except RenderError as exc:
        print(exc)
        return 1
    for w in result.warnings:
        print("Warning:", w)
    print("Video written to", result.video)
    return 0


if __name__ == "__main__":
    sys.exit(main())
