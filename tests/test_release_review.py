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
