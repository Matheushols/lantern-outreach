import io
import logging

import pytest
from django.db import DataError
from django.test import Client as Browser_

from lantern.clients.models import Client
from lantern.logs import WithoutContents
from lantern.organization.models import Program, User
from tests.conftest import Browser, PersonFactory


@pytest.mark.parametrize(
    ("typed", "found"),
    [
        ("John Smith", True),
        ("jon smyth", True),
        ("Smith", True),
        ("JOHN", True),
        ("Jöhn Smíth", True),
        ("Walter", False),
        ("", False),
        ("%", False),
    ],
)
def test_finds_similar_spellings(person: PersonFactory, typed: str, found: bool) -> None:
    john = person("John Smith")
    assert list(Client.objects.named(typed)) == ([john] if found else [])


def test_the_most_similar_comes_first(person: PersonFactory) -> None:
    names = ["Marta Reyes", "Maria Reis", "Mario Reina"]
    for name in names:
        person(name)
    assert Client.objects.named("maria reis").first().display_name == "Maria Reis"


def test_searches_only_in_the_programs_of_the_user(
    signed_in: Browser, case_manager: User, person: PersonFactory, other_program: Program
) -> None:
    person("John Smith")
    person("John Smithson", where=other_program)
    page = signed_in(case_manager).post("/clients/", {"name": "smith"}, headers={"HX-Request": "1"})
    assert "John Smith<" in page.text
    assert "Smithson" not in page.text
    assert "<html" not in page.text


def test_a05_names_do_not_reach_the_logs(
    case_manager: User, person: PersonFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    output = io.StringIO()
    handler = logging.StreamHandler(output)
    handler.setFormatter(WithoutContents("%(levelname)s %(message)s"))
    loggers = [logging.getLogger(name) for name in ("", "django")]
    for logger in loggers:
        logger.addHandler(handler)

    def fail(*args: object) -> None:
        raise DataError("Failing row contains (Walter Finch)")

    walter = person("Walter Finch")
    monkeypatch.setattr("lantern.clients.models.ClientQuerySet.named", fail)
    browser = Browser_(raise_request_exception=False)
    browser.force_login(case_manager)
    session = browser.session
    session["office"] = True
    session.save()
    browser.get(f"/clients/{walter.pk}/")
    browser.get("/clients/999999/")
    assert browser.post("/clients/", {"name": "Walter Finch"}).status_code == 500
    for logger in loggers:
        logger.removeHandler(handler)

    log = output.getvalue()
    assert "DataError" in log
    assert "Walter" not in log
    assert "Finch" not in log
