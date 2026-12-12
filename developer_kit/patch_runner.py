
#!/usr/bin/env python3
"""
NTE Graphics Injector Developer Kit - Patch Runner

The canonical patch scripts live in:
    developer_kit/patches/

Scripts are executed from the project root so their relative
paths resolve to the canonical application source.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

from devkit import get_project_root


def available_patches(root: Path) -> list[Path]:
    """Find patch scripts in the canonical developer-kit folder."""

    patch_dir = root / "developer_kit" / "patches"

    if not patch_dir.is_dir():
        raise FileNotFoundError(
            f"Developer-kit patch directory not found: {patch_dir}"
        )

    prefixes = ("patch_", "fix_", "add_", "integrate_", "guard_")

    return sorted(
        path
        for path in patch_dir.glob("*.py")
        if path.is_file()
        and path.name.startswith(prefixes)
    )


def run_patch(name: str) -> int:
    """Run one selected developer-kit patch."""

    root = get_project_root()
    patches = available_patches(root)

    matches = [
        path for path in patches
        if path.name == name
    ]

    if not matches:
        print(f"ERROR: Developer-kit patch not found: {name}")
        print("\nAvailable patches:")

        for patch in patches:
            print(f"  {patch.name}")

        return 1

    script = matches[0]

    print("NTE Graphics Injector Developer Kit")
    print(f"Project: {root}")
    print(f"Patch:   {script.relative_to(root)}")
    print(f"Target:  {root / 'nte_graphics_injector.py'}")
    print("Working directory: project root")
    print("-" * 55)

    result = subprocess.run(
        [sys.executable, str(script)],
        cwd=root,
        check=False,
    )

    print("-" * 55)
    print(f"Patch exit code: {result.returncode}")

    return result.returncode


def main() -> int:
    parser = argparse.ArgumentParser(
        description="NTE Graphics Injector Developer Kit patch runner"
    )

    parser.add_argument(
        "patch",
        nargs="?",
        help="Patch filename to execute",
    )

    parser.add_argument(
        "--list",
        action="store_true",
        help="List canonical developer-kit patches",
    )

    args = parser.parse_args()
    root = get_project_root()

    if args.list:
        print("Canonical developer-kit patches:\n")

        for patch in available_patches(root):
            print(f"  {patch.name}")

        return 0

    if not args.patch:
        parser.print_help()
        return 0

    return run_patch(args.patch)


if __name__ == "__main__":
    raise SystemExit(main())
