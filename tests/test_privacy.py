from collections import defaultdict
from itertools import product

import pytest
from hypothesis import given
from hypothesis import strategies as st

from lantern.organization.models import Area, User
from lantern.reporting.privacy import THRESHOLD, protect
from tests.conftest import Browser, EncounterFactory


@pytest.mark.parametrize(
    ("threshold", "cells", "highest"), [(10, 3, 24), (4, 4, 10), (3, 5, 6), (5, 3, 16)]
)
def test_p03_no_hidden_count_can_be_calculated(threshold: int, cells: int, highest: int) -> None:
    """Goes through every table. The reader knows the algorithm and tries to explain the output."""
    explanations = defaultdict(list)
    for values in product(range(highest + 1), repeat=cells):
        shown, total = protect(dict(enumerate(values)), threshold)
        explanations[(*shown.values(), total)].append(values)
    for output, tables in explanations.items():
        if max(map(max, tables)) > highest // 2:
            continue  # larger tables, which were not generated, may explain it too
        for index in range(cells):
            if output[index] is None:
                assert len({table[index] for table in tables}) > 1, (output, tables)


@given(st.dictionaries(st.integers(), st.integers(0, 200), max_size=12))
def test_what_is_shown_is_true(counts: dict[int, int]) -> None:
    shown, total = protect(counts)
    assert total in (None, sum(counts.values()))
    for key, value in shown.items():
        assert value in (None, counts[key])
        assert value is None or not 0 < value < THRESHOLD


def test_the_example_of_section_15() -> None:
    counts = {"Harbor": 16, "Mill District": 11, "Old Rail Yard": 7, "Eastgate": 4}
    assert protect(counts) == (
        {"Harbor": 16, "Mill District": 11, "Old Rail Yard": None, "Eastgate": None},
        38,
    )


def test_the_case_that_the_specification_missed() -> None:
    assert protect({"A": 10, "B": 9, "C": 9}) == ({"A": None, "B": None, "C": None}, 28)
    assert protect({"B": 9, "C": 9}) == ({"B": None, "C": None}, None)


def test_the_executive_sees_no_small_number(
    signed_in: Browser, executive: User, manager: User, encounter: EncounterFactory
) -> None:
    harbor = Area.objects.create(name="Harbor")
    for _ in range(12):
        encounter(area=harbor.pk)
    for _ in range(3):
        encounter()
    page = signed_in(executive).get("/dashboard/")
    by_area = page.context["tables"][0]
    assert by_area.rows == [(("Harbor",), None), (("Old Rail Yard",), None)]
    assert by_area.total == 15
    assert signed_in(manager).get("/dashboard/").context["tables"][0].rows[1][1] == 3
    only_yard = signed_in(executive).get("/dashboard/", {"area": Area.objects.last().pk})
    assert "fewer than 10" in only_yard.text
