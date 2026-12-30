import pytest

from lantern.organization.models import User

PASSWORD = "a warm cup of tea"


@pytest.fixture(autouse=True)
def fast_passwords(settings: object) -> None:
    """Argon2 is slow on purpose. Only the tests about passwords need it."""
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]


@pytest.fixture
def user(db: None) -> User:
    return User.objects.create_user("rosa", PASSWORD, display_name="Rosa Lind")
