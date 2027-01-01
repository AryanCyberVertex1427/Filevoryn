"""Exercise changes during fingerprinting with disposable files only."""

import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from core.hasher import calculate_sha256
from core.verifier import register_file, verify_file


class StableReadTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "sample.txt"
        self.path.write_bytes(b"abc")

    def test_growth_blocks_registration(self):
        original = os.fstat

        def grow(fd):
            before = original(fd)
            with self.path.open("ab") as stream:
                stream.write(b"d")
            return before

        with patch("core.hasher.os.fstat", side_effect=grow), \
                patch("core.verifier.save_baseline") as save:
            self.assertEqual(register_file(self.path), "FILE_ERROR")
            save.assert_not_called()

    def test_timestamp_change_blocks_verification(self):
        before = self.path.stat()
        later = before.st_mtime_ns + 10_000_000_000
        os.utime(self.path, ns=(before.st_atime_ns, later))
        after = self.path.stat()
        os.utime(self.path, ns=(before.st_atime_ns, before.st_mtime_ns))
        with patch("core.hasher.os.fstat", side_effect=[self.path.stat(), after]), \
                patch("core.verifier.get_baseline", return_value="0" * 64):
            self.assertEqual(verify_file(self.path), "FILE_ERROR")

    def test_replaced_path_rejected(self):
        other = self.path.with_name("other.txt")
        other.write_bytes(b"abc")
        with patch("core.hasher.check_selection"), patch.object(
                Path, "lstat", side_effect=[self.path.stat(), other.stat()]):
            with self.assertRaises(OSError):
                calculate_sha256(self.path)

    def test_link_denied_before_database_lookup(self):
        alias = self.path.with_name("alias")
        alias.hardlink_to(self.path)
        with patch("core.verifier.get_baseline") as lookup:
            self.assertEqual(verify_file(alias), "ACCESS_DENIED")
            lookup.assert_not_called()

    def test_hard_link_not_fingerprinted(self):
        self.path.with_name("alias").hardlink_to(self.path)
        with self.assertRaises(PermissionError):
            calculate_sha256(self.path)

    def test_private_directory_registration(self):
        for name in (".git", ".venv"):
            folder = self.path.parent / name
            folder.mkdir()
            target = folder / "local"
            target.write_bytes(b"local")
            with patch("core.verifier.save_baseline") as save:
                self.assertEqual(register_file(target), "ACCESS_DENIED")
                save.assert_not_called()

    def test_private_storage_denied(self):
        with patch("core.database.DATA_DIR", self.path.parent):
            self.assertEqual(verify_file(self.path), "ACCESS_DENIED")
            self.assertEqual(register_file(self.path), "ACCESS_DENIED")

    def test_key_storage_denied(self):
        with patch("core.key_manager.KEY_DIR", self.path.parent / "main"):
            self.assertEqual(verify_file(self.path), "ACCESS_DENIED")
            self.assertEqual(register_file(self.path), "ACCESS_DENIED")
