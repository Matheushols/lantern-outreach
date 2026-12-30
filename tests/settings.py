"""Settings for tests: the real ones, with throwaway secrets and a throwaway database."""

import os
import tempfile
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

os.environ.setdefault("DJANGO_SECRET_KEY", "only-for-tests")
os.environ.setdefault("NOTES_KEY", "b25seS1mb3ItdGVzdHMtb25seS1mb3ItdGVzdHMtISE=")
os.environ.setdefault("DATABASE_URL", "postgres://lantern:test@127.0.0.1:55432/lantern")

if "SEALING_KEY_FILE" not in os.environ:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
    # The processes that run tests in parallel inherit the variable and share the key.
    folder = tempfile.TemporaryDirectory(prefix="lantern-tests-")
    Path(folder.name, "sealing-key.pem").write_bytes(pem)
    os.environ["SEALING_KEY_FILE"] = str(Path(folder.name, "sealing-key.pem"))

from lantern.settings import *  # noqa: F403

ALLOWED_HOSTS = ["localhost", "testserver"]
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}
WHITENOISE_AUTOREFRESH = True
