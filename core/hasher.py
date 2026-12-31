"""Filevoryn - File integrity hashing module."""

import hashlib
import os
import stat
from pathlib import Path


CHUNK_SIZE = 1024 * 1024  # 1 MB


def _snapshot(info):
    if not stat.S_ISREG(info.st_mode):
        raise OSError("Expected a regular file")
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns


def calculate_sha256(file_path: str | Path) -> str:
    """Calculate the SHA-256 fingerprint of a file."""

    path = Path(file_path)
    sha256 = hashlib.sha256()

    # Best effort only. Metadata checks cannot guarantee an atomic snapshot.
    initial = _snapshot(path.stat())
    total = 0
    with path.open("rb") as file:
        opened = _snapshot(os.fstat(file.fileno()))
        if opened != initial:
            raise OSError("File changed before reading")
        while chunk := file.read(CHUNK_SIZE):
            sha256.update(chunk)
            total += len(chunk)
            if total > opened[2]:
                raise OSError("File grew during reading")

        if (total != opened[2]
                or _snapshot(os.fstat(file.fileno())) != opened
                or _snapshot(path.stat()) != initial):
            raise OSError("File changed during reading")

    return sha256.hexdigest()