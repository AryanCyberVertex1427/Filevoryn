from unittest import TestCase
from tools.review_release import inspect


class ReleaseReviewTests(TestCase):
    def test_expected_source(self):
        self.assertIsNone(inspect(b"100644", b"main.py", lambda: b"pass"))

    def test_private_or_unknown_path(self):
        for path in (b"data/filevoryn.db", b"core/copy.py", b"tests/report.csv",
                     b"assets/extra.png", b".env", b"notes.patch"):
            self.assertTrue(inspect(b"100644", path, self.fail))

    def test_links_and_submodules(self):
        for mode in (b"120000", b"160000"):
            self.assertTrue(inspect(mode, b"main.py", self.fail))

    def test_sensitive_text(self):
        for value in (b"C:" + b"/Users/example", b"someone" + b"@example.org",
                      b"ghp_" + b"x" * 36, b"password=" + b"'abcdefgh'",
                      b"-----BEGIN " + b"PRIVATE KEY-----"):
            self.assertTrue(inspect(b"100644", b"main.py", lambda: value))

    def test_binary_source(self):
        self.assertTrue(inspect(b"100644", b"main.py", lambda: b"data\0"))


class MetadataTests(TestCase):
    def review(self, author=b"demo", committer=b"demo", message=b"update"):
        from tools.review_release import review_commit
        suffix = b"@" + b"users.noreply.github.com"
        def line(role, user):
            address = user if b"@" in user else user + suffix
            return role + b" Example <" + address + b"> 123 +0000"
        raw = line(b"author", author) + b"\n" + line(b"committer", committer)
        return list(review_commit(raw + b"\n\n" + message))

    def test_noreply(self):
        self.assertEqual(self.review(author=b"123+demo"), [])

    def test_personal_email_redacted(self):
        address = b"hidden" + b"@example.org"
        findings = self.review(author=address, committer=address)
        self.assertEqual(len(findings), 2)
        self.assertNotIn("hidden", str(findings))

    def test_domain_suffix(self):
        self.assertTrue(self.review(committer=b"demo" + b"@users.noreply.github.com.invalid"))

    def test_message_signal(self):
        self.assertTrue(self.review(message=b"contact " + b"me" + b"@example.org"))

    def test_changed_artwork(self):
        self.assertTrue(inspect(b"100644", b"assets/shield.ico", lambda: b"changed"))

    def test_reference_artwork(self):
        from tools.review_release import ARTWORK, ROOT
        for path in ARTWORK:
            self.assertIsNone(inspect(b"100644", path, (ROOT / path.decode()).read_bytes))
