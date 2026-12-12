
import unittest
import ntpath

from nte_platform.paths import (
    detect_platform,
    app_data_dir,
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
