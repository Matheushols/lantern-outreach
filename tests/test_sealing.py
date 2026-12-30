import uuid

import pytest

from lantern.outreach.sealing import CannotOpen, open_sealed
from tests.conftest import seal


def record(note: str = "Blue tent") -> dict[str, object]:
    return {"id": str(uuid.uuid4()), "note": note}


def test_opens_what_was_sealed() -> None:
    content = record("José")
    assert open_sealed(seal(content)) == content


def test_f04_two_records_with_swapped_identifiers_are_refused() -> None:
    first, second = seal(record("first")), seal(record("second"))
    first["id"], second["id"] = second["id"], first["id"]
    for swapped in (first, second):
        with pytest.raises(CannotOpen):
            open_sealed(swapped)


@pytest.mark.parametrize(
    "change",
    [
        {"content": "AAAA"},
        {"content": "not base64!"},
        {"iv": ""},
        {"wrappedKey": "AAAA"},
        {"content": None},
    ],
)
def test_a_changed_envelope_is_refused(change: dict[str, object]) -> None:
    with pytest.raises(CannotOpen):
        open_sealed({**seal(record()), **change})


def test_an_incomplete_envelope_is_refused() -> None:
    with pytest.raises(CannotOpen):
        open_sealed({"id": "1"})
