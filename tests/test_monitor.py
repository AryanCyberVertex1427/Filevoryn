from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch, Mock
from concurrent.futures import Future

from core.monitor import snapshot, changes
from ui.monitor_view import Monitor


class MonitorTests(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.file = self.root / "note.txt"
        self.file.write_text("one")
        self.before = snapshot(self.root)[0]

    def diff(self):
        return list(changes(self.before, snapshot(self.root)[0]))

    def test_quiet(self):
        self.assertEqual(self.diff(), [])

    def test_nested(self):
        child = self.root / "child"
        child.mkdir()
        (child / "new").write_text("two")
        self.assertEqual(self.diff(), [("Added", str(Path("child") / "new"))])

    def test_edit(self):
        self.file.write_text("updated")
        self.assertEqual(self.diff(), [("Changed", self.file.name)])

    def test_rename(self):
        self.file.rename(self.root / "other")
        self.assertCountEqual(self.diff(), [("No longer seen", self.file.name), ("Added", "other")])

    def test_limit(self):
        with patch("core.monitor.LIMIT", 1), self.assertRaises(ValueError):
            snapshot(self.root)

    def test_missing_root(self):
        with self.assertRaises(FileNotFoundError):
            snapshot(self.root / "absent")

    def test_protected(self):
        with patch("core.monitor._private", return_value=True), self.assertRaises(ValueError):
            snapshot(self.root)

    def test_stop(self):
        app = Mock()
        monitor = Monitor(app)
        monitor.root = self.root
        monitor.previous = self.before
        result = Future()
        result.set_result(({}, 0))
        monitor.poll(result)
        self.assertEqual(monitor.unread, 1)
        monitor.switch()
        app.after_cancel.assert_called_once()
        self.assertIsNone(monitor.root)

    def test_bound(self):
        monitor = Monitor(Mock())
        for n in range(250):
            monitor.event(str(n))
        self.assertEqual(len(monitor.history), 200)

    def test_stop_ends_history_consent(self):
        monitor = Monitor(Mock())
        monitor.root = self.root
        monitor.save_counts = True
        monitor.switch()
        self.assertFalse(monitor.save_counts)

    def test_scan_failure_ends_history_consent(self):
        monitor = Monitor(Mock())
        monitor.root = self.root
        monitor.save_counts = True
        failed = Future()
        failed.set_exception(OSError())
        monitor.poll(failed)
        self.assertFalse(monitor.save_counts)

    def test_next_folder_does_not_inherit_recording(self):
        monitor = Monitor(Mock())
        monitor.root = self.root
        monitor.save_counts = True
        monitor.switch()
        initial = Future()
        initial.set_result(({}, 0))
        monitor.app.executor.submit.return_value = initial
        with patch("ui.monitor_view.filedialog.askdirectory", return_value=str(self.root / "next")):
            monitor.switch()
        changed = Future()
        changed.set_result((self.before, 0))
        with patch("ui.monitor_view.activity.record") as record:
            monitor.poll(changed)
            record.assert_not_called()
        self.assertEqual(monitor.previous, self.before)

    def test_skip_hard_linked_files(self):
        (self.root / "alias").hardlink_to(self.file)
        self.assertEqual(snapshot(self.root), ({}, 2))

    def test_skip_nested_git_metadata(self):
        folder = self.root / ".git"
        folder.mkdir()
        (folder / "config").write_bytes(b"local")
        self.assertEqual(snapshot(self.root), (self.before, 1))
        with self.assertRaises(ValueError):
            snapshot(folder)
