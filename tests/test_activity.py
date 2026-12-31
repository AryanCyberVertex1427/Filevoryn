import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch
from concurrent.futures import Future
from core import activity, database
from ui.monitor_view import Monitor


class ActivityTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.object(database, "DATA_DIR", self.folder))
        self.monitor = Monitor(Mock())
        self.monitor.root = self.folder
        self.monitor.previous = {}

    def change(self):
        future = Future()
        future.set_result(({"private-name.txt": (1, 2, 3, 4)}, 0))
        self.monitor.poll(future)

    def test_default(self):
        self.change()
        self.assertEqual(list(self.folder.iterdir()), [])
        self.monitor.app.title.assert_called_once_with("Filevoryn | 1 file events detected")

    def test_counts_only(self):
        self.monitor.save_counts = True
        self.change()
        self.assertEqual(activity.summaries()[0][1:], (1, 0, 0))
        for file in self.folder.iterdir():
            self.assertNotIn(b"private-name", file.read_bytes())
        self.assertFalse(Monitor(Mock()).save_counts)

    def test_unknown_kind(self):
        with self.assertRaises(ValueError):
            activity.record(["private-name.txt"])

    def test_limit(self):
        with patch.object(activity, "LIMIT", 2):
            for kind in activity.KINDS:
                activity.record([kind])
        self.assertEqual(len(activity.summaries()), 2)

    def test_delete(self):
        baseline = self.folder / "filevoryn.db"
        baseline.write_bytes(b"untouched")
        activity.record(["Changed"])
        activity.erase()
        self.assertEqual(activity.summaries(), [])
        self.assertEqual(baseline.read_bytes(), b"untouched")

    def test_save_error(self):
        self.monitor.save_counts = True
        with patch.object(activity, "record", side_effect=OSError):
            self.change()
        self.assertFalse(self.monitor.save_counts)
        self.assertTrue(self.monitor.history_error)
        self.assertTrue(self.monitor.previous)
