"""Filevoryn - Windows DPAPI key management."""

import os
import stat
from pathlib import Path
from tempfile import NamedTemporaryFile

import win32crypt

from core.security import generate_secret_key, KEY_SIZE


KEY_DIR = Path(os.environ["LOCALAPPDATA"]) / "Filevoryn" / "main"
KEY_PATH = KEY_DIR / "authentication.key"

UI_FORBIDDEN = 0x01


def protect_key(key: bytes) -> bytes:
    """Protect a secret key using Windows DPAPI."""

    if not isinstance(key, bytes) or len(key) != KEY_SIZE:
        raise ValueError("Invalid secret key.")

    return win32crypt.CryptProtectData(
        key,
        "Filevoryn Authentication Key",
        None,
        None,
        None,
        UI_FORBIDDEN
    )


def unprotect_key(protected_key: bytes) -> bytes:
    """Retrieve a DPAPI-protected secret key."""

    if not protected_key:
        raise ValueError("Empty protected key.")

    _, key = win32crypt.CryptUnprotectData(
        protected_key,
        None,
        None,
        None,
        UI_FORBIDDEN
    )

    if len(key) != KEY_SIZE:
        raise ValueError("Invalid recovered key.")

    return key


MAX_BLOB = 65536


def _reject_link(info):
    if (stat.S_ISLNK(info.st_mode)
            or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
        raise OSError("Linked key storage is unsupported.")


def _folders(create=False):
    # Inspect each application-owned directory before descending into it.
    for folder in (KEY_DIR.parent, KEY_DIR):
        if create:
            folder.mkdir(exist_ok=True)
        info = folder.lstat()
        _reject_link(info)
        if not stat.S_ISDIR(info.st_mode):
            raise OSError("Invalid key folder.")


def _blob_info(path):
    info = path.lstat()
    _reject_link(info)
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise OSError("Expected a single regular key file.")
    if not 0 < info.st_size <= MAX_BLOB:
        raise ValueError("Invalid protected key size.")
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns


def create_key() -> bytes:
    """Create a protected key without replacing an existing key."""

    _folders(create=True)
    try:
        KEY_PATH.lstat()
    except FileNotFoundError:
        pass
    else:
        raise FileExistsError("Authentication key already exists.")

    key = generate_secret_key()
    protected_key = protect_key(key)

    temp_path = None

    try:
        with NamedTemporaryFile(
            dir=KEY_DIR,
            delete=False
        ) as temp_file:

            temp_path = Path(temp_file.name)
            temp_file.write(protected_key)
            temp_file.flush()
            os.fsync(temp_file.fileno())

        # Windows refuses to rename over an existing file.
        _folders()
        _blob_info(temp_path)
        temp_path.rename(KEY_PATH)

    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)

    return key


def load_key() -> bytes:
    """Load the existing protected authentication key."""

    _folders()
    before = _blob_info(KEY_PATH)
    with KEY_PATH.open("rb") as source:
        protected_key = source.read(MAX_BLOB + 1)
    _folders()
    if len(protected_key) != before[2] or _blob_info(KEY_PATH) != before:
        raise OSError("Key file changed while reading.")

    return unprotect_key(protected_key)