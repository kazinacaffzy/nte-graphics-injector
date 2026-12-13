
"""Read-only NTE game process detection for Linux and Windows."""

import os
import re
import subprocess
import sys

GAME_EXE_RE = re.compile(
    r"^(?:htgame|nteglobalgame)\.exe$",
    re.IGNORECASE,
)

LINUX_PROCESS_NAMES = (
    b"htgame",
    b"nteglobalgame",
)


def find_game_processes_linux():
    """Passively scan /proc for the NTE game process."""
    found = []
    me = os.getpid()

    try:
        pids = [
            pid for pid in os.listdir("/proc")
            if pid.isdigit()
        ]
    except OSError:
        return found

    for pid in pids:
        if int(pid) == me:
            continue

        try:
            with open(f"/proc/{pid}/comm", "rb") as stream:
                comm = stream.read().strip().lower()

            with open(f"/proc/{pid}/cmdline", "rb") as stream:
                cmd = stream.read().lower()

        except OSError:
            continue

        if (
            comm.startswith(LINUX_PROCESS_NAMES)
            or re.search(
                rb"(?:htgame|nteglobalgame)[^\x00]*\.exe",
                cmd,
            )
        ):
            found.append(
                (
                    int(pid),
                    comm.decode("utf-8", "replace") or "htgame",
                )
            )

    return found


def find_game_processes_windows():
    """Passively query Windows process names using PowerShell."""
    script = (
        "$ErrorActionPreference = 'Stop'; "
        "Get-Process -Name HTGame,NTEGlobalGame "
        "-ErrorAction SilentlyContinue | "
        "Select-Object -Property Id,ProcessName | "
        "ConvertTo-Json -Compress"
    )

    commands = [
        ["powershell.exe", "-NoProfile", "-NonInteractive",
         "-Command", script],
        ["pwsh.exe", "-NoProfile", "-NonInteractive",
         "-Command", script],
    ]

    result = None

    for command in commands:
        try:
            result = subprocess.run(
                command,
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
                creationflags=getattr(
                    subprocess,
                    "CREATE_NO_WINDOW",
                    0,
                ),
            )
            if result.returncode == 0:
                break
            # Try the next PowerShell executable if this one failed.

        except (OSError, subprocess.SubprocessError):
            continue

    if result is None or result.returncode != 0:
        return []

    output = result.stdout.strip()

    if not output:
        return []

    try:
        import json
        data = json.loads(output)
    except (ValueError, TypeError):
        return []

    if isinstance(data, dict):
        data = [data]

    found = []

    for item in data:
        try:
            pid = int(item["Id"])
            name = str(item["ProcessName"])

            if GAME_EXE_RE.fullmatch(name + ".exe"):
                found.append((pid, name))

        except (KeyError, TypeError, ValueError):
            continue

    return found


def find_game_processes(system=None):
    """Return matching NTE processes using the native platform backend."""
    platform = (system or sys.platform).lower()

    if platform.startswith("linux"):
        return find_game_processes_linux()

    if platform.startswith("win"):
        return find_game_processes_windows()

    return []
