
#!/usr/bin/env python3
"""Automated tests for the NTE Graphics Injector Developer Kit."""

import hashlib
import sys
import tempfile
import unittest

from pathlib import Path


# Make the developer-kit core importable during test discovery.
DEVKIT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DEVKIT_DIR))

from devkit import (
    create_backup,
    get_project_root,
    get_source,
    sha256_file,
    validate_source_text,
)


class TestDeveloperKit(unittest.TestCase):

    def test_project_root_exists(self):
        root = get_project_root()

        self.assertTrue(root.is_dir())
        self.assertTrue((root / "VERSION").is_file())

    def test_canonical_source_exists(self):
        source = get_source()

        self.assertTrue(source.is_file())
        self.assertEqual(
            source.name,
            "nte_graphics_injector.py",
        )

    def test_valid_python_source(self):
        validate_source_text(
            "def example():\n    return True\n"
        )

    def test_invalid_python_source_rejected(self):
        with self.assertRaises(SyntaxError):
            validate_source_text(
                "def example(\n    return True\n"
            )

    def test_sha256_matches_expected(self):
        content = b"NTE Developer Kit test"

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "test.bin"
            path.write_bytes(content)

            expected = hashlib.sha256(content).hexdigest()

            self.assertEqual(
                sha256_file(path),
                expected,
            )

    def test_backup_is_byte_identical(self):
        content = b"Original source contents\n"

        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source.py"
            source.write_bytes(content)

            backup = create_backup(source)

            self.assertTrue(backup.is_file())
            self.assertEqual(
                source.read_bytes(),
                backup.read_bytes(),
            )

            self.assertEqual(
                sha256_file(source),
                sha256_file(backup),
            )

    def test_backup_does_not_modify_source(self):
        content = b"Keep this source unchanged\n"

        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source.py"
            source.write_bytes(content)

            create_backup(source)

            self.assertEqual(
                source.read_bytes(),
                content,
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
