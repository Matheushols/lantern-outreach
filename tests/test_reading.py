import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from lantern.migration.models import ImportBatch, StagingRow
from lantern.migration.reading import Unreadable, read_table
from lantern.organization.models import Program, Role, User
from tests.conftest import Browser, StaffFactory


@pytest.mark.parametrize(
    ("content", "name"),
    [
        ("Date,Who\n2025-01-02,José\n".encode(), "José"),
        ("\ufeffDate;Who\r\n2025-01-02;José\r\n".encode(), "José"),
        ("Date\tWho\n2025-01-02\tJosé".encode("cp1252"), "José"),
        (b'Date,Who\n2025-01-02,"Smith, John"\n', "Smith, John"),
    ],
)
def test_reads_what_spreadsheets_write(content: bytes, name: str) -> None:
    columns, rows = read_table(content)
    assert columns == ["Date", "Who"]
    assert rows == [(2, {"Date": "2025-01-02", "Who": name})]


def test_rows_keep_the_number_of_the_spreadsheet() -> None:
    _, rows = read_table(b"Date,Who\n1,a\n,\n3\n")
    assert rows == [(2, {"Date": "1", "Who": "a"}), (4, {"Date": "3", "Who": ""})]


@pytest.mark.parametrize(
    "content", [b"", b"Date,Date\n1,2", b"Date,\n1,2", b"Date\n", b"PK\x03\x04\x00", b"A,B\n1,2,3"]
)
def test_refuses_what_is_not_a_table(content: bytes) -> None:
    with pytest.raises(Unreadable):
        read_table(content)


def test_uploads_a_file(
    signed_in: Browser, manager: User, program: Program, staff: StaffFactory, other_program: Program
) -> None:
    file = SimpleUploadedFile("2025.csv", b"Zone,Date\nHarbor,2025-01-02\n")
    page = signed_in(manager).post("/imports/", {"program": program.pk, "file": file}, follow=True)
    assert StagingRow.objects.get().cells() == ["Harbor", "2025-01-02"]
    assert "Harbor" in page.text
    stranger = signed_in(staff(Role.PROGRAM_MANAGER, other_program))
    assert stranger.get(f"/imports/{ImportBatch.objects.get().pk}/").status_code == 404
