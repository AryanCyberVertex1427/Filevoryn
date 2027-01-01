"""Automated key management tests for Filevoryn."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from core import key_manager
from core.security import generate_secret_key


class TestKeyManager(unittest.TestCase):

    def setUp(self):
        self.temp_dir = TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)

        self.folder = Path(self.temp_dir.name)
        self.key_path = self.folder / "test.key"

        self.patcher = patch.multiple(
            key_manager,
            KEY_DIR=self.folder,
            KEY_PATH=self.key_path
        )

        self.patcher.start()
        self.addCleanup(self.patcher.stop)

    def test_key_protection(self):
        key = generate_secret_key()
        protected = key_manager.protect_key(key)

        self.assertIsInstance(protected, bytes)
        self.assertNotEqual(protected, key)

    def test_key_recovery(self):
        key = generate_secret_key()
        protected = key_manager.protect_key(key)
        recovered = key_manager.unprotect_key(protected)

        self.assertEqual(key, recovered)

    def test_key_creation(self):
        key = key_manager.create_key()

        self.assertTrue(self.key_path.is_file())
        self.assertEqual(len(key), 32)

    def test_key_loading(self):
        original = key_manager.create_key()
        loaded = key_manager.load_key()

        self.assertEqual(original, loaded)

    def test_plaintext_not_stored(self):
        key = key_manager.create_key()
        stored_data = self.key_path.read_bytes()

        self.assertNotIn(key, stored_data)

    def test_overwrite_prevention(self):
        original = key_manager.create_key()

        with self.assertRaises(FileExistsError):
            key_manager.create_key()

        self.assertEqual(key_manager.load_key(), original)

    def test_missing_key(self):
        with self.assertRaises(FileNotFoundError):
            key_manager.load_key()

    def test_invalid_key_length(self):
        with self.assertRaises(ValueError):
            key_manager.protect_key(b"short")

    def test_empty_protected_key(self):
        with self.assertRaises(ValueError):
            key_manager.unprotect_key(b"")


    def test_guard_hard_link(self):
        self.key_path.write_bytes(b"sample")
        (self.folder / "alias").hardlink_to(self.key_path)
        with patch.object(key_manager, "unprotect_key") as decrypt, self.assertRaises(OSError):
            key_manager.load_key()
        decrypt.assert_not_called()

    def test_guard_blob_size(self):
        for size in (0, key_manager.MAX_BLOB + 1):
            self.key_path.write_bytes(b"x" * size)
            with self.assertRaises(ValueError):
                key_manager.load_key()

    def test_guard_reparse_folder(self):
        import stat
        from types import SimpleNamespace
        info = SimpleNamespace(st_mode=stat.S_IFDIR,
                               st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT)
        with patch.object(Path, "lstat", return_value=info), self.assertRaises(OSError):
            key_manager.load_key()

    def test_guard_linked_parent_before_creation(self):
        import stat
        from types import SimpleNamespace
        info = SimpleNamespace(st_mode=stat.S_IFLNK)
        with patch.object(Path, "mkdir") as mkdir, patch.object(Path, "lstat", return_value=info):
            with self.assertRaises(OSError):
                key_manager.create_key()
            mkdir.assert_called_once_with(exist_ok=True)

    def test_guard_changed_during_read(self):
        self.key_path.write_bytes(b"data")
        with patch.object(key_manager, "_blob_info", side_effect=[(1, 2, 4, 3), (1, 2, 4, 5)]):
            with self.assertRaisesRegex(OSError, "changed"):
                key_manager.load_key()


if __name__ == "__main__":
    unittest.main()