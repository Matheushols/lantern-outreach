"""The key pair that protects records on the phones. The private half never leaves the server."""

import json
from base64 import b64decode, b64encode
from collections.abc import Mapping
from functools import cache
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.asymmetric.padding import MGF1, OAEP
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPrivateKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.hashes import SHA256
from cryptography.hazmat.primitives.serialization import (
    Encoding,
    PublicFormat,
    load_pem_private_key,
)
from django.conf import settings

OAEP_PADDING = OAEP(mgf=MGF1(SHA256()), algorithm=SHA256(), label=None)


class CannotOpen(Exception):
    """The envelope was changed, swapped or sealed for another key."""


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


def open_sealed(envelope: Mapping[str, object]) -> object:
    """Returns the content of an envelope, after checking that it belongs to its identifier."""
    key = _private_key(settings.SEALING_KEY_FILE)
    try:
        identifier = str(envelope["id"])
        iv, content, wrapped_key = (
            b64decode(str(envelope[part]), validate=True)
            for part in ("iv", "content", "wrappedKey")
        )
        content_key = key.decrypt(wrapped_key, OAEP_PADDING)
        opened: object = json.loads(AESGCM(content_key).decrypt(iv, content, identifier.encode()))
    except (KeyError, ValueError, InvalidTag) as error:
        raise CannotOpen from error
    if not isinstance(opened, dict) or opened.get("id") != identifier:
        raise CannotOpen
    return opened
