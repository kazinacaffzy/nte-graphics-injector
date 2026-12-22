import importlib.util
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / "release_windows.py"
SPEC = importlib.util.spec_from_file_location("release_windows_tested", SCRIPT)
release_windows = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(release_windows)


class TestWindowsRelease(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.version = self.root / "VERSION"
        self.version.write_text("6.1.1\n", encoding="utf-8")
        self.build = self.root / "dist" / "windows" / "NTEGraphicsInjector"
        self.build.mkdir(parents=True)
        (self.build / "NTEGraphicsInjector.exe").write_bytes(b"fake exe")
        (self.build / "runtime.dll").write_bytes(b"fake runtime")
        (self.root / "LICENSE").write_text("MIT test licence", encoding="utf-8")
        self.releases = self.root / "releases"
        self.releases.mkdir()
        self.name = "NTEGraphicsInjector-6.1.1-windows-testarch"
        self.destination = self.releases / (self.name + ".zip")

    def run_packager(self):
        with (
            patch.object(release_windows.sys, "platform", "win32"),
            patch.object(release_windows.platform, "machine", return_value="testarch"),
            patch.object(release_windows, "ROOT", self.root),
            patch.object(release_windows, "VERSION", self.version),
            patch.object(release_windows, "BUILD", self.build),
            patch.object(release_windows, "RELEASES", self.releases),
        ):
            return release_windows.main()

    def test_archive_contents_and_batch_launcher(self):
        self.assertEqual(self.run_packager(), 0)
        self.assertTrue(self.destination.is_file())

        with zipfile.ZipFile(self.destination) as archive:
            files = set(archive.namelist())
            prefix = self.name + "/"
            self.assertIn(prefix + "run.bat", files)
            self.assertIn(prefix + "README.txt", files)
            self.assertIn(prefix + "LICENSE", files)
            self.assertIn(prefix + "NTEGraphicsInjector/NTEGraphicsInjector.exe", files)
            self.assertIn(prefix + "NTEGraphicsInjector/runtime.dll", files)

            launcher = archive.read(prefix + "run.bat").decode("ascii")
            expected = (
                "@echo off" + chr(13) + chr(10)
                + "setlocal" + chr(13) + chr(10)
                + chr(34) + "%" + chr(126) + "dp0NTEGraphicsInjector" + chr(92)
                + "NTEGraphicsInjector.exe" + chr(34) + " %" + chr(42) + chr(13) + chr(10)
                + "exit /b %errorlevel%" + chr(13) + chr(10)
            )
            self.assertEqual(launcher, expected)

            readme = archive.read(prefix + "README.txt").decode("utf-8")
            self.assertIn("NTE Graphics Injector 6.1.1", readme)
            self.assertIn("native Windows build", readme)
            self.assertIn("ICC profile assignment or application", readme)
            self.assertIn("DDC/CI monitor controls", readme)
            self.assertIn("display/color configuration", readme)

    def test_empty_build_is_rejected(self):
        (self.build / "NTEGraphicsInjector.exe").unlink()

        self.assertEqual(self.run_packager(), 1)
        self.assertFalse(self.destination.exists())

    def test_existing_release_is_not_overwritten(self):
        original = b"preserve existing release"
        self.destination.write_bytes(original)

        self.assertEqual(self.run_packager(), 1)
        self.assertEqual(self.destination.read_bytes(), original)


if __name__ == "__main__":
    unittest.main(verbosity=2)
