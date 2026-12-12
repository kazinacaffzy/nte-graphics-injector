import io
import unittest
from unittest.mock import patch

from nte_platform.processes import find_game_processes_linux


class TestLinuxProcessDetection(unittest.TestCase):

    @patch("nte_platform.processes.os.getpid", return_value=999)
    @patch("nte_platform.processes.os.listdir", return_value=["123", "456", "999"])
    @patch("builtins.open")
    def test_detects_game_by_process_name(self, mock_open, mock_listdir, mock_pid):
        mock_open.side_effect = [
            io.BytesIO(b"htgame\n"),
            io.BytesIO(b"/game/HTGame.exe\0"),
            io.BytesIO(b"python\n"),
            io.BytesIO(b"/usr/bin/python\0"),
        ]

        self.assertEqual(
            find_game_processes_linux(),
            [(123, "htgame")],
        )

    @patch("nte_platform.processes.os.getpid", return_value=999)
    @patch("nte_platform.processes.os.listdir", return_value=["123"])
    @patch("builtins.open")
    def test_detects_game_by_command_line(self, mock_open, mock_listdir, mock_pid):
        mock_open.side_effect = [
            io.BytesIO(b"wine\n"),
            io.BytesIO(b"/compat/drive_c/HTGame.exe\0"),
        ]

        self.assertEqual(
            find_game_processes_linux(),
            [(123, "wine")],
        )

    @patch("nte_platform.processes.os.listdir", side_effect=PermissionError)
    def test_proc_unavailable(self, mock_listdir):
        self.assertEqual(find_game_processes_linux(), [])


if __name__ == "__main__":
    unittest.main()
