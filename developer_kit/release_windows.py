#!/usr/bin/env python3
from __future__ import annotations
import os
import platform
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VERSION = ROOT / "VERSION"
BUILD = ROOT / "dist" / "windows" / "NTEGraphicsInjector"
RELEASES = ROOT / "releases"
EXE = "NTEGraphicsInjector.exe"

def main() -> int:
    if sys.platform != "win32":
        print("Run this packager on native Windows.", file=sys.stderr)
        return 1
    if not VERSION.is_file():
        print("VERSION file is missing.", file=sys.stderr)
        return 1
    version = VERSION.read_text(encoding="utf-8").strip()
    allowed = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.-_"
    if not version or any(c not in allowed for c in version):
        print("Invalid VERSION value.", file=sys.stderr)
        return 1
    if not (BUILD / EXE).is_file():
        print("Windows build missing. Run developer_kit/build.py first.", file=sys.stderr)
        return 1

    arch = platform.machine().lower() or "unknown"
    name = f"NTEGraphicsInjector-{version}-windows-{arch}"
    destination = RELEASES / (name + ".zip")
    if destination.exists():
        print(f"Refusing to overwrite existing release: {destination}", file=sys.stderr)
        return 1

    RELEASES.mkdir(parents=True, exist_ok=True)
    (ROOT / "build").mkdir(parents=True, exist_ok=True)
    launcher = (
        "@echo off" + chr(13) + chr(10)
        + "setlocal" + chr(13) + chr(10)
        + chr(34) + "%~dp0NTEGraphicsInjector"
        + chr(92) + EXE + chr(34) + " %*" + chr(13) + chr(10)
        + "exit /b " + "%errorlevel%" + chr(13) + chr(10)
    )
    readme = (
        "NTE Graphics Injector " + version + chr(10)
        + "Windows release" + chr(10) + chr(10)
        + "Extract this archive, then run run.bat." + chr(10)
        + "Keep the complete NTEGraphicsInjector folder together." + chr(10)
        + "This is a native Windows build for " + arch + "." + chr(10)
        + "Linux builds must be produced separately." + chr(10)
        + chr(10)
        + "WINDOWS DISPLAY AND COLOR LIMITATIONS" + chr(10)
        + "This Windows release does not support ICC profile assignment or "
        + "application, DDC/CI monitor controls, or display/color "
        + "configuration. Use Windows settings for display and color "
        + "management." + chr(10)
    )

    temporary_archive = None
    try:
        with tempfile.TemporaryDirectory(prefix="nte-win-", dir=ROOT / "build") as temp:
            stage = Path(temp) / name
            stage.mkdir()
            shutil.copytree(BUILD, stage / "NTEGraphicsInjector")
            (stage / "run.bat").write_bytes(launcher.encode("ascii"))
            (stage / "README.txt").write_text(readme, encoding="utf-8")
            license_file = ROOT / "LICENSE"
            if license_file.is_file():
                shutil.copy2(license_file, stage / "LICENSE")

            with tempfile.NamedTemporaryFile(
                prefix="nte-release-", suffix=".tmp",
                dir=RELEASES, delete=False
            ) as handle:
                temporary_archive = Path(handle.name)

            with zipfile.ZipFile(
                temporary_archive, "w", zipfile.ZIP_DEFLATED
            ) as archive:
                for item in sorted(stage.rglob("*")):
                    if item.is_file():
                        archive.write(item, item.relative_to(stage.parent))

        if destination.exists():
            raise FileExistsError(f"Refusing to overwrite: {destination}")
        os.rename(temporary_archive, destination)
        temporary_archive = None
        print(f"Windows release created: {destination}")
        print(f"Size: {destination.stat().st_size / (1024 * 1024):.1f} MB")
        return 0
    finally:
        if temporary_archive is not None:
            temporary_archive.unlink(missing_ok=True)

if __name__ == "__main__":
    raise SystemExit(main())
