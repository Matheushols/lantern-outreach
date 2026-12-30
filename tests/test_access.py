"""A01: each role on each page, as in the table of section 9.2."""

import uuid

import pytest
from django.urls import URLPattern, reverse

from lantern.organization.models import OfficeRole, Role
from lantern.urls import urlpatterns
from tests.conftest import Browser, StaffFactory

PUBLIC = {"health", "sign-in", "sign-in-code", "field", "service-worker", "field-data", "sync"}
EVERYONE = {"home", "sign-out", "change-password"}

ADMINISTRATOR = {OfficeRole.ADMINISTRATOR}
MANAGER = {Role.PROGRAM_MANAGER}
MANAGERS = {Role.CASE_MANAGER, Role.PROGRAM_MANAGER}
PROGRAM_STAFF = {Role.OUTREACH_WORKER, *MANAGERS}
REPORTS = {*PROGRAM_STAFF, OfficeRole.EXECUTIVE}

ALLOWED: dict[str, set[str]] = {
    # Administration
    "administration": ADMINISTRATOR,
    "users": ADMINISTRATOR,
    "new-user": ADMINISTRATOR,
    "user": ADMINISTRATOR,
    "reset-password": ADMINISTRATOR,
    "reset-second-factor": ADMINISTRATOR,
    "listing": ADMINISTRATOR,
    "new-listing-item": ADMINISTRATOR,
    "listing-item": ADMINISTRATOR,
    # Encounters
    "shifts": PROGRAM_STAFF,
    "join-shift": PROGRAM_STAFF,
    "end-shift": PROGRAM_STAFF,
    "shift": PROGRAM_STAFF,
    "encounter": PROGRAM_STAFF,
    "correct-encounter": PROGRAM_STAFF,
    # Supervision
    "phones": MANAGER,
    "block-phone": MANAGER,
    "rejected-records": MANAGER,
    "rejected-record": MANAGER,
    "access-log": MANAGER,
    # Clients
    "clients": PROGRAM_STAFF,
    "client": PROGRAM_STAFF,
    "new-client": MANAGERS,
    "change-client": MANAGERS,
    "share-client": MANAGERS,
    "withdraw-consent": MANAGERS,
    "find-encounters": MANAGERS,
    "link-encounter": MANAGERS,
    "undo-link": MANAGERS,
    "named-encounters": MANAGERS,
    "clients-without-consent": MANAGER,
    "client-without-consent": MANAGER,
    "duplicates": MANAGER,
    "look-for-duplicates": MANAGER,
    "compare": MANAGER,
    "undo-merge": MANAGER,
    # Cases
    "my-day": {Role.CASE_MANAGER},
    "cases": MANAGERS,
    "client-cases": MANAGERS,
    "case": MANAGERS,
    "assign-case": MANAGERS,
    "write-note": MANAGERS,
    "restricted-note": MANAGERS,
    "plan": MANAGERS,
    "finish-task": MANAGERS,
    "reach-goal": MANAGERS,
    "refer": MANAGERS,
    "update-referral": MANAGERS,
    "change-state": MANAGERS,
    # Migration
    "imports": MANAGER,
    "import": MANAGER,
    "undo-import": MANAGER,
    "approve-import": MANAGER,
    "sign-import": MANAGER,
    "map-import": MANAGER,
    # Reports
    "dashboard": REPORTS,
    "reports": REPORTS,
    "freeze-report": MANAGER,
    "frozen-reports": MANAGER,
    "frozen-report": MANAGER,
    "export-report": REPORTS,
    "save-report": REPORTS,
    "saved-report": REPORTS,
    "targets": MANAGERS,
    "new-target": MANAGER,
    "target": MANAGER,
    "new-measure": MANAGER,
}

VALUES = {"kind": "areas", "encounter": uuid.UUID(int=0)}


def address(pattern: URLPattern) -> str:
    converters = pattern.pattern.converters
    values = {
        name: VALUES.get(name)
        or (uuid.UUID(int=0) if type(converter).__name__ == "UUIDConverter" else 999_999)
        for name, converter in converters.items()
    }
    return reverse(pattern.name, kwargs=values)


def test_every_page_is_in_the_table() -> None:
    names = {pattern.name for pattern in urlpatterns}
    assert names == PUBLIC | EVERYONE | ALLOWED.keys()


@pytest.mark.parametrize("role", [*Role.values, *OfficeRole.values])
def test_each_role_on_each_page(role: str, staff: StaffFactory, signed_in: Browser) -> None:
    browser = signed_in(staff(role))
    for pattern in urlpatterns:
        if pattern.name in ALLOWED:
            status = browser.get(address(pattern)).status_code
            expected = {200, 302, 404, 405} if role in ALLOWED[pattern.name] else {403}
            assert status in expected, f"{role} on {pattern.name}"
