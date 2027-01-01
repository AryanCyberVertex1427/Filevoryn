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

    def test_changed_columns_block_reads_and_writes(self):
        with closing(sqlite3.connect(self.db)) as conn:
            conn.execute("ALTER TABLE baselines ADD COLUMN extra TEXT")
        for mode in ("ro", "rw", "rwc"):
            with self.assertRaises(sqlite3.DatabaseError), database._connection(mode):
                self.fail("Unexpected schema accepted")

    def test_missing_unique_constraint(self):
        with closing(sqlite3.connect(self.db)) as conn:
            conn.execute("DROP TABLE baselines")
            conn.execute("""CREATE TABLE baselines (
                id INTEGER PRIMARY KEY, file_path TEXT NOT NULL,
                file_hash TEXT NOT NULL, created_at TEXT NOT NULL,
                signature TEXT NOT NULL CHECK(length(signature)=64))""")
        with self.assertRaises(sqlite3.DatabaseError):
            database.initialize_database()

    def test_extra_unique_index_rejected(self):
        with closing(sqlite3.connect(self.db)) as conn:
            conn.execute("CREATE UNIQUE INDEX extra ON baselines(file_hash)")
        with self.assertRaises(sqlite3.DatabaseError):
            database.save_baseline(self.sample, "a" * 64)

    def test_duplicate_checks_existing_authentication(self):
        database.save_baseline(self.sample, "a" * 64)
        with closing(sqlite3.connect(self.db)) as conn, conn:
            conn.execute("UPDATE baselines SET file_hash=?", ("b" * 64,))
        with self.assertRaises(database.BaselineAuthenticationError):
            database.save_baseline(self.sample, "c" * 64)
        with closing(sqlite3.connect(self.db)) as conn:
            self.assertEqual(conn.execute("SELECT file_hash FROM baselines").fetchall(),
                             [("b" * 64,)])

    def test_empty_legacy_upgrade(self):
        with closing(sqlite3.connect(self.db)) as conn:
            conn.execute("DROP TABLE baselines")
            conn.execute("""CREATE TABLE baselines (
                id INTEGER PRIMARY KEY, file_path TEXT NOT NULL UNIQUE,
                file_hash TEXT NOT NULL, created_at TEXT NOT NULL)""")
        database.initialize_database()
        database.save_baseline(self.sample, "d" * 64)
        self.assertEqual(database.get_baseline(self.sample), "d" * 64)

    def test_dashboard_count(self):
        self.assertEqual(database.registered_count(), 0)
        database.save_baseline(self.sample, "a" * 64)
        self.assertEqual(database.registered_count(), 1)

    def test_dashboard_rejects_link_before_open(self):
        self.sample.hardlink_to(self.db)
        with patch.object(sqlite3, "connect") as connect, self.assertRaises(sqlite3.Error):
            database.registered_count()
        connect.assert_not_called()

    def test_dashboard_rejects_unexpected_layout(self):
        with closing(sqlite3.connect(self.db)) as conn:
            conn.execute("ALTER TABLE baselines ADD COLUMN extra TEXT")
        with self.assertRaises(sqlite3.DatabaseError):
            database.registered_count()

    def test_orphan_recovery_blocks_creation(self):
        self.db.unlink()
        for suffix in ("-journal", "-wal", "-shm"):
            sidecar = Path(str(self.db) + suffix)
            sidecar.write_bytes(b"keep")
            with self.assertRaises(sqlite3.OperationalError):
                database.initialize_database()
            self.assertFalse(self.db.exists())
            self.assertEqual(sidecar.read_bytes(), b"keep")
            sidecar.unlink()

    def test_startup_stops_before_key_creation(self):
        import main
        self.db.unlink()
        Path(str(self.db) + "-wal").write_bytes(b"keep")
        with patch.object(key_manager, "load_key", side_effect=FileNotFoundError), patch.object(
                key_manager, "create_key") as create, self.assertRaises(sqlite3.Error):
            main.prepare_storage()
        create.assert_not_called()

    def test_startup_redacts_unexpected_runtime_error(self):
        import main
        with patch.object(main.ctk, "set_appearance_mode"), patch.object(
                main, "prepare_storage", side_effect=RuntimeError("private-detail")), patch.object(
                main.messagebox, "showerror") as show:
            self.assertEqual(main.main(), 1)
        show.assert_called_once()
        self.assertNotIn("private-detail", str(show.call_args))
