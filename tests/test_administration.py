import pytest
from django.contrib.auth import authenticate
from django.db import IntegrityError

from lantern.organization.models import (
    Area,
    Membership,
    OfficeRole,
    Program,
    Role,
    ServiceType,
    User,
)
from tests.conftest import Browser, StaffFactory


def user_form(**changes: object) -> dict[str, object]:
    return {
        "username": "theo",
        "display_name": "Theo Park",
        "office_role": "",
        "is_active": "on",
        "memberships-TOTAL_FORMS": 1,
        "memberships-INITIAL_FORMS": 0,
        **changes,
    }


def test_creates_a_user_who_must_choose_a_password(
    signed_in: Browser, administrator: User, program: Program
) -> None:
    page = signed_in(administrator).post(
        "/administration/users/new/",
        user_form(
            **{"memberships-0-program": program.pk, "memberships-0-role": Role.OUTREACH_WORKER}
        ),
    )
    theo = authenticate(username="theo", password=page.context["password"])
    assert theo is not None
    assert theo.roles == {Role.OUTREACH_WORKER}

    browser = signed_in(theo)
    assert browser.get("/").headers["Location"] == "/change-password/"
    new = "nine quiet harbours"
    browser.post("/change-password/", {"new_password1": new, "new_password2": new})
    assert browser.get("/shifts/").status_code == 200


def test_an_office_role_excludes_programs(
    signed_in: Browser, administrator: User, program: Program
) -> None:
    data = user_form(
        **{
            "office_role": OfficeRole.EXECUTIVE,
            "memberships-0-program": program.pk,
            "memberships-0-role": Role.CASE_MANAGER,
        }
    )
    page = signed_in(administrator).post("/administration/users/new/", data)
    assert "cannot belong to a program" in page.text
    assert not User.objects.filter(username="theo").exists()


def test_an_office_role_ignores_memberships_left_behind(
    administrator: User, program: Program
) -> None:
    Membership.objects.create(user=administrator, program=program, role=Role.PROGRAM_MANAGER)
    assert administrator.roles == {OfficeRole.ADMINISTRATOR}
    assert not administrator.programs().exists()


def test_one_role_per_program(worker: User, program: Program) -> None:
    with pytest.raises(IntegrityError):
        Membership.objects.create(user=worker, program=program, role=Role.CASE_MANAGER)


def test_a_person_without_access_leaves_at_once(signed_in: Browser, worker: User) -> None:
    browser = signed_in(worker)
    User.objects.filter(pk=worker.pk).update(is_active=False)
    assert browser.get("/").status_code == 302


def test_resets_the_second_factor(signed_in: Browser, administrator: User, manager: User) -> None:
    manager.set_second_factor("JBSWY3DPEHPK3PXP")
    signed_in(administrator).post(f"/administration/users/{manager.pk}/reset-second-factor/")
    manager.refresh_from_db()
    assert manager.second_factor == ""


@pytest.mark.parametrize("role", [*Role.values, OfficeRole.EXECUTIVE])
def test_only_administrators_administer(role: str, staff: StaffFactory, signed_in: Browser) -> None:
    browser = signed_in(staff(role))
    for page in ["", "users/", "users/new/", "programs/", "programs/new/"]:
        assert browser.get(f"/administration/{page}").status_code == 403


def test_a_role_in_a_closed_program_opens_nothing(worker: User, program: Program) -> None:
    Program.objects.update(is_active=False)
    assert User.objects.get(pk=worker.pk).roles == frozenset()


def test_adds_and_retires_a_service(signed_in: Browser, administrator: User) -> None:
    browser = signed_in(administrator)
    browser.post(
        "/administration/services/new/", {"name": "Socks", "position": 1, "is_active": "on"}
    )
    socks = ServiceType.objects.get()
    browser.post(f"/administration/services/{socks.pk}/", {"name": "Socks", "position": 1})
    assert "not in use" in browser.get("/administration/services/").text


@pytest.mark.parametrize(
    ("boundary", "valid"),
    [
        ('{"type": "Polygon", "coordinates": [[[0, 0], [0, 1], [1, 1], [0, 0]]]}', True),
        ("", True),
        ('{"type": "Polygon", "coordinates": [[[0, 0], [0, 1], [1, 1], [2, 0]]]}', False),
        ('{"type": "Polygon", "coordinates": [[[0, 0], [0, 99], [1, 1], [0, 0]]]}', False),
        ('{"type": "Point", "coordinates": [0, 0]}', False),
        ("[1, 2]", False),
    ],
)
def test_the_boundary_of_an_area(
    boundary: str, valid: bool, signed_in: Browser, administrator: User
) -> None:
    signed_in(administrator).post(
        "/administration/areas/new/", {"name": "Harbor", "boundary": boundary, "is_active": "on"}
    )
    assert Area.objects.exists() is valid
