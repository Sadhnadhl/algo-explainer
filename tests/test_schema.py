import pytest

from explainer.schema import validate_plan_obj, validate_plan_text


def ok(obj):
    plan, errors = validate_plan_obj(obj)
    assert errors == [] and plan is not None
    return plan


def bad(obj):
    plan, errors = validate_plan_obj(obj)
    assert plan is None and errors
    return errors


def test_minimal_plan_gets_defaults():
    plan = ok({"algorithm": "bubble_sort", "array": [5, 2, 8, 1]})
    assert plan.order == "ascending" and plan.speed == "normal" and plan.narrate is False


def test_unknown_algorithm_lists_allowed_values():
    errors = bad({"algorithm": "quick_sort", "array": [3, 1]})
    assert "algorithm" in errors[0] and "bubble_sort" in errors[0]


def test_unknown_field_is_rejected():
    errors = bad({"algorithm": "bubble_sort", "array": [2, 1], "manim_code": "os.system('x')"})
    assert any("manim_code" in e and "unknown field" in e for e in errors)


def test_array_value_out_of_range_points_at_index():
    errors = bad({"algorithm": "bubble_sort", "array": [5, 200, 1]})
    assert any(e.startswith("array[1]") for e in errors)


@pytest.mark.parametrize("array", [[], [4], list(range(1, 12))])
def test_array_length_limits(array):
    bad({"algorithm": "bubble_sort", "array": array})


def test_non_integer_rejected():
    bad({"algorithm": "bubble_sort", "array": [1.5, 2]})
    bad({"algorithm": "bubble_sort", "array": ["a", 2]})


def test_missing_required_fields():
    errors = bad({})
    assert any("algorithm" in e for e in errors) and any("array" in e for e in errors)


def test_binary_search_needs_target_and_sorted_array():
    assert any("target" in e for e in bad({"algorithm": "binary_search", "array": [1, 2, 3]}))
    assert any("sorted" in e for e in bad({"algorithm": "binary_search", "array": [3, 1, 2], "target": 1}))
    ok({"algorithm": "binary_search", "array": [1, 2, 3], "target": 9})  # absent target is fine


def test_target_forbidden_for_sorts():
    assert any("target" in e for e in bad({"algorithm": "bubble_sort", "array": [2, 1], "target": 1}))


def test_not_an_object():
    assert bad([1, 2, 3])


def test_text_with_markdown_fence_and_chatter():
    raw = 'Sure! Here you go:\n```json\n{"algorithm": "bubble_sort", "array": [3, 1, 2]}\n```\nEnjoy.'
    plan, errors = validate_plan_text(raw)
    assert errors == [] and plan.array == [3, 1, 2]


def test_broken_json_gives_location():
    plan, errors = validate_plan_text('{"algorithm": "bubble_sort", "array": [3, 1, 2,]}')
    assert plan is None and "Not valid JSON" in errors[0] and "line" in errors[0]
