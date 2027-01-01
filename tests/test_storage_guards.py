"""Use temporary databases only. Never access the user's real DPAPI key."""

import os
import sqlite3
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from core import database, key_manager


class StorageGuards(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        folder = Path(temp.name) / "test #1"
        self.db = folder / "data.db"
        self.sample = folder / "sample.txt"
        paths = patch.multiple(database, DATA_DIR=folder, DB_PATH=self.db)
        paths.start()
        self.addCleanup(paths.stop)
        key = patch.object(key_manager, "load_key", return_value=b"x" * 32)
        key.start()
        self.addCleanup(key.stop)
        database.initialize_database()

    def test_key_location_separate_from_prototype(self):
        old = Path(os.environ["LOCALAPPDATA"]) / "Filevoryn"
        self.assertEqual(key_manager.KEY_PATH, old / "main" / "authentication.key")

    def test_read_does_not_create_database(self):
        self.db.unlink()
        with self.assertRaises(sqlite3.OperationalError):
            database.get_baseline(self.sample)
        self.assertFalse(self.db.exists())

    def test_registration_does_not_create_database(self):
        self.db.unlink()
        with self.assertRaises(sqlite3.OperationalError):
            database.save_baseline(self.sample, "a" * 64)
        self.assertFalse(self.db.exists())

    def test_read_connection_blocks_writes(self):
        with database._connection("ro") as conn:
            with self.assertRaises(sqlite3.OperationalError):
                conn.execute("DELETE FROM baselines")

    def test_unexpected_trigger_stops_registration(self):
        with closing(sqlite3.connect(self.db)) as conn:
            conn.execute("""CREATE TRIGGER unexpected AFTER INSERT ON baselines
                            BEGIN DELETE FROM baselines; END""")
        with self.assertRaises(sqlite3.DatabaseError):
            database.save_baseline(self.sample, "b" * 64)

    def test_view_cannot_substitute_for_table(self):
        with closing(sqlite3.connect(self.db)) as conn:
            conn.execute("DROP TABLE baselines")
            conn.execute("CREATE VIEW baselines AS SELECT 1")
        with self.assertRaisesRegex(sqlite3.DatabaseError, "Unexpected"):
            database.initialize_database()

    def test_existing_records_survive_reopening(self):
        database.save_baseline(self.sample, "c" * 64)
        database.initialize_database()
        self.assertEqual(database.get_baseline(self.sample), "c" * 64)

    def test_shared_database_blocked(self):
        alias = self.db.with_name("alias.db")
        alias.hardlink_to(self.db)
        with self.assertRaises(sqlite3.OperationalError):
            database.initialize_database()

    def test_shared_history_cannot_be_erased(self):
        from core import activity
        activity.record(["Added"])
        alias = self.db.with_name("alias.db")
        alias.hardlink_to(self.db.with_name("monitor-history.sqlite3"))
        with self.assertRaises(sqlite3.OperationalError):
            activity.erase()
        alias.unlink()
        self.assertEqual(activity.summaries()[0][1:], (1, 0, 0))

    def test_shared_recovery_files_blocked_before_connect(self):
        self.sample.write_bytes(b"keep")
        for suffix in ("-journal", "-wal", "-shm"):
            with self.subTest(suffix=suffix), patch.object(sqlite3, "connect") as connect:
                alias = Path(str(self.db) + suffix)
                alias.hardlink_to(self.sample)
                with self.assertRaises(sqlite3.OperationalError):
                    database.initialize_database()
                connect.assert_not_called()
                alias.unlink()
        self.assertEqual(self.sample.read_bytes(), b"keep")

    def test_directory_reparse_point_blocked(self):
        import stat
        from types import SimpleNamespace
        info = SimpleNamespace(st_mode=stat.S_IFDIR,
                               st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT)
        with patch.object(Path, "lstat", return_value=info), self.assertRaises(sqlite3.OperationalError):
            database.guard_storage(self.db)
