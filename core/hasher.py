"""Filevoryn - File integrity hashing module."""

import hashlib
import os
import stat
from pathlib import Path


CHUNK_SIZE = 1024 * 1024  # 1 MB


def _linked(info):
    # A hard link can give a private file another name outside its folder.
    if stat.S_ISREG(info.st_mode) and info.st_nlink != 1:
        return True
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def _private(path):
    from core import database, key_manager

    if any(part.casefold() in (".git", ".venv") for part in path.parts):
        return True
    return any(path == d or d in path.parents for d in (
        database.DATA_DIR, key_manager.KEY_DIR.parent,
        database.BASE_DIR / ".venv", database.BASE_DIR / ".git"
    ))


def check_selection(path):
    """Reject protected paths before baseline lookup, even for deleted files."""
    path = path.absolute()
    if _private(path) or ".." in path.parts:
        raise PermissionError("Protected path")
    if os.name == "nt" and (path.drive.startswith("\\") or ":" in str(path)[len(path.drive):]):
        raise PermissionError("Unsupported path")
    try:
        for parent in reversed(path.parents):
            if _linked(parent.lstat()):
                raise PermissionError("Linked folder")
        if _linked(path.lstat()):
            raise PermissionError("Linked file")
    except FileNotFoundError:
        return
    if path.resolve(strict=True) != path:
        raise PermissionError("Indirect path")


def _snapshot(info):
    if _linked(info):
        raise PermissionError("Linked file")
    if not stat.S_ISREG(info.st_mode):
        raise OSError("Expected a regular file")
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns


def calculate_sha256(file_path: str | Path) -> str:
    """Calculate the SHA-256 fingerprint of a file."""

    path = Path(file_path)
    sha256 = hashlib.sha256()

    # Best effort only. Metadata checks cannot guarantee an atomic snapshot.
    check_selection(path)
    initial = _snapshot(path.lstat())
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
                or _snapshot(path.lstat()) != initial):
            raise OSError("File changed during reading")

    return sha256.hexdigest()