"""The JSON "plan" format and its checker.

The plan is deliberately small. It says WHAT to explain (algorithm + data),
never HOW to draw it. That keeps the AI (or a human) from breaking the
animation: all drawing logic lives in pre-written, tested code.

    {"algorithm": "bubble_sort", "array": [5, 2, 8, 1]}
"""
from __future__ import annotations

import json
import re
from typing import Annotated, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

ALGORITHMS = ("bubble_sort", "selection_sort", "insertion_sort", "binary_search")
MAX_ITEMS = 10
MIN_VALUE = 1
MAX_VALUE = 99

Value = Annotated[int, Field(ge=MIN_VALUE, le=MAX_VALUE)]


class Plan(BaseModel):
    model_config = ConfigDict(extra="forbid")  # unknown keys are errors, not ignored

    algorithm: Literal["bubble_sort", "selection_sort", "insertion_sort", "binary_search"]
    array: list[Value] = Field(min_length=2, max_length=MAX_ITEMS)
    target: Optional[Value] = None  # binary_search only
    order: Literal["ascending", "descending"] = "ascending"  # sorting only
    speed: Literal["slow", "normal", "fast"] = "normal"
    narrate: bool = False
    title: Optional[str] = Field(default=None, max_length=60)

    @model_validator(mode="after")
    def _cross_checks(self) -> "Plan":
        if self.algorithm == "binary_search":
            if self.target is None:
                raise ValueError("binary_search needs a 'target' number to look for")
            if self.array != sorted(self.array):
                raise ValueError(
                    "binary_search needs 'array' sorted from smallest to largest, "
                    f"but got {self.array}"
                )
        elif self.target is not None:
            raise ValueError("'target' is only allowed when algorithm is binary_search")
        return self


# --------------------------------------------------------------------------- #
# Checking helpers: they return readable error strings so they can be shown to
# a human OR sent back to the AI model for repair.
# --------------------------------------------------------------------------- #

def _format_loc(loc: tuple) -> str:
    out = ""
    for part in loc:
        out += f"[{part}]" if isinstance(part, int) else (f".{part}" if out else str(part))
    return out or "plan"


def format_errors(exc: ValidationError) -> list[str]:
    errors = []
    for err in exc.errors():
        msg = err["msg"].removeprefix("Value error, ")
        if err["type"] == "extra_forbidden":
            msg = "unknown field - remove it"
        elif err["type"] == "missing":
            msg = "this field is required"
        errors.append(f"{_format_loc(err['loc'])}: {msg}")
    return errors


def extract_json_text(raw: str) -> str:
    """Models often wrap JSON in ```json fences or add a sentence around it."""
    text = raw.strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", text, re.DOTALL | re.IGNORECASE)
    if fence:
        text = fence.group(1).strip()
    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end > start:
        text = text[start : end + 1]
    return text


def validate_plan_obj(obj: object) -> tuple[Optional[Plan], list[str]]:
    if not isinstance(obj, dict):
        return None, ["plan: must be a JSON object like {\"algorithm\": ..., \"array\": [...]}"]
    try:
        return Plan.model_validate(obj), []
    except ValidationError as exc:
        return None, format_errors(exc)


def validate_plan_text(raw: str) -> tuple[Optional[Plan], list[str]]:
    """Parse text -> JSON -> Plan. Returns (plan, []) or (None, [errors])."""
    text = extract_json_text(raw)
    try:
        obj = json.loads(text)
    except json.JSONDecodeError as exc:
        return None, [f"Not valid JSON: {exc.msg} (line {exc.lineno}, column {exc.colno})"]
    return validate_plan_obj(obj)
