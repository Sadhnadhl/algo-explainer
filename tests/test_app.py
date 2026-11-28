import time
from pathlib import Path

import pytest

from app import create_app
from explainer.render import RenderResult, RenderError

GOOD = '{"algorithm": "selection_sort", "array": [4, 3, 2, 1]}'


class FakeLLM:
    def __init__(self, *answers):
        self.answers, self.calls = list(answers), 0

    def __call__(self, prompt):
        self.calls += 1
        return self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]


@pytest.fixture(autouse=True)
def no_real_key(monkeypatch):
    monkeypatch.setattr("explainer.config.GEMINI_API_KEY", "")


def client(llm=None, renderer=None):
    kwargs = {"llm": llm}
    if renderer:
        kwargs["renderer"] = renderer
    return create_app(**kwargs).test_client()


def test_home_page_loads():
    assert client().get("/").status_code == 200


def test_plan_without_ai_uses_offline_parser():
    res = client().post("/api/plan", json={"prompt": "bubble sort 5 2 8 1"}).get_json()
    assert res["ok"] and res["source"] == "offline-parser" and res["plan"]["array"] == [5, 2, 8, 1]


def test_plan_with_ai_repairs_bad_first_answer():
    llm = FakeLLM('{"algorithm": "bubble_sort", "array": [1]}', GOOD)
    res = client(llm).post("/api/plan", json={"prompt": "sort 4 3 2 1"}).get_json()
    assert res["ok"] and res["attempts"] == 2 and llm.calls == 2


def test_plan_reports_ai_crash_as_502():
    def broken(prompt):
        raise RuntimeError("quota exceeded")
    res = client(broken).post("/api/plan", json={"prompt": "bubble sort 3 2 1"})
    assert res.status_code == 502 and "quota exceeded" in res.get_json()["errors"][0]


def test_empty_and_overlong_prompts_rejected():
    c = client()
    assert c.post("/api/plan", json={"prompt": "  "}).status_code == 400
    assert c.post("/api/plan", json={"prompt": "x" * 501}).status_code == 400


def test_validate_hand_written_json():
    c = client()
    good = c.post("/api/validate", json={"text": '{"algorithm": "bubble_sort", "array": [3, 1, 2]}'}).get_json()
    assert good["ok"] and good["steps"] > 0
    bad = c.post("/api/validate", json={"text": '{"algorithm": "nope", "array": [3, 1, 2]}'}).get_json()
    assert not bad["ok"] and bad["errors"]


def test_repair_endpoint_calls_ai_only_when_needed():
    llm = FakeLLM(GOOD)
    c = client(llm)
    fine = c.post("/api/repair", json={"text": GOOD}).get_json()
    assert fine["ok"] and llm.calls == 0
    fixed = c.post("/api/repair", json={"text": '{"algorithm": "x"}', "request": "selection sort"}).get_json()
    assert fixed["ok"] and llm.calls == 1


def test_repair_without_ai_explains_why():
    res = client().post("/api/repair", json={"text": "{"}).get_json()
    assert not res["ok"] and any("API key" in e for e in res["errors"])


def wait_for(c, job, timeout=5):
    end = time.time() + timeout
    while time.time() < end:
        data = c.get(f"/api/jobs/{job}").get_json()
        if data["status"] in ("done", "error"):
            return data
        time.sleep(0.05)
    raise AssertionError("job never finished")


def test_render_job_success_with_fake_renderer(tmp_path, monkeypatch):
    monkeypatch.setattr("explainer.config.OUTPUT_DIR", tmp_path)

    def fake_renderer(plan, out_dir, quality="l", job_name=None):
        folder = Path(out_dir) / job_name
        folder.mkdir(parents=True)
        (folder / "explainer.mp4").write_bytes(b"video")
        return RenderResult(folder / "explainer.mp4", ["Narration skipped"])

    c = client(renderer=fake_renderer)
    res = c.post("/api/render", json={"plan": {"algorithm": "bubble_sort", "array": [3, 1, 2]}}).get_json()
    job = wait_for(c, res["job"])
    assert job["status"] == "done" and job["warnings"] == ["Narration skipped"]
    assert c.get(job["video"]).data == b"video"


def test_render_job_reports_render_errors():
    def failing(plan, out_dir, quality="l", job_name=None):
        raise RenderError("Manim failed: boom")

    c = client(renderer=failing)
    res = c.post("/api/render", json={"plan": {"algorithm": "bubble_sort", "array": [3, 1, 2]}}).get_json()
    job = wait_for(c, res["job"])
    assert job["status"] == "error" and "boom" in job["error"]


def test_render_rechecks_plan_on_the_server():
    res = client().post("/api/render", json={"plan": {"algorithm": "bubble_sort", "array": [999, 1]}})
    assert res.status_code == 400 and res.get_json()["errors"]


def test_video_route_only_serves_known_jobs():
    assert client().get("/videos/../../etc/passwd").status_code == 404
    assert client().get("/videos/unknown/explainer.mp4").status_code == 404
