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
