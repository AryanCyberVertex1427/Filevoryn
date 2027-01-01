import csv
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch
from core.reports import export
from ui.report_view import save_report


class Reports(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(TemporaryDirectory()))

    def test_verification(self):
        path = export(self.folder, "verification", {"MODIFIED": 2, "UNCHANGED": 5})
        with path.open(encoding="utf-8-sig", newline="") as source:
            self.assertEqual(list(csv.reader(source)), [
                ["Report", "Status", "Count"], ["verification", "MODIFIED", "2"],
                ["verification", "UNCHANGED", "5"]])

    def test_activity_omits_times(self):
        path = export(self.folder, "activity", [("private", 1, 1, 0), ("time", 0, 2, 0)])
        text = path.read_text(encoding="utf-8-sig")
        self.assertNotIn("private", text)
        self.assertNotIn("time", text)
        self.assertIn("activity,CHANGED,3", text)

    def test_reject_text(self):
        for field in ("=1", "+1", "-1", "@test", "secret.txt", "a,b"):
            with self.assertRaises(ValueError):
                export(self.folder, "registration", {field: 1})
        self.assertEqual(list(self.folder.iterdir()), [])

    def test_invalid_number(self):
        with self.assertRaises(ValueError):
            export(self.folder, "activity", [("time", "=1", 0, 0)])

    def test_no_overwrite(self):
        with patch("core.reports.uuid4", return_value=Mock(hex="fixed")):
            export(self.folder, "registration", {"REGISTERED": 2})
            with self.assertRaises(FileExistsError):
                export(self.folder, "registration", {"REGISTERED": 3})

    def test_cancel(self):
        with patch("ui.report_view.filedialog.askdirectory", return_value=""), patch("ui.report_view.export") as write:
            save_report(Mock(), Mock(), "activity", [])
            write.assert_not_called()

    def denied(self, folder):
        with self.assertRaises(PermissionError):
            export(folder, "registration", {"REGISTERED": 1})
        self.assertFalse(list(folder.glob("*.csv")))

    def test_project_subfolder(self):
        child = self.folder / "docs"
        child.mkdir()
        with patch("core.database.BASE_DIR", self.folder):
            self.denied(child)

    def test_repository_ancestor(self):
        (self.folder / ".git").mkdir()
        child = self.folder / "notes"
        child.mkdir()
        self.denied(child)

    def test_worktree_marker(self):
        (self.folder / ".git").write_text("gitdir: elsewhere")
        self.denied(self.folder)

    def test_key_directory(self):
        with patch("core.key_manager.KEY_DIR", self.folder / "main"):
            self.denied(self.folder)

    def test_storage_directory(self):
        with patch("core.database.DATA_DIR", self.folder):
            self.denied(self.folder)

    def test_redirected_folder(self):
        with patch("core.hasher._linked", return_value=True):
            self.denied(self.folder)
