"""Web app.  Run:  python app.py   then open http://127.0.0.1:5000

Endpoints
  POST /api/plan      {"prompt": "..."}                 -> AI (or offline parser) makes + checks a plan
  POST /api/validate  {"plan": {...} | "text": "..."}   -> check hand-written JSON
  POST /api/repair    {"text": "...", "request": "..."} -> ask the AI to fix broken JSON
  POST /api/render    {"plan": {...}, "quality": "l"}   -> start a render job
  GET  /api/jobs/<id>                                   -> job status (+ video URL when done)
"""
from __future__ import annotations

import threading
import uuid
from typing import Callable, Optional

from flask import Flask, jsonify, render_template, request, send_from_directory

from explainer import config
from explainer.algorithms import generate_steps
from explainer.narration import kokoro_available
from explainer.planner import (
    LLM, make_gemini_llm, plan_from_prompt, repair_plan_text, rule_based_plan,
)
from explainer.render import RenderError, check_tools, render_video
from explainer.schema import validate_plan_obj, validate_plan_text


def create_app(llm: Optional[LLM] = None, renderer: Callable = render_video) -> Flask:
    """`llm` and `renderer` can be replaced in tests."""
    app = Flask(__name__)
    jobs: dict[str, dict] = {}
    render_lock = threading.Lock()  # one Manim render at a time keeps the CPU sane
    state = {"llm": llm}

    def get_llm() -> Optional[LLM]:
        if state["llm"] is None and config.GEMINI_API_KEY:
            state["llm"] = make_gemini_llm(config.GEMINI_API_KEY, config.GEMINI_MODEL)
        return state["llm"]

    def body() -> dict:
        data = request.get_json(silent=True)
        return data if isinstance(data, dict) else {}

    # ------------------------------------------------------------------ pages
    @app.get("/")
    def index():
        return render_template(
            "index.html",
            has_ai=bool(get_llm()),
            has_kokoro=kokoro_available(),
            problems=check_tools(),
        )

    # -------------------------------------------------------------------- API
    @app.post("/api/plan")
    def api_plan():
        prompt = str(body().get("prompt", "")).strip()
        if not prompt:
            return jsonify(ok=False, errors=["Type a request first, e.g. 'bubble sort 5 2 8 1'."]), 400
        if len(prompt) > 500:
            return jsonify(ok=False, errors=["Request is too long (max 500 characters)."]), 400
        model = get_llm()
        if model is None:
            plan, errors = rule_based_plan(prompt)
            return jsonify(ok=plan is not None, source="offline-parser", attempts=1, errors=errors,
                           plan=plan.model_dump() if plan else None)
        try:
            result = plan_from_prompt(prompt, model)
        except Exception as exc:  # network error, bad key, unknown model, quota ...
            return jsonify(ok=False, errors=[f"The AI service failed: {exc}"]), 502
        return jsonify(ok=result.ok, source="gemini", attempts=result.attempts, errors=result.errors,
                       plan=result.plan.model_dump() if result.plan else None,
                       raw=result.last_raw, log=result.log)

    @app.post("/api/validate")
    def api_validate():
        data = body()
        if "text" in data:
            plan, errors = validate_plan_text(str(data["text"]))
        else:
            plan, errors = validate_plan_obj(data.get("plan"))
        if plan is None:
            return jsonify(ok=False, errors=errors)
        return jsonify(ok=True, errors=[], plan=plan.model_dump(), steps=len(generate_steps(plan)))

    @app.post("/api/repair")
    def api_repair():
        data = body()
        text = str(data.get("text", ""))
        plan, errors = validate_plan_text(text)
        if plan is not None:
            return jsonify(ok=True, attempts=0, errors=[], plan=plan.model_dump())
        model = get_llm()
        if model is None:
            return jsonify(ok=False, errors=errors + ["(No Gemini API key set, so automatic repair is unavailable.)"])
        try:
            result = repair_plan_text(str(data.get("request", "")), text, errors, model)
        except Exception as exc:
            return jsonify(ok=False, errors=[f"The AI service failed: {exc}"]), 502
        return jsonify(ok=result.ok, attempts=result.attempts, errors=result.errors,
                       plan=result.plan.model_dump() if result.plan else None)

    @app.post("/api/render")
    def api_render():
        data = body()
        plan, errors = validate_plan_obj(data.get("plan"))  # never trust the browser
        if plan is None:
            return jsonify(ok=False, errors=errors), 400
        quality = data.get("quality", "l")
        job_id = uuid.uuid4().hex[:10]
        jobs[job_id] = {"status": "queued", "video": None, "error": None, "warnings": []}

        def work() -> None:
            with render_lock:
                jobs[job_id]["status"] = "rendering"
                try:
                    result = renderer(plan, config.OUTPUT_DIR, quality=quality, job_name=job_id)
                    jobs[job_id].update(status="done", warnings=result.warnings,
                                        video=f"/videos/{job_id}/{result.video.name}")
                except RenderError as exc:
                    jobs[job_id].update(status="error", error=str(exc))
                except Exception as exc:
                    jobs[job_id].update(status="error", error=f"Unexpected error: {exc}")

        threading.Thread(target=work, daemon=True).start()
        return jsonify(ok=True, job=job_id)

    @app.get("/api/jobs/<job_id>")
    def api_job(job_id: str):
        job = jobs.get(job_id)
        if job is None:
            return jsonify(error="unknown job"), 404
        return jsonify(job)

    @app.get("/videos/<job_id>/<path:filename>")
    def videos(job_id: str, filename: str):
        if job_id not in jobs:  # only serve videos this server made
            return "not found", 404
        return send_from_directory(config.OUTPUT_DIR / job_id, filename)

    return app


if __name__ == "__main__":
    create_app().run(host="127.0.0.1", port=5000, debug=False)
