import sqlite3
from contextlib import closing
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

    def test_unexpected_history_trigger(self):
        activity.record(["Added"])
        path = self.folder / "monitor-history.sqlite3"
        with closing(sqlite3.connect(path)) as con:
            con.execute("CREATE TRIGGER unexpected AFTER INSERT ON activity "
                        "BEGIN SELECT 1; END")
            for action in (lambda: activity.record(["Changed"]), activity.summaries,
                           activity.erase):
                with self.assertRaises(sqlite3.DatabaseError):
                    action()
            self.assertEqual(con.execute("SELECT COUNT(*) FROM activity").fetchone(), (1,))

    def test_unexpected_history_view(self):
        path = self.folder / "monitor-history.sqlite3"
        with closing(sqlite3.connect(path)) as con:
            con.execute("CREATE VIEW activity AS SELECT 1 AS id")
        with self.assertRaises(sqlite3.DatabaseError):
            activity.summaries()

    def test_retention_uses_secure_delete(self):
        with activity._open("rwc") as con:
            self.assertEqual(con.execute("PRAGMA secure_delete").fetchone(), (1,))

    def test_wrong_table_is_left_intact(self):
        path = self.folder / "monitor-history.sqlite3"
        with closing(sqlite3.connect(path)) as con, con:
            con.execute("CREATE TABLE activity (note TEXT)")
            con.execute("INSERT INTO activity VALUES ('keep')")
        for action in (activity.erase, activity.summaries,
                       lambda: activity.record(["Added"])):
            with self.assertRaises(sqlite3.DatabaseError):
                action()
        with closing(sqlite3.connect(path)) as con:
            self.assertEqual(con.execute("SELECT note FROM activity").fetchall(), [("keep",)])

    def test_invalid_history_is_not_coerced(self):
        activity.record(["Added"])
        for column, value in (("added", "invalid"), ("changed", -1),
                              ("absent", 2001), ("minute", "invalid"),
                              ("minute", 10**15), ("added", 1.5)):
            with self.subTest(column=column, value=value):
                with activity._open("rw") as con:
                    con.execute("UPDATE activity SET minute=1, added=1, changed=0, absent=0")
                    con.execute(f"UPDATE activity SET {column}=?", (value,))
                with self.assertRaises(sqlite3.DatabaseError):
                    activity.summaries()
        activity.erase()
        self.assertEqual(activity.summaries(), [])
