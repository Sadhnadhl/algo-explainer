from explainer.planner import (
    plan_from_prompt, rule_based_plan, repair_plan_text, build_repair_prompt,
)

GOOD = '{"algorithm": "bubble_sort", "array": [5, 2, 8, 1]}'


class FakeLLM:
    """Returns canned answers in order and remembers every prompt it received."""

    def __init__(self, *answers):
        self.answers = list(answers)
        self.prompts = []

    def __call__(self, prompt):
        self.prompts.append(prompt)
        return self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]


def test_good_first_answer_needs_one_attempt():
    llm = FakeLLM(GOOD)
    result = plan_from_prompt("bubble sort 5 2 8 1", llm)
    assert result.ok and result.attempts == 1 and len(llm.prompts) == 1


def test_errors_are_sent_back_and_second_answer_is_accepted():
    llm = FakeLLM('{"algorithm": "quick_sort", "array": [5, 2, 8, 1]}', GOOD)
    result = plan_from_prompt("sort 5 2 8 1 quickly", llm)
    assert result.ok and result.attempts == 2
    repair = llm.prompts[1]
    assert "quick_sort" in repair                  # shows the model its own bad output
    assert "algorithm" in repair and "bubble_sort" in repair  # includes the validator errors
    assert "sort 5 2 8 1 quickly" in repair         # and the original request


def test_gives_up_after_max_attempts_and_reports_last_errors():
    llm = FakeLLM("not json at all")
    result = plan_from_prompt("???", llm, max_attempts=3)
    assert not result.ok and result.attempts == 3 and len(llm.prompts) == 3
    assert "Not valid JSON" in result.errors[0]


def test_repair_of_hand_written_json():
    llm = FakeLLM(GOOD)
    result = repair_plan_text("bubble sort", '{"algorithm": "bubble_sort", "array": [5, 2,]}',
                              ["Not valid JSON: trailing comma"], llm)
    assert result.ok and result.plan.array == [5, 2, 8, 1]


def test_repair_prompt_lists_every_error():
    text = build_repair_prompt("req", "{}", ["a: bad", "b: worse"])
    assert "- a: bad" in text and "- b: worse" in text


# ---- offline parser -------------------------------------------------------

def test_rule_parser_bubble():
    plan, errors = rule_based_plan("bubble sort 5 2 8 1")
    assert not errors and plan.algorithm == "bubble_sort" and plan.array == [5, 2, 8, 1]


def test_rule_parser_options():
    plan, _ = rule_based_plan("slowly show insertion sort of 9 3 7 1 in descending order with voice")
    assert plan.order == "descending" and plan.speed == "slow" and plan.narrate


def test_rule_parser_binary_search():
    plan, errors = rule_based_plan("binary search for 7 in 9 1 7 3 5")
    assert not errors and plan.target == 7 and plan.array == [1, 3, 5, 7, 9]


def test_rule_parser_unknown_algorithm():
    plan, errors = rule_based_plan("explain quicksort 3 1 2")
    assert plan is None and "algorithm" in errors[0]


def test_rule_parser_surfaces_validation_errors():
    plan, errors = rule_based_plan("bubble sort 5")  # too few numbers
    assert plan is None and any("array" in e for e in errors)
