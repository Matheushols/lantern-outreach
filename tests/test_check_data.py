import io

import pytest
from cryptography.fernet import Fernet
from django.core.management import CommandError, call_command

from lantern.casework.models import Case, CaseNote
from lantern.organization.models import User


def test_the_keys_must_belong_to_the_backup(
    case: Case, case_manager: User, settings: object
) -> None:
    CaseNote.write(case, case_manager, "Only for us", restricted=True)
    output = io.StringIO()
    call_command("check_data", stdout=output)
    assert "opens all 1 restricted notes" in output.getvalue()
    assert "1  case note" in output.getvalue()

    settings.NOTES_KEY = Fernet.generate_key().decode()
    with pytest.raises(CommandError, match="NOTES_KEY"):
        call_command("check_data")
