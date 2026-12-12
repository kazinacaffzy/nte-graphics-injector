"""Shared cross-platform services for NTE Graphics Injector."""

from .paths import (
    detect_platform,
    app_data_dir,
    steam_library_roots,
    resolve_config_dir,
    find_config_dir,
)

__all__ = [
    "detect_platform",
    "app_data_dir",
    "steam_library_roots",
    "resolve_config_dir",
    "find_config_dir",
]
