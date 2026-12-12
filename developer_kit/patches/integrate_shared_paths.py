
from pathlib import Path
from datetime import datetime
import shutil

SOURCE = Path("nte_graphics_injector.py")

IMPORT_OLD = (
    "from nte_platform.processes import find_game_processes "
    "as _platform_find_game_processes\n"
)

IMPORT_NEW = IMPORT_OLD + (
    "from nte_platform.paths import (\n"
    "    steam_library_roots as _platform_steam_library_roots,\n"
    "    resolve_config_dir as _platform_resolve_config_dir,\n"
    "    find_config_dir as _platform_find_config_dir,\n"
    ")\n"
)

if not SOURCE.is_file():
    raise SystemExit("ERROR: Main application source not found.")

source = SOURCE.read_text(encoding="utf-8")

if "from nte_platform.paths import (" in source:
    raise SystemExit("STOP: Shared path backend already integrated.")

if IMPORT_OLD not in source:
    raise SystemExit("STOP: Expected process import not found.")

updated = source.replace(IMPORT_OLD, IMPORT_NEW, 1)

# Calculate positions AFTER inserting imports.
start = updated.find("STEAM_ROOTS = [")
end_marker = "BASE_PATH = find_config_dir()"
end = updated.find(end_marker, start)

if start < 0 or end < 0:
    raise SystemExit("STOP: Original path block not found.")

end += len(end_marker)

replacement = '''def steam_library_roots():
    """Return Steam library roots using the shared platform backend."""
    return _platform_steam_library_roots()


def resolve_config_dir(root=None):
    """Resolve the NTE configuration directory."""
    return _platform_resolve_config_dir(root)


def find_config_dir():
    """Discover the NTE configuration directory."""
    return _platform_find_config_dir()


BASE_PATH = find_config_dir()'''

updated = updated[:start] + replacement + updated[end:]

# Refuse to write invalid Python.
try:
    compile(updated, str(SOURCE), "exec")
except SyntaxError as error:
    raise SystemExit(f"STOP: Generated source is invalid: {error}")

backup = SOURCE.with_name(
    SOURCE.name + ".bak-shared-paths-" +
    datetime.now().strftime("%Y%m%d-%H%M%S-%f")
)

shutil.copy2(SOURCE, backup)

SOURCE.write_text(updated, encoding="utf-8")

print("Shared path backend integrated successfully.")
print("Backup:", backup)
print("Syntax validation passed before writing.")
