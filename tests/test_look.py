import re
from datetime import datetime
from pathlib import Path

import pytest
from django.contrib.staticfiles import finders
from django.utils import timezone

from lantern.organization.models import User
from lantern.organization.templatetags.look import avatar, greeting
from tests.conftest import Browser, PersonFactory


def test_the_initials_cannot_carry_markup(person: PersonFactory) -> None:
    assert ">WF<" in avatar(person("Walter John Finch"))
    assert ">&lt;F<" in avatar(person("<b> Finch"))


@pytest.mark.parametrize(
    ("hour", "words"), [(4, "evening"), (5, "morning"), (12, "afternoon"), (18, "evening")]
)
def test_greets_by_the_local_hour(hour: int, words: str, monkeypatch: pytest.MonkeyPatch) -> None:
    now = datetime(2027, 1, 19, hour, tzinfo=timezone.get_current_timezone())
    monkeypatch.setattr(timezone, "now", lambda: now)
    assert greeting() == f"Good {words}"


def test_the_menu_marks_where_the_user_is(signed_in: Browser, manager: User) -> None:
    page = signed_in(manager).get("/clients/").text
    assert re.findall(r'href="([^"]+)" aria-current="page"', page) == ["/clients/"]


def test_every_icon_exists() -> None:
    sprite = finders.find("vendor/icons.svg")
    if not sprite:
        pytest.skip("The field app was not built")
    drawn = set(re.findall(r'<symbol id="([^"]+)"', Path(sprite).read_text()))
    used = {"encounters", "services", "distinct_clients", "outcomes"}  # one for each measure
    for file in Path("lantern").rglob("*.html"):
        text = file.read_text(encoding="utf-8")
        used |= set(re.findall(r'{% icon "(\w+)"', text))
        used |= set(re.findall(r'{% nav_link "[^"]+" "[^"]+" "(\w+)"', text))
    assert used <= drawn
