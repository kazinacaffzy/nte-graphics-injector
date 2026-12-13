
"""Cross-platform Steam and NTE configuration path discovery."""

import ntpath
import posixpath
import os
import shutil
import re
import sys



def _windows_steam_registry_paths():
    """Return Steam install paths registered in the Windows registry."""
    try:
        import winreg
    except ImportError:
        return []

    locations = (
        (winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Valve\Steam"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam"),
    )

    paths = []
    seen = set()

    for hive, key_name in locations:
        try:
            with winreg.OpenKey(hive, key_name) as key:
                value, _ = winreg.QueryValueEx(key, "InstallPath")
        except OSError:
            continue

        if not isinstance(value, str) or not value.strip():
            continue

        value = ntpath.normpath(value.strip())
        normalized = value.casefold()

        if normalized not in seen:
            seen.add(normalized)
            paths.append(value)

    return paths

STEAM_APP_ID = "4508340"

CONFIG_PARTS = (
    "Saved_GlobalSteam",
    "Config",
    "Windows",
)

PROTON_PARTS = (
    "steamapps",
    "compatdata",
    STEAM_APP_ID,
    "pfx",
    "drive_c",
    "users",
    "steamuser",
    "AppData",
    "Local",
    "HT",
    *CONFIG_PARTS,
)


def detect_platform(system=None):
    """Return the supported operating system name."""
    value = (system or sys.platform).lower()

    if value.startswith("win"):
        return "windows"

    if value.startswith("linux"):
        return "linux"

    raise RuntimeError(f"Unsupported operating system: {value}")


def app_data_dir(system=None, env=None, home=None):
    """Return the application-specific writable data directory."""
    platform = detect_platform(system)
    env = os.environ if env is None else env
    home = home or os.path.expanduser("~")

    if platform == "windows":
        base = env.get("APPDATA") or env.get("LOCALAPPDATA")

        if not base:
            raise RuntimeError("Windows APPDATA is unavailable")

        return ntpath.join(base, "NTE Graphics Injector")

    base = env.get("XDG_DATA_HOME")

    if not base or not posixpath.isabs(base):
        base = posixpath.join(home, ".local", "share")

    return posixpath.join(base, "nte-graphics-injector")




def migrate_legacy_app_data(legacy_home, destination):
    "Copy legacy user data without overwriting destination files."
    os.makedirs(destination, exist_ok=True)
    copied = []

    filenames = (
        ".nte_settings.json",
        ".nte_custom_profiles.json",
        ".nte_display_state.json",
        ".nte_preview_image",
        ".nte_preview_dir",
    )

    for filename in filenames:
        source = os.path.join(legacy_home, filename)
        target = os.path.join(destination, filename)
        if os.path.isfile(source) and not os.path.exists(target):
            shutil.copy2(source, target)
            copied.append(filename)

    source_backups = os.path.join(legacy_home, ".nte_backups")
    target_backups = os.path.join(destination, ".nte_backups")

    if os.path.isdir(source_backups):
        for current, directories, files in os.walk(source_backups):
            relative = os.path.relpath(current, source_backups)
            target_dir = target_backups if relative == "." else os.path.join(target_backups, relative)
            os.makedirs(target_dir, exist_ok=True)
            for filename in files:
                source = os.path.join(current, filename)
                target = os.path.join(target_dir, filename)
                if not os.path.exists(target):
                    shutil.copy2(source, target)
                    copied.append(os.path.relpath(target, destination))

    return copied


def parse_steam_library_vdf(text):
    """Extract library paths from Steam libraryfolders.vdf."""
    result = []
    pattern = r'"path"\s*"((?:\\.|[^"\\])*)"'

    for match in re.finditer(pattern, text, re.I):
        path = match.group(1)
        path = path.replace("\\\\", "\\").replace('\\"', '"')

        if path:
            result.append(path)

    return result


def steam_library_roots(system=None, env=None, home=None):
    """Find Steam installation and library directories."""
    platform = detect_platform(system)
    env = os.environ if env is None else env
    home = home or os.path.expanduser("~")

    if platform == "windows":
        bases = []

        # Explicit Steam path takes priority.
        if env.get("STEAM_PATH"):
            bases.append(env["STEAM_PATH"])

        # Check registered Steam installations before standard locations.
        bases.extend(_windows_steam_registry_paths())

        # Standard Windows Steam installation locations.
        for key in ("PROGRAMFILES(X86)", "PROGRAMFILES"):
            if env.get(key):
                bases.append(ntpath.join(env[key], "Steam"))

        join = ntpath.join
        normalize = ntpath.normpath

    else:
        bases = [
            os.path.join(home, ".local/share/Steam"),
            os.path.join(home, ".steam/steam"),
            os.path.join(
                home,
                ".var/app/com.valvesoftware.Steam",
                ".local/share/Steam",
            ),
        ]

        join = os.path.join
        normalize = os.path.normpath

    roots = []
    seen = set()

    def add(path):
        if not path:
            return

        path = normalize(path)

        key = (
            path.casefold()
            if platform == "windows"
            else os.path.realpath(path)
        )

        if key not in seen:
            seen.add(key)
            roots.append(path)

    for base in bases:
        add(base)

        vdf = join(
            base,
            "steamapps",
            "libraryfolders.vdf",
        )

        try:
            with open(
                vdf,
                encoding="utf-8",
                errors="replace",
            ) as stream:
                for path in parse_steam_library_vdf(stream.read()):
                    add(path)

        except OSError:
            pass

    return roots


def resolve_config_dir(
    root=None,
    system=None,
    env=None,
    isdir=os.path.isdir,
):
    """Resolve an NTE configuration directory from a supplied path."""
    platform = detect_platform(system)
    env = os.environ if env is None else env

    if platform == "windows":
        pathmod = ntpath

        root = root or env.get("LOCALAPPDATA")

        if not root:
            raise RuntimeError(
                "LOCALAPPDATA unavailable; set NTE_CONFIG_DIR"
            )

        path = pathmod.normpath(root)
        lower = path.casefold()

        suffix = pathmod.join(*CONFIG_PARTS).casefold()

        if lower.endswith(suffix):
            return path

        base = pathmod.basename(path).casefold()
        parent = pathmod.basename(
            pathmod.dirname(path)
        ).casefold()

        if base == "windows" and parent == "config":
            return path

        if base == "config":
            return pathmod.join(path, "Windows")

        if base == "saved_globalsteam":
            return pathmod.join(path, "Config", "Windows")

        if base == "ht":
            return pathmod.join(path, *CONFIG_PARTS)

        local = env.get("LOCALAPPDATA")

        if local:
            return pathmod.join(
                local,
                "HT",
                *CONFIG_PARTS,
            )

        return pathmod.join(
            path,
            "HT",
            *CONFIG_PARTS,
        )

    path = os.path.abspath(
        os.path.expanduser(
            root or os.path.join(
                os.path.expanduser("~"),
                ".local",
                "share",
                "Steam",
            )
        )
    )

    lower = os.path.normpath(path).lower()

    suffix = os.path.normpath(
        os.path.join(*CONFIG_PARTS)
    ).lower()

    if lower.endswith(os.sep + suffix) or lower.endswith(suffix):
        return path

    base = os.path.basename(path).lower()
    parent = os.path.basename(
        os.path.dirname(path)
    ).lower()

    if base == "windows" and parent == "config":
        return path

    if base == "config":
        return os.path.join(path, "Windows")

    if base == "saved_globalsteam":
        return os.path.join(path, "Config", "Windows")

    candidates = (
        os.path.join(path, *CONFIG_PARTS),
        os.path.join(path, "Config", "Windows"),
        os.path.join(path, *PROTON_PARTS),
    )

    for candidate in candidates:
        if isdir(candidate):
            return candidate

    if base == "ht":
        return os.path.join(path, *CONFIG_PARTS)

    return os.path.join(path, *PROTON_PARTS)


def find_config_dir(
    system=None,
    env=None,
    home=None,
    exists=os.path.isdir,
):
    """Find the NTE configuration directory for the current platform."""
    platform = detect_platform(system)
    env = os.environ if env is None else env

    override = str(
        env.get("NTE_CONFIG_DIR", "")
    ).strip()

    if override:
        return resolve_config_dir(
            override,
            platform,
            env,
            exists,
        )

    if platform == "windows":
        local = env.get("LOCALAPPDATA")

        if not local:
            raise RuntimeError(
                "LOCALAPPDATA unavailable; set NTE_CONFIG_DIR"
            )

        return ntpath.join(
            local,
            "HT",
            *CONFIG_PARTS,
        )

    roots = steam_library_roots(
        platform,
        env,
        home,
    )

    for root in roots:
        candidate = resolve_config_dir(
            root,
            platform,
            env,
            exists,
        )

        if exists(candidate):
            return candidate

    return resolve_config_dir(
        roots[0] if roots else None,
        platform,
        env,
        exists,
    )
