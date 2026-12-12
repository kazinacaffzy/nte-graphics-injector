#!/usr/bin/env python3
"""Package a tested Linux NTE Graphics Injector build for distribution."""

from __future__ import annotations

import os
import shutil
import sys
import tarfile
import tempfile
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
VERSION_FILE = PROJECT_ROOT / "VERSION"
BUILD_DIR = PROJECT_ROOT / "dist" / "linux" / "NTEGraphicsInjector"
RELEASE_DIR = PROJECT_ROOT / "releases"
EXECUTABLE = "NTEGraphicsInjector"


def main() -> int:
    if not sys.platform.startswith("linux"):
        print("Release packaging currently supports Linux only.")
        return 1

    if not VERSION_FILE.is_file():
        print("VERSION file is missing.")
        return 1

    version = VERSION_FILE.read_text(encoding="utf-8").strip()

    if not version or any(c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.-_" for c in version):
        print("VERSION contains an invalid release name.")
        return 1

    executable = BUILD_DIR / EXECUTABLE

    if not executable.is_file():
        print(f"Built application not found: {executable}")
        print("Run developer_kit/build.py first.")
        return 1

    if not os.access(executable, os.X_OK):
        print("Application executable is not marked executable.")
        return 1

    architecture = os.uname().machine
    release_name = f"NTEGraphicsInjector-{version}-linux-{architecture}"
    archive = RELEASE_DIR / f"{release_name}.tar.gz"

    if archive.exists():
        print(f"Release already exists; refusing to overwrite:\n{archive}")
        return 1

    RELEASE_DIR.mkdir(parents=True, exist_ok=True)

    launcher = """#!/bin/sh
set -eu
HERE="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
exec "$HERE/NTEGraphicsInjector/NTEGraphicsInjector" "$@"
"""

    readme = f"""NTE Graphics Injector {version}
Linux release

CONTENTS
--------
NTEGraphicsInjector/   Application and bundled runtime
run.sh                 Application launcher

RUNNING
-------
Extract the archive, open the extracted folder in a terminal,
and run:

    ./run.sh

The application may also be launched by running the executable
inside the NTEGraphicsInjector directory.

NOTES
-----
This is a native Linux build. It was packaged for {architecture}.
Windows builds must be produced and tested on Windows separately.

The application stores its settings and custom profiles in your
user configuration area. These personal files are not included
in this release.

Keep the complete NTEGraphicsInjector directory together with
the executable. Do not move the executable out of that folder.
"""

    try:
        with tempfile.TemporaryDirectory(
            prefix="nte-release-",
            dir=PROJECT_ROOT / "build",
        ) as temporary:
            staging = Path(temporary) / release_name
            staging.mkdir()

            shutil.copytree(
                BUILD_DIR,
                staging / "NTEGraphicsInjector",
            )

            (staging / "run.sh").write_text(
                launcher,
                encoding="utf-8",
            )
            (staging / "run.sh").chmod(0o755)

            (staging / "README.txt").write_text(
                readme,
                encoding="utf-8",
            )

            with tarfile.open(archive, "w:gz") as tar:
                tar.add(staging, arcname=release_name)

        print("Linux release created successfully.")
        print(f"Version: {version}")
        print(f"Architecture: {architecture}")
        print(f"Archive: {archive}")
        print(f"Size: {archive.stat().st_size / (1024 * 1024):.1f} MB")

    except Exception as error:
        print(f"Release packaging failed: {error}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
