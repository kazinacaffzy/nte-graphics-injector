
#!/usr/bin/env python3
"""
NTE Graphics Injector Developer Kit - Core

Manages the canonical application source, verified backups,
Python syntax validation, and safe source replacement.
"""

from __future__ import annotations

import ast
import hashlib
import py_compile
import shutil
import tempfile

from datetime import datetime
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
SOURCE_FILE = PROJECT_ROOT / "nte_graphics_injector.py"


def sha256_file(path: Path) -> str:
    """Calculate a file's SHA-256 checksum."""

    digest = hashlib.sha256()

    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)

    return digest.hexdigest()


def get_project_root() -> Path:
    """Return the canonical project root."""

    if not SOURCE_FILE.is_file():
        raise FileNotFoundError(
            f"Canonical injector source not found: {SOURCE_FILE}"
        )

    return PROJECT_ROOT


def get_source() -> Path:
    """Return the canonical injector source."""

    get_project_root()
    return SOURCE_FILE


def create_backup(source: Path | None = None) -> Path:
    """Create and verify a timestamped source backup."""

    source = source or get_source()

    if not source.is_file():
        raise FileNotFoundError(source)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")

    backup = source.with_name(
        f"{source.name}.devkit_backup_{timestamp}"
    )

    shutil.copy2(source, backup)

    if not backup.is_file():
        raise RuntimeError("Backup creation failed.")

    original_hash = sha256_file(source)
    backup_hash = sha256_file(backup)

    if original_hash != backup_hash:
        backup.unlink(missing_ok=True)
        raise RuntimeError(
            "Backup verification failed: SHA-256 mismatch."
        )

    print(f"Verified backup: {backup}")
    print(f"SHA-256: {backup_hash}")

    return backup


def validate_source_text(source_text: str) -> None:
    """Validate Python syntax without modifying the source."""

    ast.parse(source_text)

    with tempfile.TemporaryDirectory(
        prefix="nte_devkit_validate_"
    ) as temp_dir:

        candidate = Path(temp_dir) / "candidate.py"
        compiled = Path(temp_dir) / "candidate.pyc"

        candidate.write_text(
            source_text,
            encoding="utf-8",
        )

        py_compile.compile(
            str(candidate),
            cfile=str(compiled),
            doraise=True,
        )


def apply_source(source_text: str) -> Path:
    """
    Safely replace the canonical source.

    Creates a SHA-256-verified backup first.
    Restores the original bytes if replacement or
    post-write validation fails.
    """

    source = get_source()
    original = source.read_bytes()

    validate_source_text(source_text)

    backup = create_backup(source)
    temporary: Path | None = None

    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="",
            dir=source.parent,
            prefix=".nte_devkit_",
            suffix=".tmp",
            delete=False,
        ) as handle:

            temporary = Path(handle.name)

            handle.write(source_text)
            handle.flush()

        temporary.replace(source)
        temporary = None

        validate_source_text(
            source.read_text(encoding="utf-8")
        )

        if sha256_file(backup) != hashlib.sha256(original).hexdigest():
            raise RuntimeError(
                "Original backup integrity check failed."
            )

    except Exception:
        if temporary is not None:
            temporary.unlink(missing_ok=True)

        source.write_bytes(original)

        if source.read_bytes() != original:
            raise RuntimeError(
                "CRITICAL: Source restoration could not be verified."
            )

        print("Source restored from original in-memory copy.")
        raise

    print(f"Source updated successfully: {source}")
    print(f"Verified backup retained: {backup}")

    return backup


def main() -> None:
    """Run developer-kit integrity checks."""

    print("NTE Graphics Injector Developer Kit")
    print(f"Project: {get_project_root()}")
    print(f"Source:  {get_source()}")

    version_file = PROJECT_ROOT / "VERSION"

    if version_file.is_file():
        print(f"Version: {version_file.read_text().strip()}")
    else:
        print("WARNING: VERSION file missing.")

    source = get_source()

    validate_source_text(
        source.read_text(encoding="utf-8")
    )

    print("Source syntax: PASS")

    source_hash = sha256_file(source)
    print(f"Source SHA-256: {source_hash}")

    print("Developer kit core: READY")


if __name__ == "__main__":
    main()
