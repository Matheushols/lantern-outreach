"""Hiding small groups, so that a report does not identify anyone (R17)."""

from __future__ import annotations

from collections.abc import Hashable, Mapping

THRESHOLD = 10


def protect[Key: Hashable](
    counts: Mapping[Key, int], threshold: int = THRESHOLD
) -> tuple[dict[Key, int | None], int | None]:
    """Hides counts from 1 to 9 of a table whose cells add up to its total.

    None means "not shown". It does not mean "small": some larger cells are hidden as well,
    because otherwise the total minus the visible cells would reveal the small ones.
    """
    hidden = {key for key, value in counts.items() if 0 < value < threshold}
    larger = sorted({value for value in counts.values() if value >= threshold})

    # Hide the next larger cells until their sum reveals nothing. Cells with the same value
    # go together: hiding only one of them would tell something about its value.
    while larger and not _safe(counts, hidden, threshold):
        next_value = larger.pop(0)
        hidden |= {key for key, value in counts.items() if value == next_value}

    cells = {key: None if key in hidden else value for key, value in counts.items()}
    return cells, sum(counts.values()) if _safe(counts, hidden, threshold) else None


def _safe[Key: Hashable](counts: Mapping[Key, int], hidden: set[Key], threshold: int) -> bool:
    """Whether the sum of the hidden cells, which anyone can calculate, can be known."""
    values = [counts[key] for key in hidden]
    if not values:
        return True
    if len(values) == 1 or sum(values) < threshold:
        return False
    # A sum at one of its limits has a single explanation: all ones, or all nines.
    all_ones = sum(values) == len(values)
    all_highest = sum(values) == len(values) * (threshold - 1) and max(values) < threshold
    return not all_ones and not all_highest


def protect_one(value: int) -> int | None:
    return None if 0 < value < THRESHOLD else value
