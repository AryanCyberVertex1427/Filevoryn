"""Bounded, on-demand scans. Results are local and registration is per file."""
import os
import stat
from pathlib import Path

from core import database, key_manager, verifier

LIMIT = 1000


def _linked(info):
    # A hard link can give a private file another name outside its folder.
    if stat.S_ISREG(info.st_mode) and info.st_nlink != 1:
        return True
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def _private(path):
    if any(part.casefold() in (".git", ".venv") for part in path.parts):
        return True
    return any(path == d or d in path.parents for d in (
        database.DATA_DIR, key_manager.KEY_DIR.parent,
        database.BASE_DIR / ".venv", database.BASE_DIR / ".git"
    ))


def scan(paths, *, folder=False, register=False):
    """Inspect at most LIMIT entries. Never replace an existing baseline."""
    pending = [(Path(p).absolute(), folder) for p in paths]
    if not pending or len(pending) > LIMIT or (folder and len(pending) != 1):
        raise ValueError("Invalid selection size")
    root = pending[0][0]
    results = {}
    files = []
    seen = set()
    complete = True
    while pending:
        path, allow_dir = pending.pop()
        if path in seen:
            continue
        seen.add(path)
        try:
            info = path.lstat()
            if _linked(info) or _private(path) or path.resolve(strict=True) != path:
                results[path] = "SKIPPED"
            elif allow_dir and stat.S_ISDIR(info.st_mode):
                with os.scandir(path) as entries:
                    for entry in entries:
                        if len(seen) + len(pending) >= LIMIT:
                            raise ValueError("Selection exceeds limit")
                        pending.append((Path(entry.path), True))
                continue
            elif stat.S_ISREG(info.st_mode):
                files.append(path)
                continue
            else:
                results[path] = "SKIPPED"
        except FileNotFoundError:
            results[path] = "FILE_NOT_FOUND"
        except OSError:
            results[path] = "ACCESS_DENIED_OR_IO_ERROR"
        if results[path] in ("SKIPPED", "FILE_NOT_FOUND", "ACCESS_DENIED_OR_IO_ERROR"):
            complete = False

    # Finish enumeration before writing any records for an oversized folder.
    action = verifier.register_file if register else verifier.verify_file
    for path in files:
        try:
            info = path.lstat()
            if _linked(info) or not stat.S_ISREG(info.st_mode) or path.resolve(strict=True) != path:
                results[path] = "SKIPPED"
                complete = False
                continue
            results[path] = action(path)
        except OSError:
            results[path] = "ACCESS_DENIED_OR_IO_ERROR"
            complete = False

    if folder and complete and not register:
        # Never open a path supplied by the database. Authenticate absent entries.
        with database._connection("ro") as conn:
            for (name,) in conn.execute("SELECT file_path FROM baselines"):
                if not isinstance(name, str):
                    raise database.BaselineAuthenticationError("Invalid file path")
                candidate = Path(name)
                if root not in candidate.parents or candidate in results:
                    continue
                if len(results) >= LIMIT:
                    raise ValueError("Too many results")
                results[candidate] = database.authenticate_stored_path(conn, name)
    return results
