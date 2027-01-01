"""Local preflight for the Git index and optionally all ancestors of HEAD."""
import argparse
from hashlib import sha256
from collections import Counter
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
# Review every path addition explicitly, including tests and artwork.
ALLOWED = frozenset(b"""
.gitignore
README.md
SECURITY.md
assets/filevoryn-halo.png
assets/filevoryn-waves.png
assets/shield.ico
assets/shield.png
assets/gallery/monitor.webp
assets/gallery/folder.webp
assets/gallery/modified.webp
assets/gallery/unchanged.webp
assets/gallery/dashboard.webp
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


ARTWORK = {
    b"assets/gallery/monitor.webp": "205c3819b6d35740a3dd6bf75b64462e86051c2d497000e04305085af990523d",
    b"assets/gallery/folder.webp": "809919e2ff9d113467a21329d0b533ea71726fcd8243b8c0c6fcdc222094bf47",
    b"assets/gallery/modified.webp": "15e98a8692a984af24d782a402413e9e13658af39b10a8e63b61a893a416c967",
    b"assets/gallery/unchanged.webp": "e474aac321e7c07a424aa5dc72c0f47d83583735b2149b9ef54023daea3d960d",
    b"assets/gallery/dashboard.webp": "ee0a0b713bf45f0f226829ac61ab0d9f8d91a1cca628c8e47164bbab35ba1b55",
    b'assets/filevoryn-halo.png': "da7e00c111c6f07e8acc991f0cfc3dc8671ed351ab35a49c34d6e7f025c828dc",
    b'assets/filevoryn-waves.png': "13ec4e282d0cf8d5370538c8e79eea0c21b79603d5489c8179c7c2bc7a13ae6b",
    b'assets/shield.ico': "9e657844138368fb883b7de5ddd7bd7000e342c49880900220d38177779e5ef9",
    b'assets/shield.png': "9d641e50ab0eef71984544e19adf9af4e82601d9d48899418eae9c55d46220aa",
}

NOREPLY = re.compile(rb"(?:[0-9]+[+])?[a-z0-9-]+@users[.]noreply[.]github[.]com", re.I)


def review_commit(raw):
    """Return categories only. Never echo names, addresses or messages."""
    headers, sep, message = raw.partition(b"\n\n")
    if not sep:
        raise ValueError("Missing commit separator")
    for role in (b"author", b"committer"):
        lines = [line for line in headers.splitlines() if line.startswith(role + b" ")]
        if len(lines) != 1:
            raise ValueError("Missing or ambiguous identity")
        identity = re.fullmatch(rb"([^<>]*) <([^<>]*)> -?[0-9]+ [+-][0-9]{4}",
                                lines[0][len(role)+1:])
        if not identity:
            raise ValueError("Unexpected identity format")
        name, email = identity.groups()
        if not NOREPLY.fullmatch(email):
            yield role.decode() + " email outside GitHub noreply format"
        if SIGNALS.search(name):
            yield "possible personal detail in display name"
    if SIGNALS.search(message):
        yield "possible personal detail or credential in commit message"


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
        if sha256(data).hexdigest() != ARTWORK.get(path):
            return "artwork differs from reference - review pixels and metadata"
        return None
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
        if args.history:
            for commit in git("rev-list", "HEAD").splitlines():
                issues.update(review_commit(git("cat-file", "commit", commit.decode("ascii"))))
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
    print("Review names, timestamps, artwork and extra headers manually. Other refs and untracked files excluded.")
    return int(bool(issues))


if __name__ == "__main__":
    raise SystemExit(main())
