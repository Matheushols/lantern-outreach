"""The key pair that protects records on the phones. The private half never leaves the server."""

from base64 import b64encode
from functools import cache
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.rsa import RSAPrivateKey
from cryptography.hazmat.primitives.serialization import (
    Encoding,
    PublicFormat,
    load_pem_private_key,
)
from django.conf import settings


@cache
def _private_key(file: str) -> RSAPrivateKey:
    key = load_pem_private_key(Path(file).read_bytes(), password=None)
    if not isinstance(key, RSAPrivateKey):
        raise TypeError("SEALING_KEY_FILE must hold an RSA private key")
    return key


def public_key() -> str:
    """What the phone needs to seal a record."""
    key = _private_key(settings.SEALING_KEY_FILE).public_key()
    return b64encode(key.public_bytes(Encoding.DER, PublicFormat.SubjectPublicKeyInfo)).decode()
