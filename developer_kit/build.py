#!/usr/bin/env python3
"""
NTE Graphics Injector native application builder.

Builds the canonical project source for the current operating system.
Run with the developer kit's build virtual environment.
"""

from __future__ import annotations

import argparse
import importlib.util
import py_compile
import subprocess
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
SOURCE_FILE = PROJECT_ROOT / "nte_graphics_injector.py"
VERSION_FILE = PROJECT_ROOT / "VERSION"


def check_dependencies() -> None:
    required = ("PyInstaller", "tkinterdnd2", "PIL")
    missing = [
        name for name in required
        if importlib.util.find_spec(name) is None
    ]

    if missing:
        raise RuntimeError(
            "Missing build dependencies: "
            + ", ".join(missing)
            + "\nInstall developer_kit/requirements-build.txt"
        )


def get_platform() -> str:
    if sys.platform.startswith("linux"):
        return "linux"

    if sys.platform == "win32":
        return "windows"

    raise RuntimeError(
        f"Unsupported build platform: {sys.platform}"
    )


def validate_source() -> None:
    if not SOURCE_FILE.is_file():
        raise FileNotFoundError(
            f"Canonical application source missing: {SOURCE_FILE}"
        )

    if not VERSION_FILE.is_file():
        raise FileNotFoundError(
            f"VERSION file missing: {VERSION_FILE}"
        )

    version = VERSION_FILE.read_text(
        encoding="utf-8"
    ).strip()

    if not version:
        raise RuntimeError("VERSION file is empty.")

    py_compile.compile(
        str(SOURCE_FILE),
        doraise=True,
    )

    platform_package = PROJECT_ROOT / "nte_platform"

    if not platform_package.is_dir():
        raise FileNotFoundError(
            f"Platform package missing: {platform_package}"
        )

    for module in platform_package.glob("*.py"):
        py_compile.compile(str(module), doraise=True)

    print(f"Project version: {version}")
    print("Source syntax validation passed.")


def build_application(name: str, console: bool) -> Path:
    platform_name = get_platform()

    output_dir = PROJECT_ROOT / "dist" / platform_name
    work_dir = PROJECT_ROOT / "build" / platform_name
    spec_dir = PROJECT_ROOT / "build" / "spec"

    output_dir.mkdir(parents=True, exist_ok=True)
    work_dir.mkdir(parents=True, exist_ok=True)
    spec_dir.mkdir(parents=True, exist_ok=True)

    command = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onedir",
        "--name", name,
        "--distpath", str(output_dir),
        "--workpath", str(work_dir),
        "--specpath", str(spec_dir),
        "--paths", str(PROJECT_ROOT),
        "--collect-all", "tkinterdnd2",
        "--collect-all", "PIL",
        "--collect-submodules", "nte_platform",
    ]

    if platform_name == "windows":
        from PIL import Image

        icon_source = PROJECT_ROOT / "developer_kit" / "assets" / "app_icon.png"
        icon_file = PROJECT_ROOT / "build" / "NTEGraphicsInjector.ico"

        if icon_source.is_file():
            with Image.open(icon_source) as image:
                image.convert("RGBA").save(
                    icon_file,
                    format="ICO",
                    sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)],
                )
            command.extend(["--icon", str(icon_file)])
        else:
            raise FileNotFoundError(f"Windows application icon missing: {icon_source}")

    command.append("--console" if console else "--windowed")
    command.append(str(SOURCE_FILE))

    print("\nStarting native application build:")
    print(" ".join(command))
    print()

    subprocess.run(
        command,
        cwd=PROJECT_ROOT,
        check=True,
    )

    application_dir = output_dir / name

    if not application_dir.is_dir():
        raise RuntimeError(
            f"Build output directory not found: {application_dir}"
        )

    print("\nBuild completed successfully.")
    print(f"Platform: {platform_name}")
    print(f"Application: {application_dir}")

    return application_dir


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Build NTE Graphics Injector."
    )

    parser.add_argument(
        "--name",
        default="NTEGraphicsInjector",
        help="Application output name.",
    )

    parser.add_argument(
        "--console",
        action="store_true",
        help="Keep a console window for diagnostic output.",
    )

    args = parser.parse_args()

    try:
        check_dependencies()
        validate_source()
        build_application(args.name, args.console)

    except (
        FileNotFoundError,
        RuntimeError,
        subprocess.CalledProcessError,
        py_compile.PyCompileError,
    ) as error:
        print(f"\nBUILD FAILED: {error}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
