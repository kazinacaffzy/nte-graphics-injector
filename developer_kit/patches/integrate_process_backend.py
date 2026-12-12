from pathlib import Path
from datetime import datetime
import ast
import hashlib
import shutil
import sys

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "nte_graphics_injector.py"

IMPORT_OLD = "from tkinter import filedialog, ttk"

IMPORT_NEW = (
    "from tkinter import filedialog, ttk\n"
    "from nte_platform.processes import "
    "find_game_processes as _platform_find_game_processes"
)

FUNCTION_OLD = '''def find_game_processes():
    """Passive /proc scan for HTGame.exe. Read-only: no ptrace, no debugger."""
    found, me = [], os.getpid()
    try:
        pids = [p for p in os.listdir("/proc") if p.isdigit()]
    except OSError:
        return found
    for pid in pids:
        if int(pid) == me:
            continue
        try:
            with open(f"/proc/{pid}/comm", "rb") as f:
                comm = f.read().strip().lower()
            with open(f"/proc/{pid}/cmdline", "rb") as f:
                cmd = f.read().lower()
        except OSError:
            continue
        if comm.startswith((b"htgame", b"nteglobalgame")) or GAME_EXE_RE.search(cmd):
            found.append((int(pid), comm.decode("utf-8", "replace") or "htgame"))
    return found'''

FUNCTION_NEW = '''def find_game_processes():
    """Passively detect NTE game processes using the native platform backend."""
    return _platform_find_game_processes()'''


def main():
    original = SOURCE.read_text(encoding="utf-8")

    if original.count(IMPORT_OLD) != 1:
        sys.exit("STOPPED: import anchor did not match exactly once.")

    if "_platform_find_game_processes" in original:
        sys.exit("STOPPED: platform backend import already exists.")

    if original.count(FUNCTION_OLD) != 1:
        sys.exit("STOPPED: original function did not match exactly once.")

    updated = original.replace(IMPORT_OLD, IMPORT_NEW, 1)
    updated = updated.replace(FUNCTION_OLD, FUNCTION_NEW, 1)

    ast.parse(updated)
    compile(updated, str(SOURCE), "exec")

    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup = SOURCE.with_name(
        f"{SOURCE.name}.bak-platform-process-{timestamp}"
    )

    shutil.copy2(SOURCE, backup)

    if hashlib.sha256(backup.read_bytes()).digest() != hashlib.sha256(
        SOURCE.read_bytes()
    ).digest():
        sys.exit("STOPPED: backup verification failed.")

    SOURCE.write_text(updated, encoding="utf-8")

    try:
        check = SOURCE.read_text(encoding="utf-8")
        ast.parse(check)
        compile(check, str(SOURCE), "exec")

        if check.count("_platform_find_game_processes") != 2:
            raise RuntimeError("Import or function verification failed.")

    except Exception:
        shutil.copy2(backup, SOURCE)
        raise

    print("PATCH APPLIED SUCCESSFULLY")
    print("Backup:", backup)
    print("Backup SHA256:", hashlib.sha256(backup.read_bytes()).hexdigest())
    print("Import verified.")
    print("Function replacement verified.")
    print("Python syntax verified.")


if __name__ == "__main__":
    main()
