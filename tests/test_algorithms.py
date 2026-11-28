import random

import pytest

from explainer.algorithms import binary_search, bubble_sort, generate_steps, insertion_sort, selection_sort
from explainer.schema import Plan

SORTS = [bubble_sort, selection_sort, insertion_sort]


def random_arrays(count=200, seed=1):
    rng = random.Random(seed)
    for _ in range(count):
        n = rng.randint(2, 10)
        yield [rng.randint(1, 99) for _ in range(n)]  # includes duplicates


@pytest.mark.parametrize("sort", SORTS)
@pytest.mark.parametrize("order", ["ascending", "descending"])
def test_final_array_is_sorted(sort, order):
    for arr in random_arrays():
        events = sort(arr, order)
        expected = sorted(arr, reverse=order == "descending")
        assert events[-1]["type"] == "done"
        assert events[-1]["array"] == expected


@pytest.mark.parametrize("sort", SORTS)
def test_replaying_swaps_reproduces_every_snapshot(sort):
    """The scene only applies swaps. Replaying them must match the recorded arrays,
    otherwise the video would show something different from the algorithm."""
    for arr in random_arrays(100, seed=2):
        replay = list(arr)
        for ev in sort(arr):
            if ev["type"] == "swap":
                replay[ev["i"]], replay[ev["j"]] = replay[ev["j"]], replay[ev["i"]]
            assert ev["array"] == replay


@pytest.mark.parametrize("sort", SORTS)
def test_every_position_ends_green(sort):
    for arr in random_arrays(100, seed=3):
        events = sort(arr)
        green = set()
        for ev in events:
            if ev["type"] == "sorted":
                green.update(ev["indices"])
        assert green == set(range(len(arr)))


@pytest.mark.parametrize("sort", SORTS)
def test_indices_are_in_range_and_events_have_text(sort):
    for arr in random_arrays(50, seed=4):
        n = len(arr)
        for ev in sort(arr):
            assert ev["text"]
            for key in ("i", "j"):
                if key in ev:
                    assert 0 <= ev[key] < n
            for idx in ev.get("indices", []):
                assert 0 <= idx < n


def test_bubble_sort_known_example():
    events = bubble_sort([5, 2, 8, 1])
    swaps = [(e["i"], e["j"]) for e in events if e["type"] == "swap"]
    assert swaps == [(0, 1), (2, 3), (1, 2), (0, 1)]  # hand-traced


def test_bubble_sort_already_sorted_stops_after_one_pass():
    events = bubble_sort([1, 2, 3, 4])
    assert sum(e["type"] == "compare" for e in events) == 3
    assert not any(e["type"] == "swap" for e in events)


def test_insertion_sort_known_example():
    events = insertion_sort([3, 1, 2])
    swaps = [(e["i"], e["j"]) for e in events if e["type"] == "swap"]
    # [3,1,2] -> swap(0,1) -> [1,3,2] -> swap(1,2) -> [1,2,3]; then 1 vs 2 is in order, so stop
    assert swaps == [(0, 1), (1, 2)]


def test_binary_search_finds_every_present_value():
    for arr in random_arrays(100, seed=5):
        arr = sorted(arr)
        target = random.Random(sum(arr)).choice(arr)
        events = binary_search(arr, target)
        found = [e for e in events if e["type"] == "found"]
        assert len(found) == 1 and arr[found[0]["i"]] == target


def test_binary_search_reports_missing_value_and_halves_each_time():
    arr = [1, 3, 5, 7, 9, 11, 13, 15]
    events = binary_search(arr, 8)
    assert events[-2]["type"] == "not_found"
    ranges = [e for e in events if e["type"] == "range"]
    sizes = [e["hi"] - e["lo"] + 1 for e in ranges]
    assert sizes == sorted(sizes, reverse=True) and len(ranges) <= 4  # log2(8)+1


def test_generate_steps_dispatch():
    for algo in ("bubble_sort", "selection_sort", "insertion_sort"):
        plan = Plan(algorithm=algo, array=[3, 1, 2])
        assert generate_steps(plan)[-1]["array"] == [1, 2, 3]
    plan = Plan(algorithm="binary_search", array=[1, 2, 3], target=2)
    assert any(e["type"] == "found" for e in generate_steps(plan))
