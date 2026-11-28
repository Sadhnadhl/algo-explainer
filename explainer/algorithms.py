"""Trusted step generators.

Each function runs the real algorithm on the data and records every step as an
"event". The animation just replays these events, so the video can never show
a wrong sort, no matter what the AI wrote in the plan.

Event types (all carry "text" for the caption/narration and "array", the list
as it looks AFTER the event):
    intro                      opening caption
    compare   i, j             highlight two positions
    swap      i, j             swap two positions
    mark      i                highlight one position (current minimum / picked item)
    sorted    indices          turn these positions green (final place)
    note                       caption only
    range     lo, hi, mid      binary search: active window and its middle
    found     i                binary search success
    not_found                  binary search failure
    done                       closing caption
"""
from __future__ import annotations

from typing import Callable

from .schema import Plan

Event = dict


def _fmt(values: list[int]) -> str:
    return ", ".join(str(v) for v in values)


def _event(kind: str, array: list[int], text: str, **fields) -> Event:
    return {"type": kind, "text": text, "array": list(array), **fields}


def _comparator(order: str) -> tuple[Callable[[int, int], bool], str, str]:
    """Returns (out_of_order(left, right), 'greater'/'smaller', 'smallest'/'largest')."""
    if order == "ascending":
        return (lambda x, y: x > y), "greater", "smallest"
    return (lambda x, y: x < y), "smaller", "largest"


def bubble_sort(values: list[int], order: str = "ascending") -> list[Event]:
    a = list(values)
    n = len(a)
    out_of_order, word, _ = _comparator(order)
    events = [_event("intro", a, f"Bubble sort, {order}, on the list {_fmt(a)}. "
                                 "We compare neighbours and swap them if they are in the wrong order.")]
    fixed: set[int] = set()
    for p in range(n - 1):
        end = n - 1 - p
        swapped = False
        for j in range(end):
            events.append(_event("compare", a, f"Compare {a[j]} and {a[j + 1]}.", i=j, j=j + 1))
            if out_of_order(a[j], a[j + 1]):
                x, y = a[j], a[j + 1]
                a[j], a[j + 1] = y, x
                events.append(_event("swap", a, f"{x} is {word} than {y}, so swap them.", i=j, j=j + 1))
                swapped = True
            else:
                events.append(_event("note", a, "Already in the right order."))
        fixed.add(end)
        events.append(_event("sorted", a, f"{a[end]} has bubbled into its final place.", indices=[end]))
        if not swapped:
            rest = [k for k in range(n) if k not in fixed]
            if rest:
                fixed.update(rest)
                events.append(_event("sorted", a, "No swaps in that pass, so the whole list is sorted.",
                                     indices=rest))
            break
    rest = [k for k in range(n) if k not in fixed]
    if rest:
        events.append(_event("sorted", a, f"{a[rest[0]]} is the last one, already in place.", indices=rest))
    events.append(_event("done", a, f"Sorted! The result is {_fmt(a)}."))
    return events


def selection_sort(values: list[int], order: str = "ascending") -> list[Event]:
    a = list(values)
    n = len(a)
    out_of_order, _, extreme = _comparator(order)
    better = lambda cand, cur: out_of_order(cur, cand)  # cand should come before cur
    events = [_event("intro", a, f"Selection sort, {order}, on the list {_fmt(a)}. "
                                 f"Each round we find the {extreme} item and put it at the front.")]
    for i in range(n - 1):
        m = i
        events.append(_event("mark", a, f"Round {i + 1}: assume {a[m]} is the {extreme} so far.", i=m))
        for j in range(i + 1, n):
            events.append(_event("compare", a, f"Compare {a[m]} with {a[j]}.", i=m, j=j))
            if better(a[j], a[m]):
                m = j
                events.append(_event("mark", a, f"{a[m]} is the new {extreme}.", i=m))
            else:
                events.append(_event("note", a, f"{a[m]} stays the {extreme}."))
        if m != i:
            x, y = a[i], a[m]
            a[i], a[m] = y, x
            events.append(_event("swap", a, f"Swap {y} into position {i + 1}.", i=i, j=m))
        events.append(_event("sorted", a, f"{a[i]} is now in its final place.", indices=[i]))
    events.append(_event("sorted", a, f"{a[n - 1]} is the last one, so it is in place too.", indices=[n - 1]))
    events.append(_event("done", a, f"Sorted! The result is {_fmt(a)}."))
    return events


def insertion_sort(values: list[int], order: str = "ascending") -> list[Event]:
    a = list(values)
    n = len(a)
    out_of_order, word, _ = _comparator(order)
    events = [_event("intro", a, f"Insertion sort, {order}, on the list {_fmt(a)}. "
                                 "We grow a sorted part on the left, one item at a time.")]
    events.append(_event("sorted", a, f"The first item, {a[0]}, is a sorted list of one.", indices=[0]))
    for i in range(1, n):
        events.append(_event("mark", a, f"Pick up {a[i]} and slide it left into the sorted part.", i=i))
        j = i
        while j > 0:
            events.append(_event("compare", a, f"Compare {a[j - 1]} and {a[j]}.", i=j - 1, j=j))
            if out_of_order(a[j - 1], a[j]):
                x, y = a[j - 1], a[j]
                a[j - 1], a[j] = y, x
                events.append(_event("swap", a, f"{x} is {word} than {y}, so move {y} left.", i=j - 1, j=j))
                j -= 1
            else:
                events.append(_event("note", a, f"{a[j]} is in the right place."))
                break
        events.append(_event("sorted", a, f"The first {i + 1} items are now sorted.",
                             indices=list(range(i + 1))))
    events.append(_event("done", a, f"Sorted! The result is {_fmt(a)}."))
    return events


def binary_search(values: list[int], target: int) -> list[Event]:
    a = list(values)
    events = [_event("intro", a, f"Binary search for {target} in the sorted list {_fmt(a)}. "
                                 "Each step we look in the middle and throw away half of the list.")]
    lo, hi = 0, len(a) - 1
    while lo <= hi:
        mid = (lo + hi) // 2
        events.append(_event("range", a, f"Look at positions {lo + 1} to {hi + 1}. "
                                         f"The middle value is {a[mid]}.", lo=lo, hi=hi, mid=mid))
        if a[mid] == target:
            events.append(_event("found", a, f"{a[mid]} equals {target}. Found it at position {mid + 1}!", i=mid))
            break
        if a[mid] < target:
            events.append(_event("note", a, f"{a[mid]} is less than {target}, so throw away the left half."))
            lo = mid + 1
        else:
            events.append(_event("note", a, f"{a[mid]} is more than {target}, so throw away the right half."))
            hi = mid - 1
    else:
        events.append(_event("not_found", a, f"Nothing is left to search, so {target} is not in the list."))
    events.append(_event("done", a, "That is binary search."))
    return events


def generate_steps(plan: Plan) -> list[Event]:
    if plan.algorithm == "bubble_sort":
        return bubble_sort(plan.array, plan.order)
    if plan.algorithm == "selection_sort":
        return selection_sort(plan.array, plan.order)
    if plan.algorithm == "insertion_sort":
        return insertion_sort(plan.array, plan.order)
    if plan.algorithm == "binary_search":
        return binary_search(plan.array, plan.target)  # validated non-None
    raise ValueError(f"unknown algorithm {plan.algorithm!r}")
