import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from core import batch, database, key_manager


class BatchTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name).resolve()
        data = base / "storage"
        self.enterContext(patch.multiple(database, DATA_DIR=data, DB_PATH=data / "test.db"))
        self.enterContext(patch.object(key_manager, "load_key", return_value=b"t" * 32))
        database.initialize_database()
        self.root = base / "files"
        self.a = self.root / "a"
        self.b = self.root / "sub" / "b"
        self.b.parent.mkdir(parents=True)
        self.a.write_bytes(b"a")
        self.b.write_bytes(b"b")

    def folder(self, register=False):
        return batch.scan([self.root], folder=True, register=register)

    def test_multiple(self):
        self.assertEqual(batch.scan([self.a, self.b, self.a], register=True),
                         {self.a: "REGISTERED", self.b: "REGISTERED"})

    def test_new(self):
        self.assertEqual(self.folder()[self.b], "NOT_REGISTERED")

    def test_changed(self):
        self.folder(True)
        self.b.write_bytes(b"c")
        self.assertEqual(self.folder(), {self.a: "UNCHANGED", self.b: "MODIFIED"})

    def test_preserves_original(self):
        self.folder(True)
        self.a.write_bytes(b"x")
        self.assertEqual(self.folder(True)[self.a], "ALREADY_REGISTERED")
        self.assertEqual(self.folder()[self.a], "MODIFIED")

    def test_deleted(self):
        self.folder(True)
        self.b.unlink()
        self.assertEqual(self.folder()[self.b], "NOT_SEEN_IN_SCAN")

    def test_scope(self):
        self.folder(True)
        self.a.unlink()
        self.assertNotIn(self.a, batch.scan([self.b.parent], folder=True))

    def test_exclude_storage(self):
        self.assertEqual(batch.scan([database.DB_PATH])[database.DB_PATH], "SKIPPED")

    def test_limit(self):
        with patch.object(batch, "LIMIT", 2), self.assertRaises(ValueError):
            self.folder()

    def test_missing_selected(self):
        self.a.unlink()
        self.assertEqual(batch.scan([self.a])[self.a], "FILE_NOT_FOUND")

    def test_unreadable_folder(self):
        with patch("core.batch.os.scandir", side_effect=PermissionError):
            self.assertEqual(self.folder()[self.root], "ACCESS_DENIED_OR_IO_ERROR")

    def test_skip_reparse_point(self):
        with patch.object(batch, "_linked", return_value=True):
            self.assertEqual(self.folder(True), {self.root: "SKIPPED"})

    def test_oversized_registration_writes_nothing(self):
        with patch.object(batch, "LIMIT", 3), self.assertRaises(ValueError):
            self.folder(True)
        self.assertIsNone(database.get_baseline(self.a))
        self.assertIsNone(database.get_baseline(self.b))

    def test_hard_link_skipped_before_registration(self):
        alias = self.root / "copy"
        alias.hardlink_to(self.a)
        with patch.object(batch.verifier, "register_file") as register:
            self.assertEqual(batch.scan([alias], register=True), {alias: "SKIPPED"})
            register.assert_not_called()

    def test_nested_private_folders(self):
        for name in (".git", ".venv"):
            folder = self.root / name
            folder.mkdir()
            (folder / "local").write_bytes(b"private")
            result = self.folder(True)
            self.assertEqual(result[folder], "SKIPPED")
            self.assertNotIn(folder / "local", result)

    def test_direct_batch_selection_inside_git(self):
        folder = self.root / ".git"
        folder.mkdir()
        config = folder / "config"
        config.write_bytes(b"local")
        self.assertEqual(batch.scan([config]), {config: "SKIPPED"})

    def test_recheck_links_before_batch_action(self):
        with patch.object(batch, "_linked", side_effect=[False, True]), patch.object(
                batch.verifier, "verify_file") as verify:
            self.assertEqual(batch.scan([self.a]), {self.a: "SKIPPED"})
            verify.assert_not_called()
