from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

import pytest
from django.db import connection
from django.test import Client
from django.utils import timezone
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from lantern.organization.models import Role, User
from lantern.outreach.content import EncounterData
from lantern.outreach.models import Encounter, RejectedRecord
from lantern.outreach.sync import store
from tests.conftest import Browser, ContentFactory, StaffFactory, seal


def send(browser: Client, *records: object, **extra: object) -> dict[str, str]:
    body = {"records": records, "sentAt": timezone.now().isoformat(), **extra}
    response = browser.post("/api/sync", body, content_type="application/json")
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
    assert send(browser, seal({**original, "note": "other"})) == {original["id"]: "rejected"}
    assert Encounter.objects.get().note == "original"
    assert RejectedRecord.objects.get().reason == "Same identifier, different content"


def test_a_record_of_a_colleague_is_not_attributed_to_whoever_sends_it(
    signed_in: Browser, staff: StaffFactory, content: ContentFactory, worker: User
) -> None:
    record = content(recordedBy=worker.pk)
    colleague = signed_in(staff(Role.OUTREACH_WORKER))
    assert send(colleague, seal(record)) == {record["id"]: "rejected"}
    assert not Encounter.objects.exists()


def test_a_correction_does_not_disturb_a_late_repetition(
    signed_in: Browser, worker: User, content: ContentFactory
) -> None:
    record = seal(content(note="first"))
    send(signed_in(worker), record)
    Encounter.objects.update(note="corrected")
    assert set(send(signed_in(worker), record).values()) == {"saved"}
    assert Encounter.objects.get().note == "corrected"


@pytest.mark.parametrize(
    "body", ["", "[]", "{}", '{"records": [1]}', '{"records": 5}', '{"records": []}']
)
def test_malformed_requests(signed_in: Browser, worker: User, body: str) -> None:
    response = signed_in(worker).post("/api/sync", body, content_type="application/json")
    assert response.status_code == 400


def test_requires_signing_in_and_protects_against_forgery(worker: User) -> None:
    assert Client().post("/api/sync").status_code == 401
    browser = Client(enforce_csrf_checks=True)
    browser.force_login(worker)
    assert browser.post("/api/sync", {}, content_type="application/json").status_code == 403


def test_f06_one_invalid_record_does_not_hold_back_the_others(
    signed_in: Browser, worker: User, content: ContentFactory
) -> None:
    records = [content() for _ in range(9)]
    invalid = content(area=999_999, note="Blue tent")
    batch = [seal(record) for record in [*records[:4], invalid, *records[4:]]]
    for _ in range(2):
        answers = send(signed_in(worker), *batch)
        assert answers.pop(invalid["id"]) == "rejected"
        assert list(answers.values()) == ["saved"] * 9
    kept = RejectedRecord.objects.get()
    assert kept.reason == "Unknown area"
    assert "Blue tent" not in str(kept.envelope), "it stays sealed"


def test_f04_a_swapped_record_is_kept_for_review(
    signed_in: Browser, worker: User, content: ContentFactory
) -> None:
    first, second = seal(content()), seal(content())
    first["id"] = second["id"]
    assert send(signed_in(worker), first) == {second["id"]: "rejected"}
    assert not Encounter.objects.exists()


def test_f10_a_wrong_clock_is_corrected_and_both_times_are_kept(
    signed_in: Browser, worker: User, content: ContentFactory
) -> None:
    now, wrong = timezone.now(), timedelta(hours=3)
    on_the_phone = now - timedelta(minutes=30) + wrong
    record = seal(content(recordedAt=on_the_phone.isoformat()))
    for sent_later in (timedelta(), timedelta(seconds=9)):
        sent_at = (now + wrong - sent_later).isoformat()
        assert set(send(signed_in(worker), record, sentAt=sent_at).values()) == {"saved"}
    saved = Encounter.objects.get()
    assert abs(saved.recorded_at - (now - timedelta(minutes=30))) < timedelta(seconds=30)
    assert saved.phone_recorded_at == on_the_phone


def test_a_small_difference_between_clocks_is_left_alone(
    signed_in: Browser, worker: User, content: ContentFactory
) -> None:
    record = content()
    send(
        signed_in(worker),
        seal(record),
        sentAt=(timezone.now() + timedelta(minutes=4)).isoformat(),
    )
    saved = Encounter.objects.get()
    assert saved.recorded_at == datetime.fromisoformat(str(record["recordedAt"]))
    assert saved.phone_recorded_at is None
