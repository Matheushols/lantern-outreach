import pytest

from lantern.clients.links import link
from lantern.clients.models import Client, ClientStatus, EncounterLink, LinkOrigin
from lantern.clients.profiles import NotAllowed
from lantern.organization.models import Program, User
from lantern.outreach.models import Encounter
from tests.conftest import Browser, EncounterFactory, PersonFactory


def test_c04_after_withdrawal_the_profile_leaves_daily_use(
    signed_in: Browser,
    case_manager: User,
    manager: User,
    person: PersonFactory,
    encounter: EncounterFactory,
) -> None:
    walter = person()
    browser = signed_in(case_manager)
    browser.post(f"/clients/{walter.pk}/withdraw/", {"scope": "profile"})
    assert browser.get(f"/clients/{walter.pk}/").status_code == 404
    assert not browser.post("/clients/", {"name": "Walter"}).context["found"]
    with pytest.raises(NotAllowed, match="no consent"):
        link(encounter(), walter, LinkOrigin.RECOGNISED, case_manager)
    assert browser.get("/clients/without-consent/").status_code == 403
    assert "Walter" in signed_in(manager).get("/clients/without-consent/").text


def test_a_new_consent_brings_it_back_and_keeps_the_old_one(
    signed_in: Browser, manager: User, person: PersonFactory
) -> None:
    walter = person()
    browser = signed_in(manager)
    browser.post(f"/clients/{walter.pk}/withdraw/", {"scope": "profile"})
    page = f"/clients/without-consent/{walter.pk}/"
    browser.post(page, {"method": "signed"})
    assert Client.objects.get().status == ClientStatus.WITHDRAWN
    browser.post(page, {"agreed": "on", "method": "signed"})
    assert Client.objects.get().status == ClientStatus.ACTIVE
    assert walter.consents.count() == 2


def test_withdrawing_only_the_sharing(
    signed_in: Browser,
    case_manager: User,
    person: PersonFactory,
    program: Program,
    other_program: Program,
) -> None:
    walter = person(sharing=True)
    walter.programs.add(other_program)
    signed_in(case_manager).post(f"/clients/{walter.pk}/withdraw/", {"scope": "sharing"})
    walter.refresh_from_db()
    assert walter.status == ClientStatus.ACTIVE
    assert list(walter.programs.all()) == [program]


def test_erasing_leaves_the_encounter_anonymous(
    signed_in: Browser,
    manager: User,
    case_manager: User,
    person: PersonFactory,
    encounter: EncounterFactory,
) -> None:
    walter = person()
    link(encounter(), walter, LinkOrigin.RECOGNISED, case_manager)
    browser = signed_in(manager)
    page = f"/clients/without-consent/{walter.pk}/"
    assert browser.post(page, {"confirmation": "ERASE"}).status_code == 404, "it is in use"
    browser.post(f"/clients/{walter.pk}/withdraw/", {"scope": "profile"})
    browser.post(page, {"confirmation": "yes"})
    assert Client.objects.exists()
    browser.post(page, {"confirmation": "ERASE"})
    assert not Client.objects.exists()
    assert not EncounterLink.objects.exists()
    assert Encounter.objects.count() == 1
