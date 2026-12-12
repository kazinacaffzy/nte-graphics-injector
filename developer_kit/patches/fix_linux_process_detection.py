from pathlib import Path
from datetime import datetime
import hashlib
import shutil
import sys

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "nte_platform" / "processes.py"

OLD = '''LINUX_PROCESS_NAMES = (
    "htgame",
    "nteglobalgame",
)'''

NEW = '''LINUX_PROCESS_NAMES = (
    b"htgame",
    b"nteglobalgame",
)'''


def main():
    original = SOURCE.read_text(encoding="utf-8")

    if original.count(OLD) != 1:
        sys.exit("STOPPED: expected process-name definition not found exactly once.")

    updated = original.replace(OLD, NEW, 1)
    compile(updated, str(SOURCE), "exec")

    backup = SOURCE.with_name(
        SOURCE.name + ".bak-" +
        datetime.now().strftime("%Y%m%d-%H%M%S")
    )

    shutil.copy2(SOURCE, backup)

    if hashlib.sha256(backup.read_bytes()).digest() != hashlib.sha256(
        SOURCE.read_bytes()
    ).digest():
        sys.exit("STOPPED: backup verification failed.")

    SOURCE.write_text(updated, encoding="utf-8")

    try:
        compile(SOURCE.read_text(encoding="utf-8"), str(SOURCE), "exec")
    except Exception:
        shutil.copy2(backup, SOURCE)
        raise

    print("LINUX PROCESS FIX APPLIED")
    print("Backup:", backup)
    print("Backup SHA256:", hashlib.sha256(backup.read_bytes()).hexdigest())
    print("Bytes comparison corrected.")
    print("Syntax verified.")


if __name__ == "__main__":
    main()
