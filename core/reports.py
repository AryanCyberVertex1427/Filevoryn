"""Aggregate-only CSV reports. Never serialize names, paths or timestamps."""
import csv
import io
from pathlib import Path
from uuid import uuid4

STATUSES = frozenset("""
REGISTERED ALREADY_REGISTERED UNCHANGED MODIFIED NOT_REGISTERED NOT_SEEN_IN_SCAN
ACCESS_DENIED FILE_NOT_FOUND KEY_UNAVAILABLE FILE_ERROR DATABASE_ERROR
BASELINE_AUTHENTICATION_FAILED SKIPPED ACCESS_DENIED_OR_IO_ERROR
""".split())


def batch_totals(counts):
    if not counts or not counts.keys() <= STATUSES:
        raise ValueError("Unrecognized or empty report")
    return sorted(counts.items())


def activity_totals(rows):
    if not rows:
        raise ValueError("No history")
    totals = [0, 0, 0]
    for _, added, changed, absent in rows:
        for index, value in enumerate((added, changed, absent)):
            if type(value) is not int or not 0 <= value <= 2000:
                raise ValueError("Unexpected activity count")
            totals[index] += value
    return list(zip(("ADDED", "CHANGED", "NO_LONGER_SEEN"), totals))


def _destination(directory):
    from core.database import BASE_DIR
    from core.hasher import check_selection

    folder = Path(directory).absolute()
    check_selection(folder)
    if not folder.is_dir():
        raise NotADirectoryError("Choose an existing folder")
    for parent in (folder, *folder.parents):
        if parent == BASE_DIR:
            raise PermissionError("Choose a folder outside Filevoryn")
        try:
            (parent / ".git").lstat()
        except FileNotFoundError:
            continue
        raise PermissionError("Choose a folder outside Git working trees")
    return folder


def export(directory, kind, data):
    if kind == "activity":
        rows = activity_totals(data)
    elif kind in ("registration", "verification"):
        rows = batch_totals(data)
    else:
        raise ValueError("Unknown report")
    stream = io.StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow(("Report", "Status", "Count"))
    for label, count in rows:
        if type(count) is not int or count < 0:
            raise ValueError("Invalid count")
        writer.writerow((kind, label, count))
    path = _destination(directory) / f"Filevoryn-{kind}-{uuid4().hex[:10]}.csv"
    with path.open("x", encoding="utf-8-sig", newline="") as target:
        target.write(stream.getvalue())
    return path
