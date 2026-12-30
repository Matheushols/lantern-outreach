from datetime import timedelta

import pyotp
import pytest
from django.contrib.auth.hashers import make_password
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.test import Client
from django.utils import timezone

from lantern import settings as real_settings
from lantern.organization.models import OfficeRole, SignInFailure, User
from tests.conftest import PASSWORD


def sign_in(client: Client, password: str = PASSWORD, **data: str):
    return client.post("/sign-in/", {"username": "rosa", "password": password, **data})


def test_pages_require_signing_in(client: Client) -> None:
    assert client.get("/").headers["Location"] == "/sign-in/?next=/"


def test_signs_in_and_out(client: Client, user: User) -> None:
    assert sign_in(client).headers["Location"] == "/"
    assert "Rosa Lind" in client.get("/").text
    client.post("/sign-out/")
    assert client.get("/").status_code == 302


def test_a_wrong_name_and_a_wrong_password_look_the_same(client: Client, user: User) -> None:
    wrong_password = sign_in(client, "wrong").context["form"].errors
    wrong_name = sign_in(client, username="nobody").context["form"].errors
    assert wrong_password == wrong_name


def test_attempts_are_limited(client: Client, user: User) -> None:
    for _ in range(5):
        sign_in(client, "wrong")
    assert "Too many attempts" in sign_in(client).text

    SignInFailure.objects.update(occurred_at=timezone.now() - timedelta(minutes=16))
    assert sign_in(client).status_code == 302


def test_never_redirects_to_another_site(client: Client, user: User) -> None:
    assert sign_in(client, next="https://evil.example/").headers["Location"] == "/"
    assert sign_in(client, next="/field/").headers["Location"] == "/field/"


def test_passwords_use_argon2_and_refuse_common_ones(settings) -> None:
    settings.PASSWORD_HASHERS = real_settings.PASSWORD_HASHERS
    assert make_password("x").startswith("argon2$argon2id$")
    for weak in ["password1234", "short", "123456789012"]:
        with pytest.raises(ValidationError):
            validate_password(weak)


def test_office_sessions_are_renewed_and_field_sessions_end_with_the_shift(
    client: Client, user: User
) -> None:
    sign_in(client)
    end = client.session.get_expiry_date()
    assert timedelta(hours=13, minutes=59) < end - timezone.now() <= timedelta(hours=14)
    client.get("/")
    assert client.session.get_expiry_date() == end


def test_office_sessions_end_after_30_idle_minutes(client: Client, user: User) -> None:
    enrol(client)
    assert client.session.get_expiry_age() == 1800
    assert "sessionid" in client.get("/").cookies


def enrol(client: Client) -> str:
    """Signs in as an executive for the first time, setting up the second factor."""
    User.objects.update(office_role=OfficeRole.EXECUTIVE)
    assert sign_in(client).headers["Location"] == "/sign-in/code/"
    secret = client.get("/sign-in/code/").context["secret"]
    response = client.post("/sign-in/code/", {"code": pyotp.TOTP(secret).now()})
    assert response.headers["Location"] == "/"
    return secret


def test_office_roles_need_a_second_factor(client: Client, user: User) -> None:
    User.objects.update(office_role=OfficeRole.EXECUTIVE)
    sign_in(client)
    assert client.get("/").status_code == 302, "the password alone opens nothing"

    secret = enrol(client)
    assert client.get("/dashboard/").status_code == 200
    user.refresh_from_db()
    assert secret not in user.second_factor

    client.post("/sign-out/")
    sign_in(client)
    page = client.get("/sign-in/code/")
    assert "secret" not in page.context
    assert client.post("/sign-in/code/", {"code": "000000"}).status_code == 200
    code = pyotp.TOTP(secret).now()
    assert client.post("/sign-in/code/", {"code": code}).status_code == 302
    assert client.get("/dashboard/").status_code == 200


def test_a_code_works_only_once(client: Client, user: User) -> None:
    secret = enrol(client)
    user.refresh_from_db()
    code = pyotp.TOTP(secret).now()
    assert user.accepts_code(code)
    assert not user.accepts_code(code)


def test_wrong_codes_are_limited(client: Client, user: User) -> None:
    secret = enrol(client)
    client.post("/sign-out/")
    sign_in(client)
    for _ in range(5):
        client.post("/sign-in/code/", {"code": "000000"})
    page = client.post("/sign-in/code/", {"code": pyotp.TOTP(secret).now()})
    assert "Too many attempts" in page.text


def test_receiving_an_office_role_ends_a_session_without_second_factor(
    client: Client, user: User
) -> None:
    sign_in(client)
    User.objects.update(office_role=OfficeRole.EXECUTIVE)
    client.get("/")
    assert client.get("/").status_code == 302
