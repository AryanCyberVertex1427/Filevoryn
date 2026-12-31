"""Session-only file metadata polling. Never update trusted baselines."""
import os
import stat
from pathlib import Path
from core.batch import LIMIT, _linked, _private


def snapshot(root):
    root = Path(root).absolute()
    pending = [root]
    files = {}
    skipped = 0
    count = 1
    while pending:
        directory = pending.pop()
        info = directory.lstat()
        if (_linked(info) or not stat.S_ISDIR(info.st_mode) or _private(directory)
                or directory.resolve(strict=True) != directory):
            raise ValueError("Choose a regular local folder outside protected storage.")
        with os.scandir(directory) as entries:
            for entry in entries:
                count += 1
                if count > LIMIT:
                    raise ValueError(f"Folder exceeds {LIMIT} entries. Choose a smaller folder.")
                path = directory / entry.name
                info = path.lstat()
                if _linked(info) or _private(path):
                    skipped += 1
                elif stat.S_ISDIR(info.st_mode):
                    pending.append(path)
                elif stat.S_ISREG(info.st_mode):
                    files[str(path.relative_to(root))] = (
                        info.st_size, info.st_mtime_ns, info.st_dev, info.st_ino
                    )
                else:
                    skipped += 1
    return files, skipped


def changes(before, after):
    for name in sorted(before.keys() | after.keys()):
        if name not in before:
            yield "Added", name
        elif name not in after:
            yield "No longer seen", name
        elif before[name] != after[name]:
            yield "Changed", name
