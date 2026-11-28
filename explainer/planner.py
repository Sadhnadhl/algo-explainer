"""Turns a plain-English request into a checked Plan.

Flow:  request -> Gemini -> JSON text -> validate -> (errors? send them back to
Gemini and ask for a fix, up to max_attempts) -> Plan

The language model is just a function  llm(prompt: str) -> str  so tests can
plug in a fake one and you could swap Gemini for another provider.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Callable, Optional

from .schema import MAX_ITEMS, MAX_VALUE, MIN_VALUE, Plan, validate_plan_obj, validate_plan_text

LLM = Callable[[str], str]

SYSTEM_PROMPT = f"""You convert a student's request into a JSON "plan" for an algorithm animation tool.
Reply with ONE JSON object and nothing else (no markdown, no explanation).

Fields:
  "algorithm": one of "bubble_sort", "selection_sort", "insertion_sort", "binary_search"   (required)
  "array":     list of 2 to {MAX_ITEMS} whole numbers, each from {MIN_VALUE} to {MAX_VALUE}  (required)
  "target":    whole number to find. REQUIRED for binary_search, FORBIDDEN otherwise.
  "order":     "ascending" or "descending" (sorting only, default "ascending")
  "speed":     "slow", "normal" or "fast" (default "normal")
  "narrate":   true or false (default false). true only if the student asks for voice/narration/explanation audio.
  "title":     optional short title, max 60 characters

Rules:
  - For binary_search the array MUST be sorted smallest to largest. Sort it for the student if needed.
  - If the student gives no numbers, invent a small, interesting array of 5 to 7 numbers.
  - Never add fields that are not listed above.
  - Do not write code. Do not describe animation details. The tool does that itself.

Examples:
  Request: bubble sort 5 2 8 1
  {{"algorithm": "bubble_sort", "array": [5, 2, 8, 1]}}

  Request: slowly show how insertion sort puts 9 3 7 1 in descending order, with voice
  {{"algorithm": "insertion_sort", "array": [9, 3, 7, 1], "order": "descending", "speed": "slow", "narrate": true}}

  Request: find 7 in 1 3 5 7 9 11 using binary search
  {{"algorithm": "binary_search", "array": [1, 3, 5, 7, 9, 11], "target": 7}}
"""


@dataclass
class PlanResult:
    plan: Optional[Plan]
    errors: list[str]
    attempts: int
    last_raw: str = ""
    log: list[dict] = field(default_factory=list)  # one entry per attempt

    @property
    def ok(self) -> bool:
        return self.plan is not None


def build_repair_prompt(request: str, previous: str, errors: list[str]) -> str:
    bullet_list = "\n".join(f"  - {e}" for e in errors)
    return (
        "Your previous JSON was rejected by the validator.\n\n"
        f"Student request:\n{request}\n\n"
        f"Your previous output:\n{previous}\n\n"
        f"Validator errors:\n{bullet_list}\n\n"
        "Return a corrected JSON object that fixes every error and still matches the "
        "student's request. Reply with the JSON object only."
    )


def plan_from_prompt(request: str, llm: LLM, max_attempts: int = 3) -> PlanResult:
    """Ask the model, validate, and send errors back for repair if needed."""
    prompt = f"Student request:\n{request}"
    log: list[dict] = []
    errors: list[str] = []
    raw = ""
    for attempt in range(1, max_attempts + 1):
        raw = llm(prompt)
        plan, errors = validate_plan_text(raw)
        log.append({"attempt": attempt, "raw": raw, "errors": errors})
        if plan is not None:
            return PlanResult(plan, [], attempt, raw, log)
        prompt = build_repair_prompt(request, raw, errors)
    return PlanResult(None, errors, max_attempts, raw, log)


def repair_plan_text(request: str, raw: str, errors: list[str], llm: LLM, max_attempts: int = 3) -> PlanResult:
    """For hand-written JSON the user wants the AI to fix."""
    prompt = build_repair_prompt(request or "(no request given - keep the user's intent)", raw, errors)
    log: list[dict] = []
    for attempt in range(1, max_attempts + 1):
        fixed = llm(prompt)
        plan, errors = validate_plan_text(fixed)
        log.append({"attempt": attempt, "raw": fixed, "errors": errors})
        if plan is not None:
            return PlanResult(plan, [], attempt, fixed, log)
        prompt = build_repair_prompt(request, fixed, errors)
    return PlanResult(None, errors, max_attempts, fixed, log)


def make_gemini_llm(api_key: str, model: str) -> LLM:
    """Wrap the google-genai SDK as a plain  prompt -> text  function."""
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=api_key)
    config = types.GenerateContentConfig(
        system_instruction=SYSTEM_PROMPT,
        response_mime_type="application/json",
        temperature=0.2,
    )

    def call(prompt: str) -> str:
        response = client.models.generate_content(model=model, contents=prompt, config=config)
        return response.text or ""

    return call


# --------------------------------------------------------------------------- #
# Offline fallback: works with no API key, for simple requests like
# "bubble sort 5 2 8 1" or "binary search for 7 in 1 3 5 7 9".
# --------------------------------------------------------------------------- #

_KEYWORDS = [
    ("binary_search", r"binary\s*search"),
    ("bubble_sort", r"bubble"),
    ("selection_sort", r"selection"),
    ("insertion_sort", r"insertion"),
]


def rule_based_plan(request: str) -> tuple[Optional[Plan], list[str]]:
    text = request.lower()
    algorithm = next((name for name, pat in _KEYWORDS if re.search(pat, text)), None)
    if algorithm is None:
        return None, ["Could not tell which algorithm you mean. Try: bubble sort, selection sort, "
                      "insertion sort or binary search (or add a Gemini API key for free-form requests)."]
    target = None
    if algorithm == "binary_search":
        m = re.search(r"(?:find|search(?:\s+for)?|look\s+for|target)\s+(\d+)", text)
        if m:
            target = int(m.group(1))
    numbers = [int(n) for n in re.findall(r"\d+", text)]
    if target is not None:
        numbers.remove(target)
    obj: dict = {"algorithm": algorithm, "array": numbers}
    if algorithm == "binary_search":
        obj["array"] = sorted(numbers)
        if target is not None:
            obj["target"] = target
    else:
        if re.search(r"descend|decreas|largest first|biggest first", text):
            obj["order"] = "descending"
    if re.search(r"narrat|voice|speak|audio", text):
        obj["narrate"] = True
    if re.search(r"\bslow", text):
        obj["speed"] = "slow"
    elif re.search(r"\bfast|quick", text):
        obj["speed"] = "fast"
    return validate_plan_obj(obj)
