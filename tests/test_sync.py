from concurrent.futures import ThreadPoolExecutor

import pytest
from django.db import connection
from django.test import Client
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from lantern.organization.models import Role, User
from lantern.outreach.content import EncounterData
from lantern.outreach.models import Encounter
from lantern.outreach.sync import store
from tests.conftest import Browser, ContentFactory, StaffFactory, seal


def send(browser: Client, *records: object, **extra: object) -> dict[str, str]:
    response = browser.post(
        "/api/sync", {"records": records, **extra}, content_type="application/json"
    )
    assert response.status_code == 200, response.text
    return {result["id"]: result["status"] for result in response.json()["results"]}


def test_f05_the_same_batch_three_times_counts_once(
    signed_in: Browser, worker: User, content: ContentFactory
) -> None:
    browser = signed_in(worker)
    batch = [seal(content()) for _ in range(5)]
    for _ in range(3):
        assert set(send(browser, *batch).values()) == {"saved"}
    assert Encounter.objects.count() == 5


def test_a_record_sealed_again_is_still_the_same(
    signed_in: Browser, worker: User, content: ContentFactory
) -> None:
    record = content(note="Blue tent")
    for _ in range(2):
        assert send(signed_in(worker), seal(record)) == {record["id"]: "saved"}
    assert Encounter.objects.count() == 1


@settings(
    max_examples=25, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture]
)
@given(order=st.lists(st.integers(0, 4), min_size=1, max_size=20))
def test_f05_any_order_and_repetition(
    order: list[int], worker: User, content: ContentFactory
) -> None:
    Encounter.objects.all().delete()
    records = [EncounterData.read(content(note=str(number))) for number in range(5)]
    for number in order:
        store(records[number], worker)
    assert Encounter.objects.count() == len(set(order))


@pytest.mark.django_db(transaction=True)
def test_the_same_record_at_the_same_moment(worker: User, content: ContentFactory) -> None:
    data = EncounterData.read(content())

    def attempt(_: int) -> None:
        store(data, worker)
        connection.close()

    with ThreadPoolExecutor(8) as threads:
        list(threads.map(attempt, range(8)))
    assert Encounter.objects.count() == 1


def test_f07_the_original_survives_a_record_with_the_same_identifier(
    signed_in: Browser, worker: User, content: ContentFactory
) -> None:
    browser = signed_in(worker)
    original = content(note="original")
    send(browser, seal(original))
    assert send(browser, seal({**original, "note": "other"})).get(original["id"]) != "saved"
    assert Encounter.objects.get().note == "original"


def test_a_record_of_a_colleague_is_not_attributed_to_whoever_sends_it(
    signed_in: Browser, staff: StaffFactory, content: ContentFactory, worker: User
) -> None:
    record = content(recordedBy=worker.pk)
    colleague = signed_in(staff(Role.OUTREACH_WORKER))
    assert send(colleague, seal(record)).get(record["id"]) != "saved"
    assert not Encounter.objects.exists()


def test_a_correction_does_not_disturb_a_late_repetition(
    signed_in: Browser, worker: User, content: ContentFactory
) -> None:
    record = seal(content(note="first"))
    send(signed_in(worker), record)
    Encounter.objects.update(note="corrected")
    assert set(send(signed_in(worker), record).values()) == {"saved"}
    assert Encounter.objects.get().note == "corrected"


@pytest.mark.parametrize("body", ["", "[]", "{}", '{"records": [1]}', '{"records": 5}'])
def test_malformed_requests(signed_in: Browser, worker: User, body: str) -> None:
    response = signed_in(worker).post("/api/sync", body, content_type="application/json")
    assert response.status_code == 400


def test_requires_signing_in_and_protects_against_forgery(worker: User) -> None:
    assert Client().post("/api/sync").status_code == 401
    browser = Client(enforce_csrf_checks=True)
    browser.force_login(worker)
    assert browser.post("/api/sync", {}, content_type="application/json").status_code == 403
