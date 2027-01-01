"""Local preflight for the Git index and optionally all ancestors of HEAD."""
import argparse
from collections import Counter
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
# Review every path addition explicitly, including tests and artwork.
ALLOWED = frozenset(b"""
.gitignore
assets/filevoryn-halo.png
assets/filevoryn-waves.png
assets/shield.ico
assets/shield.png
core/__init__.py
core/activity.py
core/batch.py
core/database.py
core/hasher.py
core/key_manager.py
core/monitor.py
core/reports.py
core/security.py
core/verifier.py
main.py
requirements.txt
tests/test_activity.py
tests/test_batch.py
tests/test_database.py
tests/test_hasher.py
tests/test_key_manager.py
tests/test_monitor.py
tests/test_release_review.py
tests/test_reports.py
tests/test_security.py
tests/test_stable_read.py
tests/test_storage_guards.py
tests/test_verifier.py
tools/review_release.py
ui/__init__.py
ui/activity_view.py
ui/batch_view.py
ui/dashboard.py
ui/monitor_view.py
ui/report_view.py
""".split())
SIGNALS = re.compile(
    rb"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----|github_pat_[A-Za-z0-9_]{20,}"
    rb"|gh[pousr]_[a-zA-Z0-9]{30,}|AKIA[A-Z0-9]{16}"
    rb"|[A-Za-z]:[\\/]+Users[\\/]+|/(?:home|Users)/[^/\s]+/"
    rb"|[\w.+-]+@[\w.-]+\.[a-z]{2,}"
    rb"""|(?:password|api_key|access_token|secret_key)\s*[:=]\s*["'][^"'\r\n]{8,}""",
    re.I,
)


def git(*args):
    return subprocess.check_output(["git", "--no-replace-objects", *args],
                                   cwd=ROOT, stderr=subprocess.DEVNULL)


def inspect(mode, path, read):
    if mode != b"100644":
        return "unexpected file mode or link"
    if path not in ALLOWED:
        return "unreviewed path"
    data = read()
    if path.startswith(b"assets/"):
        return None  # Artwork needs a separate visual and metadata review.
    if b"\0" in data:
        return "binary content in text file"
    if SIGNALS.search(data):
        return "possible credential or personal detail"
    return None


def entries(history):
    for line in git("ls-files", "--stage", "-z").split(b"\0"):
        if line:
            meta, path = line.split(b"\t", 1)
            mode, oid, stage = meta.split()
            if stage != b"0":
                raise ValueError("Unmerged index")
            yield mode, path, oid
    if history:
        if git("rev-parse", "--is-shallow-repository").strip() != b"false":
            raise ValueError("Incomplete history")
        for commit in git("rev-list", "HEAD").splitlines():
            for line in git("ls-tree", "-rz", commit.decode("ascii")).split(b"\0"):
                if line:
                    meta, path = line.split(b"\t", 1)
                    mode, _, oid = meta.split()
                    yield mode, path, oid


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--history", action="store_true")
    args = parser.parse_args()
    issues = Counter()
    try:
        unique = set(entries(args.history))
        if not unique:
            raise ValueError("Empty review")
        for mode, path, oid in sorted(unique):
            reason = inspect(mode, path, lambda: git("cat-file", "blob", oid.decode("ascii")))
            if reason:
                issues[reason] += 1
    except (OSError, subprocess.CalledProcessError, ValueError):
        print("STOP: Git review incomplete. Check repository, conflicts and history.")
        return 2
    print("Scope: index" + (" and HEAD ancestry" if args.history else " only"))
    for reason, count in issues.items():
        print("STOP:", reason, count)
    if not issues:
        print("No selected indicators found. Manual review still required.")
    print("Excluded: commit metadata, image contents, other refs and untracked files.")
    return int(bool(issues))


if __name__ == "__main__":
    raise SystemExit(main())
