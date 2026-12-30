from lantern.organization.models import Program, Role, User
from lantern.outreach.models import Encounter, Phone
from tests.conftest import Browser, ContentFactory, StaffFactory, seal
from tests.test_sync import send


def test_f11_a_blocked_phone_is_refused(
    phone: Browser, signed_in: Browser, worker: User, manager: User, content: ContentFactory
) -> None:
    lost = phone(worker)
    signed_in(manager).post(f"/phones/{Phone.objects.get().pk}/", {"action": "block"})
    record = {"records": [seal(content())], "sentAt": "2027-01-19T22:00:00Z"}
    assert lost.post("/api/sync", record, content_type="application/json").status_code == 401

    lost.force_login(worker)  # whoever has the phone also knows the password
    assert lost.post("/api/sync", record, content_type="application/json").status_code == 403
    assert lost.get("/api/field").json() == {"error": "blocked"}
    assert not Encounter.objects.exists()


def test_blocking_ends_only_the_session_of_that_phone(
    phone: Browser, signed_in: Browser, worker: User, manager: User
) -> None:
    lost = phone(worker)
    lost_id = Phone.objects.get().pk
    other = phone(worker)
    signed_in(manager).post(f"/phones/{lost_id}/", {"action": "block"})
    assert lost.get("/shifts/").status_code == 302
    assert other.get("/shifts/").status_code == 200


def test_the_supervisor_sees_the_last_sync(
    phone: Browser, signed_in: Browser, worker: User, manager: User, content: ContentFactory
) -> None:
    browser = phone(worker)
    assert "Never" in signed_in(manager).get("/phones/").text
    send(browser, seal(content()))
    assert "Never" not in signed_in(manager).get("/phones/").text


def test_a_changed_cookie_is_not_a_phone(phone: Browser, worker: User) -> None:
    browser = phone(worker)
    browser.cookies["lantern_phone"] = f"{Phone.objects.get().pk}:forged"
    body = {"records": [], "sentAt": "2027-01-19T22:00:00Z"}
    assert browser.post("/api/sync", body, content_type="application/json").status_code == 403


def test_only_supervisors_of_the_worker(
    phone: Browser,
    signed_in: Browser,
    worker: User,
    staff: StaffFactory,
    other_program: Program,
) -> None:
    phone(worker)
    page = f"/phones/{Phone.objects.get().pk}/"
    assert signed_in(worker).post(page, {"action": "block"}).status_code == 403
    stranger = signed_in(staff(Role.PROGRAM_MANAGER, other_program))
    assert stranger.post(page, {"action": "block"}).status_code == 404
