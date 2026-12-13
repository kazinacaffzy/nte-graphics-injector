
import unittest
import ntpath
import os
import tempfile
from unittest.mock import patch

from nte_platform.paths import (
    detect_platform,
    app_data_dir,
    migrate_legacy_app_data,
    parse_steam_library_vdf,
    steam_library_roots,
    resolve_config_dir,
    find_config_dir,
)


class TestPlatformDetection(unittest.TestCase):

    def test_linux_detection(self):
        self.assertEqual(detect_platform("linux"), "linux")

    def test_windows_detection(self):
        self.assertEqual(detect_platform("win32"), "windows")

    def test_unsupported_platform(self):
        with self.assertRaises(RuntimeError):
            detect_platform("darwin")


class TestApplicationData(unittest.TestCase):

    def test_linux_data_directory(self):
        result = app_data_dir(
            "linux",
            {},
            "/home/test",
        )
        self.assertEqual(
            result,
            "/home/test/.local/share/nte-graphics-injector",
        )

    def test_linux_xdg_directory(self):
        result = app_data_dir(
            "linux",
            {"XDG_DATA_HOME": "/custom/data"},
            "/home/test",
        )
        self.assertEqual(result, "/custom/data/nte-graphics-injector")

    def test_windows_data_directory(self):
        result = app_data_dir(
            "win32",
            {"APPDATA": r"C:\Users\Test\AppData\Roaming"},
        )
        self.assertEqual(
            ntpath.normpath(result),
            ntpath.normpath(
                r"C:\Users\Test\AppData\Roaming\NTE Graphics Injector"
            ),
        )


class TestSteamDiscovery(unittest.TestCase):

    def test_parse_library_vdf(self):
        sample = r'''
        "libraryfolders"
        {
            "0"
            {
                "path" "C:\\Program Files (x86)\\Steam"
            }
            "1"
            {
                "path" "D:\\SteamLibrary"
            }
        }
        '''

        result = parse_steam_library_vdf(sample)

        self.assertEqual(len(result), 2)
        self.assertEqual(result[0], r"C:\Program Files (x86)\Steam")
        self.assertEqual(result[1], r"D:\SteamLibrary")

    def test_windows_steam_roots(self):
        roots = steam_library_roots(
            "win32",
            {
                "PROGRAMFILES(X86)": r"C:\Program Files (x86)",
                "LOCALAPPDATA": r"C:\Users\Test\AppData\Local",
            },
        )

        self.assertEqual(
            roots,
            [r"C:\Program Files (x86)\Steam"],
        )

    def test_explicit_windows_steam_path(self):
        roots = steam_library_roots(
            "win32",
            {
                "STEAM_PATH": r"D:\Games\Steam",
            },
        )

        self.assertEqual(roots, [r"D:\Games\Steam"])

    @patch("nte_platform.paths._windows_steam_registry_paths")
    def test_registry_steam_path_precedes_standard_location(self, registry):
        registry.return_value = [r"D:\RegisteredSteam"]

        roots = steam_library_roots(
            "win32",
            {"PROGRAMFILES(X86)": r"C:\Program Files (x86)"},
        )

        self.assertEqual(
            roots,
            [
                r"D:\RegisteredSteam",
                r"C:\Program Files (x86)\Steam",
            ],
        )

    @patch("nte_platform.paths._windows_steam_registry_paths")
    def test_explicit_steam_path_precedes_registry(self, registry):
        registry.return_value = [r"E:\RegisteredSteam"]

        roots = steam_library_roots(
            "win32",
            {"STEAM_PATH": r"D:\ExplicitSteam"},
        )

        self.assertEqual(
            roots[0],
            r"D:\ExplicitSteam",
        )
        self.assertEqual(
            roots[1],
            r"E:\RegisteredSteam",
        )


class TestConfigurationPaths(unittest.TestCase):

    def test_windows_default_config(self):
        result = find_config_dir(
            "win32",
            {"LOCALAPPDATA": r"C:\Users\Test\AppData\Local"},
        )

        self.assertEqual(
            ntpath.normpath(result),
            ntpath.normpath(
                r"C:\Users\Test\AppData\Local\HT"
                r"\Saved_GlobalSteam\Config\Windows"
            ),
        )

    def test_windows_config_override(self):
        custom = r"D:\NTE\Config\Windows"

        result = find_config_dir(
            "win32",
            {
                "LOCALAPPDATA": r"C:\Users\Test\AppData\Local",
                "NTE_CONFIG_DIR": custom,
            },
        )

        self.assertEqual(ntpath.normpath(result), ntpath.normpath(custom))

    def test_windows_config_from_ht_directory(self):
        result = resolve_config_dir(
            r"C:\Users\Test\AppData\Local\HT",
            "win32",
            {"LOCALAPPDATA": r"C:\Users\Test\AppData\Local"},
        )

        self.assertEqual(
            ntpath.normpath(result),
            ntpath.normpath(
                r"C:\Users\Test\AppData\Local\HT"
                r"\Saved_GlobalSteam\Config\Windows"
            ),
        )


if __name__ == "__main__":
    unittest.main()



class TestLegacyAppDataMigration(unittest.TestCase):

    def test_copies_legacy_files_and_preserves_existing_destination(self):
        with tempfile.TemporaryDirectory() as temporary:
            legacy = os.path.join(temporary, "legacy")
            destination = os.path.join(temporary, "appdata")
            os.makedirs(legacy)
            os.makedirs(destination)

            with open(os.path.join(legacy, ".nte_settings.json"), "w") as f:
                f.write("legacy")
            with open(os.path.join(destination, ".nte_settings.json"), "w") as f:
                f.write("existing")
            with open(os.path.join(legacy, ".nte_custom_profiles.json"), "w") as f:
                f.write("profile")

            old_backups = os.path.join(legacy, ".nte_backups")
            os.makedirs(old_backups)
            with open(os.path.join(old_backups, "Engine.ini.original"), "w") as f:
                f.write("original engine backup")
            with open(os.path.join(old_backups, "Scalability.ini.original"), "w") as f:
                f.write("historical protected-file backup")

            copied = migrate_legacy_app_data(legacy, destination)

            with open(os.path.join(destination, ".nte_settings.json")) as f:
                self.assertEqual(f.read(), "existing")
            with open(os.path.join(destination, ".nte_custom_profiles.json")) as f:
                self.assertEqual(f.read(), "profile")
            with open(os.path.join(destination, ".nte_backups", "Engine.ini.original")) as f:
                self.assertEqual(f.read(), "original engine backup")
            with open(os.path.join(destination, ".nte_backups", "Scalability.ini.original")) as f:
                self.assertEqual(f.read(), "historical protected-file backup")

            self.assertIn(".nte_custom_profiles.json", copied)
            self.assertNotIn(".nte_settings.json", copied)
            self.assertTrue(os.path.isfile(os.path.join(legacy, ".nte_settings.json")))
            self.assertTrue(os.path.isfile(os.path.join(old_backups, "Engine.ini.original")))

    def test_repeat_migration_does_not_overwrite_destination(self):
        with tempfile.TemporaryDirectory() as temporary:
            legacy = os.path.join(temporary, "legacy")
            destination = os.path.join(temporary, "appdata")
            os.makedirs(legacy)
            with open(os.path.join(legacy, ".nte_preview_image"), "w") as f:
                f.write("/legacy/preview.png")

            migrate_legacy_app_data(legacy, destination)

            with open(os.path.join(destination, ".nte_preview_image"), "w") as f:
                f.write("/new/preview.png")

            copied = migrate_legacy_app_data(legacy, destination)

            with open(os.path.join(destination, ".nte_preview_image")) as f:
                self.assertEqual(f.read(), "/new/preview.png")
            self.assertEqual(copied, [])
