
#!/usr/bin/env python3
"""Install or safely update the NTE Graphics Injector Linux release."""

from __future__ import annotations

import argparse
import os
import shutil
import sys
import tarfile
import tempfile
from datetime import datetime
from pathlib import Path

from PIL import Image


PROJECT_ROOT = Path(__file__).resolve().parent.parent
VERSION = (PROJECT_ROOT / "VERSION").read_text(
    encoding="utf-8"
).strip()

ARCHITECTURE = os.uname().machine
RELEASE_NAME = f"NTEGraphicsInjector-{VERSION}-linux-{ARCHITECTURE}"
ARCHIVE = PROJECT_ROOT / "releases" / f"{RELEASE_NAME}.tar.gz"
SOURCE_ICON = PROJECT_ROOT / "developer_kit" / "assets" / "app_icon.png"

HOME = Path.home()
INSTALL_DIR = (
    HOME / ".local" / "opt" / "nte-graphics-injector" / VERSION
)
APPLICATIONS_DIR = HOME / ".local" / "share" / "applications"
ICONS_DIR = (
    HOME / ".local" / "share" / "icons"
    / "hicolor" / "512x512" / "apps"
)

MENU_ENTRY = APPLICATIONS_DIR / "nte-graphics-injector-release.desktop"
DESKTOP_ENTRY = HOME / "Desktop" / "NTE Graphics Injector (Release).desktop"
ICON_FILE = ICONS_DIR / "nte-graphics-injector.png"

BACKUP_ROOT = (
    HOME / ".local" / "state" / "nte-graphics-injector"
    / "installer-backups"
)


def create_desktop_entry(launcher: Path) -> str:
    """Create a valid KDE-compatible desktop entry."""

    return f"""[Desktop Entry]
Type=Application
Version=1.0
Name=NTE Graphics Injector
Comment=Graphics settings injector for Neverness to Everness
Exec="{launcher}"
Path={INSTALL_DIR}
Icon={ICON_FILE}
Terminal=false
Categories=Game;
StartupNotify=true
"""


def extract_release(destination: Path) -> Path:
    """Validate and safely extract the release archive."""

    expected_root = RELEASE_NAME

    with tarfile.open(ARCHIVE, "r:gz") as archive:
        members = archive.getmembers()

        for member in members:
            member_path = Path(member.name)

            if (
                member_path.is_absolute()
                or ".." in member_path.parts
                or not member_path.parts
                or member_path.parts[0] != expected_root
            ):
                raise RuntimeError(
                    f"Unsafe archive path: {member.name}"
                )

        archive.extractall(destination, filter="data")

    extracted = destination / expected_root
    executable = (
        extracted / "NTEGraphicsInjector" / "NTEGraphicsInjector"
    )
    launcher = extracted / "run.sh"

    if not executable.is_file() or not launcher.is_file():
        raise RuntimeError(
            "Archive is missing its application or launcher."
        )

    if not os.access(executable, os.X_OK):
        raise RuntimeError(
            "Application executable is not executable."
        )

    return extracted


def backup_existing(targets: list[Path]) -> Path | None:
    """Back up existing managed files before an explicit update."""

    existing = [path for path in targets if path.exists()]

    if not existing:
        return None

    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    backup_dir = BACKUP_ROOT / timestamp
    backup_dir.mkdir(parents=True, exist_ok=False)

    for source in existing:
        if source.is_dir():
            shutil.copytree(source, backup_dir / source.name)
        else:
            shutil.copy2(source, backup_dir / source.name)

    return backup_dir


def install(update: bool = False) -> int:
    if not sys.platform.startswith("linux"):
        print("This installer is for Linux only.")
        return 1

    if not ARCHIVE.is_file():
        print(f"Release archive not found: {ARCHIVE}")
        return 1

    if not SOURCE_ICON.is_file():
        print(f"Project icon not found: {SOURCE_ICON}")
        return 1

    targets = [INSTALL_DIR, MENU_ENTRY, ICON_FILE]

    if DESKTOP_ENTRY.parent.is_dir():
        targets.append(DESKTOP_ENTRY)

    existing = [path for path in targets if path.exists()]

    if existing and not update:
        print("Installation stopped; managed files already exist:")
        for path in existing:
            print(f"  {path}")
        print("Use --update to back them up and replace them.")
        return 1

    for directory in (
        INSTALL_DIR.parent,
        APPLICATIONS_DIR,
        ICONS_DIR,
    ):
        directory.mkdir(parents=True, exist_ok=True)

    try:
        with tempfile.TemporaryDirectory(
            prefix="nte-install-",
            dir=INSTALL_DIR.parent,
        ) as temporary:
            staging = Path(temporary)
            extracted = extract_release(staging)

            launcher = extracted / "run.sh"
            launcher.chmod(0o755)

            staged_icon = staging / "nte-graphics-injector.png"

            with Image.open(SOURCE_ICON) as source:
                icon = source.convert("RGBA")
                icon.thumbnail((512, 512), Image.Resampling.LANCZOS)
                icon.save(staged_icon, format="PNG")

            if update:
                backup_dir = backup_existing(targets)
                if backup_dir:
                    print(f"Existing files backed up to: {backup_dir}")

            if INSTALL_DIR.exists():
                shutil.rmtree(INSTALL_DIR)

            shutil.copytree(extracted, INSTALL_DIR)

            installed_launcher = INSTALL_DIR / "run.sh"
            installed_launcher.chmod(0o755)

            shutil.copy2(staged_icon, ICON_FILE)

            desktop_text = create_desktop_entry(installed_launcher)

            MENU_ENTRY.write_text(
                desktop_text,
                encoding="utf-8",
            )
            MENU_ENTRY.chmod(0o755)

            if DESKTOP_ENTRY.parent.is_dir():
                DESKTOP_ENTRY.write_text(
                    desktop_text,
                    encoding="utf-8",
                )
                DESKTOP_ENTRY.chmod(0o755)

        print("\nNTE Graphics Injector installed successfully.")
        print(f"Version: {VERSION}")
        print(f"Architecture: {ARCHITECTURE}")
        print(f"Application: {INSTALL_DIR}")
        print(f"Menu entry: {MENU_ENTRY}")
        print(f"Icon: {ICON_FILE}")

        if DESKTOP_ENTRY.exists():
            print(f"Desktop shortcut: {DESKTOP_ENTRY}")

        print("\nFind NTE Graphics Injector in the KDE application menu.")
        return 0

    except Exception as error:
        print(f"Installation failed: {error}", file=sys.stderr)
        return 1


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Install the NTE Graphics Injector Linux release."
    )
    parser.add_argument(
        "--update",
        action="store_true",
        help="Back up and replace this installer's managed files.",
    )
    args = parser.parse_args()

    return install(update=args.update)


if __name__ == "__main__":
    raise SystemExit(main())
