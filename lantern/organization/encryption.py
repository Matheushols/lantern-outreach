"""Encryption of the few fields that must stay unreadable in a stolen backup."""

from functools import cache

from cryptography.fernet import Fernet
from django.conf import settings


@cache
def _cipher(key: str) -> Fernet:
    return Fernet(key)


def encrypt(text: str) -> str:
    return _cipher(settings.NOTES_KEY).encrypt(text.encode()).decode()


def decrypt(text: str) -> str:
    return _cipher(settings.NOTES_KEY).decrypt(text.encode()).decode()
