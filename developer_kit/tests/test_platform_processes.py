
import json
import unittest
from unittest.mock import patch, Mock

from nte_platform.processes import (
    find_game_processes,
    find_game_processes_windows,
    GAME_EXE_RE,
)


class TestProcessDetection(unittest.TestCase):

    def test_linux_dispatch(self):
        with patch(
            "nte_platform.processes.find_game_processes_linux",
            return_value=[(123, "htgame")],
        ):
            result = find_game_processes("linux")

        self.assertEqual(result, [(123, "htgame")])

    def test_windows_dispatch(self):
        with patch(
            "nte_platform.processes.find_game_processes_windows",
            return_value=[(456, "HTGame")],
        ):
            result = find_game_processes("win32")

        self.assertEqual(result, [(456, "HTGame")])

    def test_unknown_platform(self):
        self.assertEqual(find_game_processes("darwin"), [])

    def test_game_executable_names(self):
        self.assertTrue(GAME_EXE_RE.fullmatch("HTGame.exe"))
        self.assertTrue(GAME_EXE_RE.fullmatch("NTEGlobalGame.exe"))
        self.assertFalse(GAME_EXE_RE.fullmatch("Steam.exe"))
        self.assertFalse(GAME_EXE_RE.fullmatch("HTGameLauncher.exe"))


class TestWindowsProcessDetection(unittest.TestCase):

    @patch("nte_platform.processes.subprocess.run")
    def test_detects_game_processes(self, run):
        run.return_value = Mock(
            returncode=0,
            stdout=json.dumps([
                {"Id": 1234, "ProcessName": "HTGame"},
                {"Id": 5678, "ProcessName": "NTEGlobalGame"},
            ]),
        )

        result = find_game_processes_windows()

        self.assertEqual(
            result,
            [
                (1234, "HTGame"),
                (5678, "NTEGlobalGame"),
            ],
        )

    @patch("nte_platform.processes.subprocess.run")
    def test_falls_back_when_powershell_returns_error(self, run):
        run.side_effect = [
            Mock(returncode=1, stdout="", stderr="PowerShell failed"),
            Mock(
                returncode=0,
                stdout=json.dumps({"Id": 4321, "ProcessName": "HTGame"}),
            ),
        ]

        result = find_game_processes_windows()

        self.assertEqual(result, [(4321, "HTGame")])
        self.assertEqual(run.call_count, 2)
        self.assertEqual(run.call_args_list[0].args[0][0], "powershell.exe")
        self.assertEqual(run.call_args_list[1].args[0][0], "pwsh.exe")

    @patch("nte_platform.processes.subprocess.run")
    def test_empty_process_list(self, run):
        run.return_value = Mock(returncode=0, stdout="")

        self.assertEqual(find_game_processes_windows(), [])

    @patch("nte_platform.processes.subprocess.run")
    def test_invalid_json(self, run):
        run.return_value = Mock(
            returncode=0,
            stdout="not valid json",
        )

        self.assertEqual(find_game_processes_windows(), [])

    @patch("nte_platform.processes.subprocess.run")
    def test_failed_powershell(self, run):
        run.return_value = Mock(
            returncode=1,
            stdout="",
        )

        self.assertEqual(find_game_processes_windows(), [])
        self.assertEqual(run.call_count, 2)


if __name__ == "__main__":
    unittest.main()
