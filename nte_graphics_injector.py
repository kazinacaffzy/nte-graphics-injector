#!/usr/bin/env python3
"""
Caffzy Graphics Prog Inject
Graphical tweak injector for NTE: Neverness to Everness (Steam, AppID 4508340).
Release v6.1.4 - Caffzy Graphic Programming Injector
"""

import glob
import json
import os
import queue
import re
import shutil
import smtplib
import ssl
import stat
import subprocess
import threading
import tkinter as tk
from datetime import datetime
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from tkinter import filedialog, ttk
from nte_platform.processes import find_game_processes as _platform_find_game_processes
from nte_platform.paths import (
    steam_library_roots as _platform_steam_library_roots,
    resolve_config_dir as _platform_resolve_config_dir,
    find_config_dir as _platform_find_config_dir,
    app_data_dir as _platform_app_data_dir,
    migrate_legacy_app_data as _platform_migrate_legacy_app_data,
)

try:
    from tkinterdnd2 import DND_FILES, TkinterDnD
    HAS_DND = True
except ImportError:
    DND_FILES = None
    TkinterDnD = None
    HAS_DND = False

try:
    from PIL import Image, ImageEnhance, ImageTk
    HAS_PIL = True
except ImportError:
    HAS_PIL = False

# ─────────────────────────────────────────────────────────────────────────────
# OPERATIONAL CONFIG
# ─────────────────────────────────────────────────────────────────────────────
VERSION = "6.1.4"
STEAM_APP_ID = "4508340"
HOME = os.path.expanduser("~")

def steam_library_roots():
    """Return Steam library roots using the shared platform backend."""
    return _platform_steam_library_roots()


def resolve_config_dir(root=None):
    """Resolve the NTE configuration directory."""
    return _platform_resolve_config_dir(root)


def find_config_dir():
    """Discover the NTE configuration directory."""
    return _platform_find_config_dir()


BASE_PATH = find_config_dir()

# Linux keeps its existing storage paths. Windows uses AppData.
if os.name == "nt":
    APP_DATA_DIR = _platform_app_data_dir()
    _platform_migrate_legacy_app_data(HOME, APP_DATA_DIR)
else:
    APP_DATA_DIR = HOME

BACKUP_DIR = os.path.join(APP_DATA_DIR, ".nte_backups")
CUSTOM_PROFILES_FILE = os.path.join(APP_DATA_DIR, ".nte_custom_profiles.json")
SETTINGS_FILE = os.path.join(APP_DATA_DIR, ".nte_settings.json")
DISPLAY_STATE_FILE = os.path.join(APP_DATA_DIR, ".nte_display_state.json")
PREVIEW_IMAGE_FILE = os.path.join(APP_DATA_DIR, ".nte_preview_image")
PREVIEW_DIR_FILE = os.path.join(APP_DATA_DIR, ".nte_preview_dir")
SUPPORT_EMAIL = "zacxs@outlook.com"
DEFAULT_PROFILE = "Caffzy Dark Realism"

MARKER = "; Injected by Caffzy Graphics Prog Inject"
# Engine.ini is the only file this tool writes, backs up or restores.
CONFIG_FILES = ("Engine.ini",)
# Scalability.ini and GameUserSettings.ini are protected and never written
# (inotify showed ATTRIB/OPEN/MODIFY/DELETE/CREATE churn on Engine.ini, and
# GameUserSettings.ini holds brightness/saturation/menu settings). They are
# never written, chmod'd, backed up over or purged by this tool.
PROTECTED_FILES = ("gameusersettings.ini", "scalability.ini")
GAME_EXE_NAME = "NTEGlobalGame.exe / HTGame.exe"
GAME_EXE_RE = re.compile(rb"(?:htgame|nteglobalgame)[^\x00]*\.exe")
# Anything that could change brightness / saturation / exposure / tonemapping,
# plus sg.* levels, is rejected before a single byte is written.
FORBIDDEN_CVAR_RE = re.compile(
    r"^(?:sg\.|.*(?:brightness|gamma|saturation|exposure|tonemap|"
    r"color[._-]*grading)|(?:.*[._])?lut(?:[._].*|$)|r\.Color\.|r\.DisplayGamma|r\.EyeAdaptation|"
    r"r\.DefaultFeature\.AutoExposure|r\.HDR|r\.Bloom\.|r\.Contrast)", re.I)
RW_MODE = stat.S_IRUSR | stat.S_IWUSR | stat.S_IRGRP | stat.S_IROTH
LOCK_MODE = stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH
MAX_ROLLING_BACKUPS = 10
MAX_BACKUPS = MAX_ROLLING_BACKUPS  # compatibility alias for older integrations
MAX_VRAM_POOL_RATIO = 0.60
DEFAULT_VRAM_POOL_RATIO = 0.55
MIN_DDC_CONTRAST = 25
MIN_COLOR_TEMP_K = 2700
MAX_COLOR_TEMP_K = 12000
IMAGE_EXTS = ("*.png", "*.jpg", "*.jpeg", "*.webp", "*.bmp")

DEFAULT_SETTINGS = {
    "lock": True,
    "profile": DEFAULT_PROFILE,
    # Display & Color Hardware tab. Everything here is opt-in and OFF by default.
    "display_with_injection": False,
    "display_inc_contrast": False,
    "display_inc_preset": False,
    "display_inc_icc": False,
    "display_contrast": 50,
    "display_preset": "",
    "display_icc_path": "",
    "display_monitor": "",
    "display_index": None,
    "display_kde_output": "",
    "display_auto_apply_profile": True,
    "force_dx12": False,
    "config_dir_override": "",
    "game_executable_path": "",
    "preset_overrides": {},
    "quality_overrides": {},
    "profile_screenshots": {},
    "nanite_disabled_profiles": {},
    "hardware_rt_profiles": {},
}

THEME = {
    "bg":       "#0b1020",
    "panel":    "#111a2e",
    "field":    "#17233b",
    "trough":   "#24334f",
    "border":   "#2b3d5b",
    "fg":       "#e8eef8",
    "fg_dim":   "#a7b4c8",
    "accent":   "#4f8cff",
    "info":     "#38bdf8",
    "success":  "#34d399",
    "warn":     "#fbbf24",
    "danger":   "#fb7185",
}

# ─────────────────────────────────────────────────────────────────────────────
# Lumen-only tuning surface. The live injector writes only the managed block
# in Engine.ini; GameUserSettings.ini and Scalability.ini remain protected.
# Controls are clamped to conservative UE5 CVar ranges. Preview-only and
# non-Lumen controls are intentionally excluded from the tuning UI.
# CVar support is build-dependent: NTE may ignore variables not exposed by
# its shipped engine build.
# ─────────────────────────────────────────────────────────────────────────────

# UE renderer CVars exposed in the dedicated Graphics Quality tab.
# These are direct renderer controls, not sg.* scalability groups.
QUALITY_SPECS = [
    ("r.ViewDistanceScale", "View Distance", 0.5, 3.0, False),
    ("r.ShadowQuality", "Shadow Quality", 0, 5, True),
    ("r.Shadow.MaxResolution", "Shadow Resolution", 512, 4096, True),
    ("r.Shadow.CSM.MaxCascades", "Shadow Cascades", 1, 10, True),
    ("r.PostProcessAAQuality", "Anti-Aliasing Quality", 0, 6, True),
    ("r.MaxAnisotropy", "Texture Filtering", 1, 16, True),
    ("r.Streaming.PoolSize", "Texture Streaming Pool (MB)", 512, 8192, True),
    ("r.Streaming.MipBias", "Texture Mip Bias", -2, 4, False),
    ("r.DetailMode", "Detail Quality", 0, 2, True),
    ("r.Foliage.LODDistanceScale", "Foliage Distance", 0.5, 3.0, False),
    ("r.StaticMeshLODDistanceScale", "World Geometry LOD", 0.25, 2.0, False),
    ("r.SkeletalMeshLODBias", "Character Model LOD Bias", -2, 2, True),
    ("r.MotionBlurQuality", "Motion Blur Quality", 0, 4, True),
    ("r.DepthOfFieldQuality", "Depth of Field Quality", 0, 4, True),
    ("r.ParticleLODBias", "Effects / Particle Detail", -2, 2, True),
]
QUALITY_DEFAULTS = {
    "Caffzy Dark Realism": {"r.ViewDistanceScale": 2.0, "r.ShadowQuality": 5, "r.Shadow.MaxResolution": 2048, "r.Shadow.CSM.MaxCascades": 6, "r.PostProcessAAQuality": 4, "r.MaxAnisotropy": 16, "r.Streaming.PoolSize": 4096, "r.Streaming.MipBias": 0, "r.DetailMode": 2, "r.Foliage.LODDistanceScale": 1.6, "r.StaticMeshLODDistanceScale": 0.7, "r.SkeletalMeshLODBias": 0, "r.MotionBlurQuality": 2, "r.DepthOfFieldQuality": 2, "r.ParticleLODBias": 0},
    "Master Realism": {"r.ViewDistanceScale": 2.5, "r.ShadowQuality": 5, "r.Shadow.MaxResolution": 4096, "r.Shadow.CSM.MaxCascades": 8, "r.PostProcessAAQuality": 6, "r.MaxAnisotropy": 16, "r.Streaming.PoolSize": 4608, "r.Streaming.MipBias": -0.5, "r.DetailMode": 2, "r.Foliage.LODDistanceScale": 2.0, "r.StaticMeshLODDistanceScale": 0.5, "r.SkeletalMeshLODBias": -1, "r.MotionBlurQuality": 2, "r.DepthOfFieldQuality": 3, "r.ParticleLODBias": -1},
    "Scale DN 3": {"r.ViewDistanceScale": 1.0, "r.ShadowQuality": 3, "r.Shadow.MaxResolution": 1024, "r.Shadow.CSM.MaxCascades": 3, "r.PostProcessAAQuality": 2, "r.MaxAnisotropy": 8, "r.Streaming.PoolSize": 3072, "r.Streaming.MipBias": 0, "r.DetailMode": 1, "r.Foliage.LODDistanceScale": 1.0, "r.StaticMeshLODDistanceScale": 1.0, "r.SkeletalMeshLODBias": 0, "r.MotionBlurQuality": 1, "r.DepthOfFieldQuality": 1, "r.ParticleLODBias": 0},
    "Neon Noir": {"r.ViewDistanceScale": 1.8, "r.ShadowQuality": 4, "r.Shadow.MaxResolution": 2048, "r.Shadow.CSM.MaxCascades": 5, "r.PostProcessAAQuality": 4, "r.MaxAnisotropy": 16, "r.Streaming.PoolSize": 4096, "r.Streaming.MipBias": 0, "r.DetailMode": 2, "r.Foliage.LODDistanceScale": 1.4, "r.StaticMeshLODDistanceScale": 0.8, "r.SkeletalMeshLODBias": 0, "r.MotionBlurQuality": 1, "r.DepthOfFieldQuality": 2, "r.ParticleLODBias": 0},
    "Gritty Realism": {"r.ViewDistanceScale": 1.7, "r.ShadowQuality": 4, "r.Shadow.MaxResolution": 2048, "r.Shadow.CSM.MaxCascades": 5, "r.PostProcessAAQuality": 3, "r.MaxAnisotropy": 16, "r.Streaming.PoolSize": 3584, "r.Streaming.MipBias": 0, "r.DetailMode": 2, "r.Foliage.LODDistanceScale": 1.3, "r.StaticMeshLODDistanceScale": 0.8, "r.SkeletalMeshLODBias": 0, "r.MotionBlurQuality": 0, "r.DepthOfFieldQuality": 1, "r.ParticleLODBias": 0},
    "Vibrant Pop": {"r.ViewDistanceScale": 1.8, "r.ShadowQuality": 4, "r.Shadow.MaxResolution": 2048, "r.Shadow.CSM.MaxCascades": 5, "r.PostProcessAAQuality": 4, "r.MaxAnisotropy": 16, "r.Streaming.PoolSize": 4096, "r.Streaming.MipBias": -0.25, "r.DetailMode": 2, "r.Foliage.LODDistanceScale": 1.5, "r.StaticMeshLODDistanceScale": 0.8, "r.SkeletalMeshLODBias": 0, "r.MotionBlurQuality": 1, "r.DepthOfFieldQuality": 2, "r.ParticleLODBias": -1},
    "Vanilla Reference (Base)": {"r.ViewDistanceScale": 1.0, "r.ShadowQuality": 3, "r.Shadow.MaxResolution": 1024, "r.Shadow.CSM.MaxCascades": 3, "r.PostProcessAAQuality": 2, "r.MaxAnisotropy": 8, "r.Streaming.PoolSize": 2048, "r.Streaming.MipBias": 0, "r.DetailMode": 1, "r.Foliage.LODDistanceScale": 1.0, "r.StaticMeshLODDistanceScale": 1.0, "r.SkeletalMeshLODBias": 0, "r.MotionBlurQuality": 1, "r.DepthOfFieldQuality": 1, "r.ParticleLODBias": 0},
    "Ethereal Bloom": {"r.ViewDistanceScale": 2.0, "r.ShadowQuality": 4, "r.Shadow.MaxResolution": 2048, "r.Shadow.CSM.MaxCascades": 6, "r.PostProcessAAQuality": 4, "r.MaxAnisotropy": 16, "r.Streaming.PoolSize": 4096, "r.Streaming.MipBias": 0, "r.DetailMode": 2, "r.Foliage.LODDistanceScale": 1.6, "r.StaticMeshLODDistanceScale": 0.7, "r.SkeletalMeshLODBias": 0, "r.MotionBlurQuality": 2, "r.DepthOfFieldQuality": 4, "r.ParticleLODBias": -1},
    "Noir Afterglow": {"r.ViewDistanceScale": 1.6, "r.ShadowQuality": 4, "r.Shadow.MaxResolution": 2048, "r.Shadow.CSM.MaxCascades": 5, "r.PostProcessAAQuality": 4, "r.MaxAnisotropy": 16, "r.Streaming.PoolSize": 3584, "r.Streaming.MipBias": 0, "r.DetailMode": 2, "r.Foliage.LODDistanceScale": 1.2, "r.StaticMeshLODDistanceScale": 0.85, "r.SkeletalMeshLODBias": 0, "r.MotionBlurQuality": 0, "r.DepthOfFieldQuality": 2, "r.ParticleLODBias": 0},
    "Solaris Dreamscape": {"r.ViewDistanceScale": 2.2, "r.ShadowQuality": 5, "r.Shadow.MaxResolution": 3072, "r.Shadow.CSM.MaxCascades": 7, "r.PostProcessAAQuality": 5, "r.MaxAnisotropy": 16, "r.Streaming.PoolSize": 4096, "r.Streaming.MipBias": -0.5, "r.DetailMode": 2, "r.Foliage.LODDistanceScale": 1.8, "r.StaticMeshLODDistanceScale": 0.65, "r.SkeletalMeshLODBias": -1, "r.MotionBlurQuality": 2, "r.DepthOfFieldQuality": 3, "r.ParticleLODBias": -1},
}

GROUP_ORDER = ["GlobalIlluminationQuality"]

# (cvar, scalability group, slider label, min, max, is_int, slider category)
# max=None means the VRAM-derived texture-pool cap, resolved at runtime.
CVAR_SPECS = [
    ("r.DynamicGlobalIlluminationMethod", "GlobalIlluminationQuality", "GI Method (0 Off, 1 Lumen, 2 SSGI)", 0, 2, True, "gi"),
    ("r.Lumen.DiffuseIndirect.Allow", "GlobalIlluminationQuality", "Lumen Diffuse Indirect", 0, 1, True, "gi"),
    ("r.Lumen.DiffuseIndirect.NumDiffuseBounces", "GlobalIlluminationQuality", "Diffuse Indirect Bounces", 1, 4, True, "gi"),
    ("r.LumenScene.Radiosity", "GlobalIlluminationQuality", "Lumen Radiosity", 0, 1, True, "gi"),
    ("r.LumenScene.Radiosity.ProbeSpacing", "GlobalIlluminationQuality", "Radiosity Probe Spacing", 2, 32, True, "gi"),
    ("r.Lumen.ScreenProbeGather.DownsampleFactor", "GlobalIlluminationQuality", "Screen Probe Downsample", 8, 128, True, "gi"),
    ("r.Lumen.ScreenProbeGather.ScreenTraces", "GlobalIlluminationQuality", "GI Screen Traces", 0, 1, True, "gi"),
    ("r.Lumen.Reflections.Allow", "GlobalIlluminationQuality", "Lumen Reflections", 0, 1, True, "gi"),
    ("r.Lumen.Reflections.ScreenTraces", "GlobalIlluminationQuality", "Reflection Screen Traces", 0, 1, True, "gi"),
    ("r.Lumen.Reflections.DownsampleFactor", "GlobalIlluminationQuality", "Reflection Downsample Factor", 1, 2, True, "gi"),
    ("r.Lumen.TraceMeshSDFs.Allow", "GlobalIlluminationQuality", "Lumen Mesh SDF Tracing", 0, 1, True, "gi"),
    ("r.Lumen.TranslucencyVolume.GridPixelSize", "GlobalIlluminationQuality", "Lumen Translucency Grid Pixel Size", 8, 64, True, "gi"),
]

GROUP_KEYS = {g: [] for g in GROUP_ORDER}
for _key, _grp, *_rest in CVAR_SPECS:
    GROUP_KEYS[_grp].append(_key)
CVAR_LIMITS = {k: (lo, hi, is_int) for k, _g, _l, lo, hi, is_int, _c in CVAR_SPECS}
POW2_KEYS = {"r.Shadow.MaxResolution", "r.Shadow.MaxCSMResolution", "r.TranslucencyLightingVolumeDim"}
# Fixed extra lines (not sliders) that belong to a group.
GROUP_EXTRAS = {"TextureQuality": [("r.Streaming.LimitPoolSizeToVRAM", "1")]}
NTE_UI_FLAGS = {
    "UI.ShowLumenSettings",
    "UI.ShowRayTracingSettings",
    "UI.ShowFullRayTracingSettings",
}
NTE_EXPERIMENTAL_RT_CVARS = {
    "r.LumenScene.DirectLighting.HardwareRayTracing",
    "r.LumenScene.Radiosity.HardwareRayTracing",
}
ALLOWED_CVARS = (set(CVAR_LIMITS)
                 | {k for ex in GROUP_EXTRAS.values() for k, _ in ex}
                 | NTE_UI_FLAGS
                 | NTE_EXPERIMENTAL_RT_CVARS)

SLIDER_SPECS = [(k, l, lo, hi, ii, c) for k, _g, l, lo, hi, ii, c in CVAR_SPECS]

SLIDER_CATEGORIES = [
    ("gi", "GLOBAL ILLUMINATION & LUMEN"),
]

PRESET_BASE = {
    "r.DynamicGlobalIlluminationMethod": 1,
    "r.Lumen.DiffuseIndirect.Allow": 1,
    "r.Lumen.DiffuseIndirect.NumDiffuseBounces": 2,
    "r.LumenScene.Radiosity": 1,
    "r.LumenScene.Radiosity.ProbeSpacing": 4,
    "r.Lumen.ScreenProbeGather.DownsampleFactor": 20,
    "r.Lumen.ScreenProbeGather.ScreenTraces": 1,
    "r.Lumen.Reflections.Allow": 1,
    "r.Lumen.Reflections.ScreenTraces": 1,
    "r.Lumen.Reflections.DownsampleFactor": 1,
    "r.Lumen.TraceMeshSDFs.Allow": 1,
    "r.Lumen.TranslucencyVolume.GridPixelSize": 32,
}

# Presets only override quality emphasis. They never carry color/brightness data.
FACTORY_PRESETS = {
    "Caffzy Dark Realism": {
        "r.Lumen.DiffuseIndirect.NumDiffuseBounces": 2,
        "r.LumenScene.Radiosity.ProbeSpacing": 4,
        "r.Lumen.ScreenProbeGather.DownsampleFactor": 20,
        "r.Lumen.TranslucencyVolume.GridPixelSize": 32,
    },
    "Master Realism": {
        "r.Lumen.DiffuseIndirect.NumDiffuseBounces": 4,
        "r.LumenScene.Radiosity.ProbeSpacing": 2,
        "r.Lumen.ScreenProbeGather.DownsampleFactor": 12,
        "r.Lumen.TraceMeshSDFs.Allow": 1,
        "r.Lumen.TranslucencyVolume.GridPixelSize": 16,
    },
    "Scale DN 3": {
        "r.Lumen.DiffuseIndirect.NumDiffuseBounces": 2,
        "r.LumenScene.Radiosity.ProbeSpacing": 8,
        "r.Lumen.ScreenProbeGather.DownsampleFactor": 32,
        "r.Lumen.TranslucencyVolume.GridPixelSize": 48,
    },
    "Neon Noir": {
        "r.Lumen.DiffuseIndirect.NumDiffuseBounces": 3,
        "r.LumenScene.Radiosity.ProbeSpacing": 4,
        "r.Lumen.ScreenProbeGather.DownsampleFactor": 16,
        "r.Lumen.Reflections.ScreenTraces": 1,
        "r.Lumen.TranslucencyVolume.GridPixelSize": 24,
    },
    "Gritty Realism": {
        "r.Lumen.DiffuseIndirect.NumDiffuseBounces": 2,
        "r.LumenScene.Radiosity.ProbeSpacing": 6,
        "r.Lumen.ScreenProbeGather.DownsampleFactor": 24,
        "r.Lumen.ScreenProbeGather.ScreenTraces": 0,
        "r.Lumen.TranslucencyVolume.GridPixelSize": 32,
    },
    "Vibrant Pop": {
        "r.Lumen.DiffuseIndirect.NumDiffuseBounces": 2,
        "r.LumenScene.Radiosity.ProbeSpacing": 12,
        "r.Lumen.ScreenProbeGather.DownsampleFactor": 48,
        "r.Lumen.TraceMeshSDFs.Allow": 0,
        "r.Lumen.TranslucencyVolume.GridPixelSize": 48,
    },
    "Vanilla Reference (Base)": {},
    "Ethereal Bloom": {
        "r.Lumen.DiffuseIndirect.NumDiffuseBounces": 3,
        "r.LumenScene.Radiosity.ProbeSpacing": 3,
        "r.Lumen.ScreenProbeGather.DownsampleFactor": 16,
        "r.Lumen.ScreenProbeGather.ScreenTraces": 1,
        "r.Lumen.Reflections.ScreenTraces": 1,
        "r.Lumen.TranslucencyVolume.GridPixelSize": 16,
    },
    "Noir Afterglow": {
        "r.Lumen.DiffuseIndirect.NumDiffuseBounces": 2,
        "r.LumenScene.Radiosity.ProbeSpacing": 6,
        "r.Lumen.ScreenProbeGather.DownsampleFactor": 24,
        "r.Lumen.ScreenProbeGather.ScreenTraces": 0,
        "r.Lumen.Reflections.ScreenTraces": 1,
        "r.Lumen.TranslucencyVolume.GridPixelSize": 32,
    },
    "Solaris Dreamscape": {
        "r.Lumen.DiffuseIndirect.NumDiffuseBounces": 4,
        "r.LumenScene.Radiosity.ProbeSpacing": 2,
        "r.Lumen.ScreenProbeGather.DownsampleFactor": 12,
        "r.Lumen.TraceMeshSDFs.Allow": 1,
        "r.Lumen.TranslucencyVolume.GridPixelSize": 8,
    },
}

DISPLAY_PROFILE_PRESETS = {
    "Caffzy Dark Realism": {"contrast": 50, "preset": "6500 K (0x05)", "kelvin": 6500},
    "Master Realism": {"contrast": 52, "preset": "6500 K (0x05)", "kelvin": 6500},
    "Scale DN 3": {"contrast": 48, "preset": "6500 K (0x05)", "kelvin": 6500},
    "Neon Noir": {"contrast": 52, "preset": "7500 K (0x06)", "kelvin": 7500},
    "Gritty Realism": {"contrast": 48, "preset": "5000 K (0x04)", "kelvin": 5000},
    "Vibrant Pop": {"contrast": 55, "preset": "7500 K (0x06)", "kelvin": 7500},
    "Vanilla Reference (Base)": {"contrast": 50, "preset": "6500 K (0x05)", "kelvin": 6500},
    "Ethereal Bloom": {"contrast": 52, "preset": "6500 K (0x05)", "kelvin": 6500},
    "Noir Afterglow": {"contrast": 50, "preset": "5000 K (0x04)", "kelvin": 5000},
    "Solaris Dreamscape": {"contrast": 54, "preset": "7500 K (0x06)", "kelvin": 7500},
}



def scan_system_vram_linux():
    best = 0
    try:
        for card in os.listdir("/sys/class/drm/"):
            if card.startswith("card") and "-" not in card:
                path = f"/sys/class/drm/{card}/device/mem_info_vram_total"
                try:
                    with open(path) as f:
                        best = max(best, int(f.read().strip()) // (1024 * 1024))
                except (OSError, ValueError):
                    pass
    except OSError:
        pass
    if best <= 0:
        try:
            out = subprocess.run(["nvidia-smi", "--query-gpu=memory.total", "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=3)
            vals = [int(x) for x in out.stdout.split() if x.strip().isdigit()]
            if vals:
                best = max(vals)
        except (OSError, subprocess.SubprocessError, ValueError):
            pass
    return max(1024, best) if best > 0 else 4096


def load_json_dict(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def strip_secret_settings(value):
    """Drop password-like keys before settings are serialized to disk."""
    if isinstance(value, dict):
        cleaned = {}
        for key, item in value.items():
            key_text = str(key).lower().replace("-", "_")
            if any(token in key_text for token in ("password", "passwd", "smtp_pass", "smtp_pwd")):
                continue
            cleaned[key] = strip_secret_settings(item)
        return cleaned
    if isinstance(value, list):
        return [strip_secret_settings(item) for item in value]
    if isinstance(value, tuple):
        return [strip_secret_settings(item) for item in value]
    return value


def save_settings_file(settings, path=SETTINGS_FILE):
    """Persist compatible settings without ever writing SMTP/password fields."""
    with open(path, "w", encoding="utf-8") as f:
        json.dump(strip_secret_settings(settings), f, indent=2)


def newest_file(paths):
    paths = [p for p in paths if os.path.isfile(p)]
    return max(paths, key=os.path.getmtime) if paths else None


def steam_screenshot_dirs():
    dirs = []
    for root in steam_library_roots():
        dirs += glob.glob(os.path.join(root, "userdata", "*", "760", "remote", STEAM_APP_ID, "screenshots"))
    dirs.append(os.path.join(BASE_PATH, "Screenshots", "Windows"))
    dirs.append(os.path.join(BASE_PATH, "Screenshots"))
    return [d for d in dirs if os.path.isdir(d)]


def images_in(folder):
    files = []
    for ext in IMAGE_EXTS:
        files.extend(glob.glob(os.path.join(folder, ext)))
    return sorted(set(files))


def snap_pow2(value, lo, hi):
    options = [2 ** n for n in range(1, 16) if lo <= 2 ** n <= hi]
    if not options:
        return int(max(lo, min(hi, value)))
    return min(options, key=lambda o: abs(o - value))


def clamp_cvar(key, value, pool_cap):
    """Clamp a slider/preset value into the safe range for this cvar."""
    lo, hi, is_int = CVAR_LIMITS[key]
    if hi is None:
        hi = pool_cap
    try:
        v = float(value)
    except (TypeError, ValueError):
        v = float(lo)
    v = max(lo, min(hi, v))
    if key in POW2_KEYS:
        return snap_pow2(v, lo, hi)
    return int(round(v)) if is_int else round(v, 3)


def compute_safe_texture_pool_mb(vram_mb, ratio=DEFAULT_VRAM_POOL_RATIO):
    """Return a 256-MB-aligned texture pool, capped at 60% of detected VRAM."""
    try:
        vram = max(1024, int(float(vram_mb)))
        requested_ratio = float(ratio)
    except (TypeError, ValueError, OverflowError):
        vram, requested_ratio = 4096, DEFAULT_VRAM_POOL_RATIO
    requested_ratio = max(0.0, min(MAX_VRAM_POOL_RATIO, requested_ratio))
    cap = max(1024, (int(vram * MAX_VRAM_POOL_RATIO) // 256) * 256)
    requested = max(1024, (int(vram * requested_ratio) // 256) * 256)
    return min(cap, requested)


def is_cvar_safe(key):
    """True only for an explicitly allowlisted, non-forbidden cvar name."""
    name = str(key or "").strip()
    return bool(name and name in ALLOWED_CVARS and not FORBIDDEN_CVAR_RE.match(name))


def fmt_cvar(value):
    return str(value) if isinstance(value, int) else f"{value:g}"


def ascii_label(text):
    """Profile names are user text; keep them single-line ASCII in the ini."""
    return re.sub(r"[^\x20-\x7e]", "?", str(text))[:60]


def generate_scalability_ini_text(values, pool_cap, profile_name=""):
    """Generate only allowlisted cvars in their declared UE scalability group."""
    lines = [
        MARKER,
        f"; Profile: {ascii_label(profile_name)}",
        "; Same values at every tier (@0-@4), clamped for an 8 GB GPU.",
        "; No color / gamma / saturation / brightness / sg.* entries are ever written.",
        "",
    ]
    for group in GROUP_ORDER:
        entries = [(k, fmt_cvar(clamp_cvar(k, values[k], pool_cap)))
                   for k in GROUP_KEYS[group] if k in values and is_cvar_safe(k)]
        entries += GROUP_EXTRAS.get(group, [])
        if not entries:
            continue
        for level in range(5):
            lines.append(f"[{group}@{level}]")
            lines.extend(f"{k}={v}" for k, v in entries)
        lines.append("")
    return "\n".join(lines) + "\n"


def build_scalability_text(values, pool_cap, profile_name=""):
    """Backward-compatible name retained for existing callers."""
    return generate_scalability_ini_text(values, pool_cap, profile_name)


def validate_scalability_text(text, pool_cap):
    """Return a list of problems; empty means the text is safe to write."""
    problems = []
    current_group = None
    expected_group = {key: group for group, keys in GROUP_KEYS.items() for key in keys}
    expected_group.update({key: group for group, entries in GROUP_EXTRAS.items() for key, _ in entries})
    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith(";"):
            continue
        if line.startswith("["):
            m = re.fullmatch(r"\[([A-Za-z]+)@([0-4])\]", line)
            if not m or m.group(1) not in GROUP_ORDER:
                problems.append(f"line {n}: unexpected section {line}")
                current_group = None
            else:
                current_group = m.group(1)
            continue
        if "=" not in line:
            problems.append(f"line {n}: not a key=value line")
            continue
        key, val = (s.strip() for s in line.split("=", 1))
        if FORBIDDEN_CVAR_RE.match(key):
            problems.append(f"line {n}: forbidden color/brightness cvar {key}")
        elif not is_cvar_safe(key):
            problems.append(f"line {n}: unexpected cvar {key}")
        elif expected_group.get(key) != current_group:
            problems.append(f"line {n}: {key} belongs in {expected_group.get(key)}, not {current_group}")
        elif key in CVAR_LIMITS:
            lo, hi, _ = CVAR_LIMITS[key]
            hi = pool_cap if hi is None else hi
            try:
                num = float(val)
            except ValueError:
                problems.append(f"line {n}: {key} has a non-numeric value")
                continue
            if not (lo - 1e-6 <= num <= hi + 1e-6):
                problems.append(f"line {n}: {key}={val} outside safe range {lo}-{hi}")
    return problems


def count_cvars(text):
    """Count only actual Lumen/GI CVars; omit optional RHI config entries."""
    keys = {
        ln.split("=", 1)[0].strip()
        for ln in text.splitlines()
        if "=" in ln and not ln.lstrip().startswith(";")
    }
    return len({k for k in keys if k.startswith("r.Lumen") or k == "r.DynamicGlobalIlluminationMethod"})


def find_game_processes():
    """Passively detect NTE game processes using the native platform backend."""
    return _platform_find_game_processes()


# ─────────────────────────────────────────────────────────────────────────────
# Display & Color Hardware helpers (external: ddcutil over I2C, kscreen-doctor).
# Pure functions, no Tk. The GUI runs them in worker threads with short
# timeouts. They never touch any game file; they only talk to your monitor
# (DDC/CI) and to the KDE compositor (ICC profile).
# ─────────────────────────────────────────────────────────────────────────────
DISPLAY_TIMEOUT_S = 5.0
VCP_CONTRAST = 0x12
VCP_COLOR_PRESET = 0x14
CONTRAST_MIN_PCT = MIN_DDC_CONTRAST
CUSTOM_TEMP_PRESETS = {
    "Warm Cinema (~4500K)": {"icc": "/usr/share/color/icc/colord/Rec709.icc", "fallback_vcp": 0x05},
    "Neutral sRGB (6500K)": {"icc": "/usr/share/color/icc/colord/sRGB.icc", "fallback_vcp": 0x05},
    "Cool Crisp (7500K+)": {"icc": "/usr/share/color/icc/colord/Bluish.icc", "fallback_vcp": 0x06},
}

DDC_PRESET_NAMES = {
    0x01: "sRGB", 0x02: "Display native", 0x03: "4000 K", 0x04: "5000 K",
    0x05: "6500 K", 0x06: "7500 K", 0x07: "8200 K", 0x08: "9300 K",
    0x09: "10000 K", 0x0A: "11500 K", 0x0B: "User 1", 0x0C: "User 2", 0x0D: "User 3",
}
ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
OUTPUT_NAME_RE = re.compile(r"^[A-Za-z0-9_:-]{1,40}$")
KSCREEN_SOURCES = {"edid": "EDID", "icc": "ICC", "srgb": "sRGB"}


def _as_text(value):
    if value is None:
        return ""
    if isinstance(value, bytes):
        return value.decode("utf-8", "replace")
    return value


def run_external(argv, timeout=DISPLAY_TIMEOUT_S):
    """Run one external command with a hard timeout. No shell, no stdin."""
    exe = os.path.basename(str(argv[0])).lower() if argv else ""
    if os.name == "nt" and exe in {"ddcutil", "kscreen-doctor"}:
        return {
            "ok": False, "rc": None, "out": "",
            "err": f"{exe} is only available in the Linux display backend.",
            "missing": False, "timeout": False,
        }
    env = dict(os.environ, LC_ALL="C.UTF-8", LANG="C.UTF-8")
    base = {"ok": False, "rc": None, "out": "", "err": "", "missing": False, "timeout": False}
    try:
        proc = subprocess.run(argv, capture_output=True, timeout=timeout, env=env,
                              stdin=subprocess.DEVNULL)
    except FileNotFoundError:
        return {**base, "missing": True}
    except subprocess.TimeoutExpired as exc:
        return {**base, "timeout": True, "out": ANSI_RE.sub("", _as_text(exc.stdout)),
                "err": ANSI_RE.sub("", _as_text(exc.stderr))}
    except OSError as exc:
        return {**base, "err": str(exc)}
    return {**base, "ok": proc.returncode == 0, "rc": proc.returncode,
            "out": ANSI_RE.sub("", _as_text(proc.stdout)),
            "err": ANSI_RE.sub("", _as_text(proc.stderr))}


# ── ddcutil ──────────────────────────────────────────────────────────────────
def explain_ddc_problem(res):
    if res.get("missing"):
        return "ddcutil is not installed. Install it (Fedora: sudo dnf install ddcutil), then press DETECT again."
    if res.get("timeout"):
        return (f"ddcutil did not answer within {DISPLAY_TIMEOUT_S:.0f}s. Some monitors are slow on I2C - "
                "press the button again, and check that DDC/CI is enabled in the monitor's on-screen menu.")
    blob = (res.get("out", "") + "\n" + res.get("err", "")).lower()
    if "permission denied" in blob or "operation not permitted" in blob or "eacces" in blob:
        return ("Permission denied on /dev/i2c-*. Load the kernel module (sudo modprobe i2c-dev) and give your user "
                "access to the I2C devices - commonly: sudo groupadd -f i2c; sudo usermod -aG i2c $USER, then log "
                "out and back in. ddcutil's udev rules / docs cover the details for your distro.")
    if "no /dev/i2c" in blob or "i2c-dev" in blob or "no i2c" in blob:
        return ("No /dev/i2c devices. Load the kernel module: sudo modprobe i2c-dev "
                "(persist it: echo i2c-dev | sudo tee /etc/modules-load.d/i2c-dev.conf).")
    if "unsupported feature" in blob or "mh=ml=sh=sl=0" in blob:
        return "The monitor reports this VCP feature as unsupported."
    if "no displays" in blob or "no monitor" in blob or "display not found" in blob or not blob.strip():
        return ("No DDC/CI-capable monitor found. Enable 'DDC/CI' in the monitor's on-screen menu, connect over "
                "DisplayPort/HDMI directly (docks and adapters often block it), and note that laptop panels do not support DDC/CI.")
    first = next((ln.strip() for ln in blob.splitlines() if ln.strip()), "unknown error")
    return f"ddcutil reported: {first}"


def parse_ddcutil_detect(text):
    """Parse `ddcutil detect --brief` into a list of monitor dicts."""
    mons, cur = [], None
    for raw in ANSI_RE.sub("", text).splitlines():
        line = raw.strip()
        m = re.match(r"^Display\s+(\d+)\b", line)
        if m:
            cur = {"num": int(m.group(1)), "valid": True, "bus": None, "connector": "", "monitor": "", "mfg": "", "model": ""}
            mons.append(cur)
            continue
        if re.match(r"^(Invalid|Phantom|Disabled)\s+display", line, re.I):
            cur = {"num": None, "valid": False, "bus": None, "connector": "", "monitor": "", "mfg": "", "model": ""}
            mons.append(cur)
            continue
        if cur is None:
            continue
        m = re.match(r"^I2C bus:\s*/dev/i2c-(\d+)", line)
        if m:
            cur["bus"] = int(m.group(1))
            continue
        m = re.match(r"^DRM[ _]connector:\s*(\S+)", line, re.I)
        if m:
            cur["connector"] = m.group(1)
            continue
        m = re.match(r"^Monitor:\s*(.+)$", line)
        if m:
            cur["monitor"] = m.group(1).strip()
            continue
        m = re.match(r"^Mfg id:\s*(\S+)", line)
        if m:
            cur["mfg"] = m.group(1)
            continue
        m = re.match(r"^Model:\s*(.+)$", line)
        if m:
            cur["model"] = m.group(1).strip()
    for m in mons:
        if not m["monitor"] and (m["mfg"] or m["model"]):
            m["monitor"] = f"{m['mfg']}:{m['model']}".strip(":")
        identity = f"bus{m['bus']}" if m["bus"] is not None else f"display{m['num']}"
        base_key = m["monitor"] or identity
        # Include the physical selector so identical monitor models stay distinct.
        m["key"] = f"{base_key}@{identity}"
        if m["bus"] is not None:
            m["sel"] = ["--bus", str(m["bus"])]
        elif m["num"] is not None:
            m["sel"] = ["--display", str(m["num"])]
        else:
            m["sel"] = None
        where = f"bus {m['bus']}" if m["bus"] is not None else f"display {m['num']}"
        if m["num"] is not None and m["bus"] is not None:
            where += f", display {m['num']}"
        if m["connector"]:
            where += f", {m['connector']}"
        m["label"] = f"{m['monitor'] or 'Unknown monitor'} ({where})"
    return mons


def parse_getvcp_continuous(text):
    m = re.search(r"current value\s*=\s*(\d+),\s*max value\s*=\s*(\d+)", text)
    return (int(m.group(1)), int(m.group(2))) if m else None


def parse_getvcp_preset(text):
    m = re.search(r"\):\s*(.*?)\s*\((?:sl=)?0x([0-9a-fA-F]{1,2})\)", text)
    if not m:
        return None
    code = int(m.group(2), 16)
    return code, (m.group(1).strip() or DDC_PRESET_NAMES.get(code, "preset"))


def parse_caps_presets(text):
    """Color presets a monitor advertises under VCP feature 14 in its capabilities string."""
    presets, inside = {}, False
    for line in ANSI_RE.sub("", text).splitlines():
        s = line.strip()
        if re.match(r"^Feature:\s*14\b", s, re.I):
            inside = True
            continue
        if inside and re.match(r"^Feature:", s, re.I):
            break
        if inside:
            m = re.match(r"^([0-9a-fA-F]{2}):\s*(.+)$", s)
            if m:
                presets[int(m.group(1), 16)] = m.group(2).strip()
    return presets


def preset_label(code, name=None):
    return f"{name or DDC_PRESET_NAMES.get(code, 'Preset')} (0x{code:02x})"


def parse_preset_label(label):
    m = re.search(r"\(0x([0-9a-fA-F]{2})\)\s*$", label or "")
    return int(m.group(1), 16) if m else None


def ddc_detect():
    """Returns (monitors, problem_or_None). Runs `ddcutil detect --brief`."""
    res = run_external(["ddcutil", "detect", "--brief"])
    monitors = [] if (res["missing"] or res["timeout"]) else parse_ddcutil_detect(res["out"])
    if monitors:
        if any(m["valid"] and m["sel"] for m in monitors):
            return monitors, None
        return monitors, ("ddcutil sees a monitor but DDC/CI communication failed. Enable 'DDC/CI' in the monitor's "
                          "on-screen menu, connect directly over DisplayPort/HDMI, and retry.")
    return monitors, explain_ddc_problem(res)


def ddc_read(sel, want_caps=False):
    """Read VCP 0x12 and 0x14 (and optionally the capabilities string)."""
    out = {"contrast": None, "preset": None, "supported": {}, "notes": [], "problem": None}
    r = run_external(["ddcutil", "getvcp", f"0x{VCP_CONTRAST:02x}"] + sel)
    if r["missing"] or r["timeout"] or (not r["ok"] and re.search(r"permission|i2c-dev|no /dev/i2c", r["out"] + r["err"], re.I)):
        out["problem"] = explain_ddc_problem(r)
        return out
    out["contrast"] = parse_getvcp_continuous(r["out"])
    if out["contrast"] is None:
        out["notes"].append("monitor does not expose contrast (VCP 0x12): " + explain_ddc_problem(r))
    r = run_external(["ddcutil", "getvcp", f"0x{VCP_COLOR_PRESET:02x}"] + sel)
    if r["timeout"] or r["missing"]:
        out["problem"] = explain_ddc_problem(r)
        return out
    out["preset"] = parse_getvcp_preset(r["out"])
    if out["preset"] is None:
        out["notes"].append("monitor does not expose a color preset (VCP 0x14): " + explain_ddc_problem(r))
    if want_caps:
        r = run_external(["ddcutil", "capabilities"] + sel)
        if r["timeout"]:
            out["notes"].append(f"capabilities query timed out after {DISPLAY_TIMEOUT_S:.0f}s - showing the standard preset list")
        elif r["ok"]:
            out["supported"] = parse_caps_presets(r["out"])
            if not out["supported"]:
                out["notes"].append("monitor did not list its color presets - showing the standard list")
    return out


def ddc_set(sel, code, value):
    """setvcp then read back. Returns (ok, message)."""
    extra = ["--noverify"] if code in (VCP_CONTRAST, VCP_COLOR_PRESET) else []
    r = run_external(["ddcutil"] + extra + ["setvcp", f"0x{code:02x}", str(int(value))] + sel)
    if not r["ok"]:
        return False, explain_ddc_problem(r)
    back = run_external(["ddcutil", "getvcp", f"0x{code:02x}"] + sel)
    if code == VCP_CONTRAST:
        cur = parse_getvcp_continuous(back["out"])
        if cur and cur[0] != int(value):
            return True, f"set contrast {value}, but the monitor now reports {cur[0]}/{cur[1]}"
        return True, f"contrast set to {value}" + (f" (verified {cur[0]}/{cur[1]})" if cur else "")
    pre = parse_getvcp_preset(back["out"])
    if pre and pre[0] != int(value):
        return True, f"sent 0x{int(value):02x}, monitor reports 0x{pre[0]:02x} ({pre[1]}) — OSD/panel may lock or remap color temp"
    return True, f"color preset set to 0x{int(value):02x}" + (f" (verified: {pre[1]})" if pre else "")


# ── kscreen-doctor (KDE Plasma) ──────────────────────────────────────────────
def explain_kscreen_problem(res):
    if res.get("missing"):
        return "kscreen-doctor was not found. It ships with KDE Plasma; this helper only works in a Plasma session."
    if res.get("timeout"):
        return f"kscreen-doctor did not answer within {DISPLAY_TIMEOUT_S:.0f}s."
    blob = (res.get("out", "") + "\n" + res.get("err", "")).lower()
    if "could not connect" in blob or "cannot connect" in blob or "no backend" in blob or "xdg_runtime_dir" in blob:
        return "kscreen-doctor could not reach the compositor. Run this app from inside your KDE Plasma session."
    first = next((ln.strip() for ln in blob.splitlines() if ln.strip()), "unknown error")
    return f"kscreen-doctor reported: {first}"


def parse_kscreen_outputs(text):
    outs, cur = [], None
    for raw in ANSI_RE.sub("", text).splitlines():
        m = re.match(r"^Output:\s*(\d+)\s+(\S+)", raw)
        if m:
            cur = {"name": m.group(2), "enabled": False, "connected": False, "icc": None,
                   "source": None, "icc_capable": True}
            outs.append(cur)
            continue
        if cur is None:
            continue
        s = raw.strip()
        low = s.lower()
        if low == "enabled":
            cur["enabled"] = True
        elif low == "connected":
            cur["connected"] = True
        elif low.startswith("icc profile:"):
            val = s.split(":", 1)[1].strip()
            if val.lower() == "incapable":
                cur["icc_capable"] = False
            elif val.lower() != "none":
                cur["icc"] = val
        elif low.startswith("color profile source:"):
            val = s.split(":", 1)[1].strip()
            if val.lower() != "incapable":
                cur["source"] = val
    return outs


def kscreen_list():
    res = run_external(["kscreen-doctor", "-o"])
    if res["missing"] or res["timeout"]:
        return [], explain_kscreen_problem(res)
    outs = parse_kscreen_outputs(res["out"])
    if not outs:
        return [], explain_kscreen_problem(res) if not res["ok"] else "kscreen-doctor listed no outputs."
    return outs, None


def kscreen_set_icc(name, path):
    if not OUTPUT_NAME_RE.match(name or ""):
        return False, f"refusing odd output name {name!r}"
    if not os.path.isfile(path) or not path.lower().endswith((".icc", ".icm")) or re.search(r"[\x00-\x1f]", path):
        return False, "ICC profile must be an existing .icc/.icm file"
    res = run_external(["kscreen-doctor", f"output.{name}.iccprofile.{path}"])
    if not res["ok"]:
        return False, explain_kscreen_problem(res)
    outs, _ = kscreen_list()
    cur = next((o for o in outs if o["name"] == name), None)
    if cur and cur["icc"] and os.path.realpath(cur["icc"]) == os.path.realpath(path):
        return True, f"ICC profile applied to {name}: {os.path.basename(path)}"
    return True, f"kscreen-doctor accepted the profile for {name} (could not confirm it in the output listing)"


def kscreen_set_source(name, source):
    token = KSCREEN_SOURCES.get(str(source or "EDID").lower(), "EDID")
    if not OUTPUT_NAME_RE.match(name or ""):
        return False, f"refusing odd output name {name!r}"
    res = run_external(["kscreen-doctor", f"output.{name}.colorProfileSource.{token}"])
    if not res["ok"]:
        return False, explain_kscreen_problem(res)
    return True, f"{name} color profile source set to {token}"


# ── recorded baselines (so REVERT can put things back) ───────────────────────
def load_display_state():
    data = load_json_dict(DISPLAY_STATE_FILE)
    for key in ("ddc", "kscreen", "temp_screen"):
        if not isinstance(data.get(key), dict):
            data[key] = {}
    return data


def save_display_state(state):
    tmp = DISPLAY_STATE_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2)
    os.replace(tmp, DISPLAY_STATE_FILE)


def _pick_monitor(monitors, key=None, display_index=None):
    usable = [m for m in monitors if m["valid"] and m["sel"]]
    if display_index is not None:
        try:
            wanted_index = int(display_index)
        except (TypeError, ValueError):
            wanted_index = display_index
        picked = next((m for m in usable if m.get("num") == wanted_index), None)
        if picked:
            return picked
    if key:
        # Current unique keys first, then accept pre-upgrade settings/baselines.
        picked = next((m for m in usable if m.get("key") == key), None)
        if picked:
            return picked
        picked = next((m for m in usable if m.get("monitor") == key or m.get("label") == key), None)
        if picked:
            return picked
    if key or display_index is not None:
        return None
    return usable[0] if usable else None


def display_detect_work():
    if os.name == "nt":
        message = "DDC/CI monitor controls are not available on Windows yet."
        return {
            "monitors": [], "status": message, "level": "warn",
            "log": [f"DISPLAY/DDC: {message}"],
        }
    monitors, problem = ddc_detect()
    usable = [m for m in monitors if m["valid"] and m["sel"]]
    if usable:
        status = f"{len(usable)} DDC/CI monitor(s): " + "; ".join(m["label"] for m in usable)
        level = "ok"
    else:
        status, level = problem, "err"
    return {"monitors": monitors, "status": status, "level": level, "log": [f"DISPLAY/DDC: {status}"]}


def display_probe_work(sel, with_caps):
    if os.name == "nt":
        message = "DDC/CI monitor probing is not available on Windows yet."
        data = {
            "contrast": None, "preset": None, "supported": {},
            "notes": [], "problem": message,
        }
        return {
            "probe": data, "status": message, "level": "warn",
            "log": [f"DISPLAY/DDC: {message}"],
        }
    data = ddc_read(sel, want_caps=with_caps)
    if data["problem"]:
        return {"probe": data, "status": data["problem"], "level": "err", "log": [f"DISPLAY/DDC: {data['problem']}"]}
    parts = []
    parts.append(f"contrast {data['contrast'][0]}/{data['contrast'][1]}" if data["contrast"] else "contrast (0x12) unsupported")
    parts.append(f"color preset {data['preset'][1]} (0x{data['preset'][0]:02x})" if data["preset"] else "color preset (0x14) unsupported")
    if with_caps and data["supported"]:
        parts.append(f"{len(data['supported'])} preset(s) advertised")
    status = "Probe: " + "; ".join(parts)
    if data["notes"]:
        status += "\n" + "\n".join("- " + n for n in data["notes"])
    level = "ok" if (data["contrast"] or data["preset"]) else "warn"
    return {"probe": data, "status": status, "level": level, "log": [f"DISPLAY/DDC: {status}"]}


def display_apply_work(plan):
    """plan: {"monitor": key|None, "contrast": int|None, "preset": int|None,
    "display_index": int|None, "icc": {"output": name|None, "path": str}|None}.
    Runs in a worker thread."""
    if os.name == "nt":
        message = (
            "DDC/CI and KDE display hardware changes are not available "
            "on Windows yet. Saved baselines were left untouched."
        )
        return {
            "status": message, "level": "warn",
            "log": [f"DISPLAY: {message}"], "current": {},
        }
    log, current, level = [], {}, "ok"
    state = load_display_state()
    if plan.get("contrast") is not None or plan.get("preset") is not None:
        monitors, problem = ddc_detect()
        mon = _pick_monitor(monitors, plan.get("monitor"), plan.get("display_index"))
        if not mon:
            log.append(f"DISPLAY/DDC: {problem or 'no usable DDC/CI monitor'}")
            level = "err"
        else:
            sel, key = mon["sel"], mon["key"]
            cur = ddc_read(sel)
            if cur["problem"]:
                log.append(f"DISPLAY/DDC: {cur['problem']}")
                level = "err"
            else:
                base = state["ddc"].setdefault(key, {})
                base.setdefault("display_index", mon.get("num"))
                if plan.get("contrast") is not None:
                    if cur["contrast"] is None:
                        log.append("DISPLAY/DDC: contrast (VCP 0x12) is not supported by this monitor - skipped")
                        level = "warn"
                    else:
                        cmax = cur["contrast"][1]
                        value = max(-(-cmax * CONTRAST_MIN_PCT // 100), min(cmax, int(plan["contrast"])))
                        if "contrast" not in base:
                            base["contrast"], base["contrast_max"] = cur["contrast"][0], cmax
                            save_display_state(state)
                        ok, msg = ddc_set(sel, VCP_CONTRAST, value)
                        log.append(f"DISPLAY/DDC: {mon['label']}: {msg}")
                        if ok:
                            current["contrast"] = (value, cmax)
                        else:
                            level = "err"
                if plan.get("preset") is not None:
                    if cur["preset"] is None:
                        log.append("DISPLAY/DDC: color preset (VCP 0x14) is not supported by this monitor - skipped")
                        level = "warn" if level == "ok" else level
                    else:
                        if "preset" not in base:
                            base["preset"] = cur["preset"][0]
                            save_display_state(state)
                        ok, msg = ddc_set(sel, VCP_COLOR_PRESET, plan["preset"])
                        log.append(f"DISPLAY/DDC: {mon['label']}: {msg}")
                        if ok:
                            current["preset"] = plan["preset"]
                        else:
                            level = "err"
                if not base:
                    state["ddc"].pop(key, None)
                save_display_state(state)
    icc = plan.get("icc")
    if icc:
        outs, problem = kscreen_list()
        if problem:
            log.append(f"DISPLAY/KDE: {problem}")
            level = "err"
        else:
            usable = [o for o in outs if o["enabled"] and o["connected"] and o["icc_capable"]]
            requested_output = icc.get("output")
            out = (next((o for o in usable if o["name"] == requested_output), None)
                   if requested_output else (usable[0] if usable else None))
            if not out:
                log.append("DISPLAY/KDE: no enabled output reports ICC profile support")
                level = "err"
            else:
                if out["name"] not in state["kscreen"]:
                    state["kscreen"][out["name"]] = {"icc": out["icc"], "source": out["source"]}
                    save_display_state(state)
                ok, msg = kscreen_set_icc(out["name"], icc["path"])
                log.append(f"DISPLAY/KDE: {msg}")
                if ok:
                    current["icc"] = (out["name"], icc["path"])
                else:
                    level = "err"
    status = " | ".join(ln.split(": ", 1)[-1] for ln in log) or "Nothing to apply."
    return {"status": status, "level": level, "log": log, "current": current}


def display_revert_work(kinds):
    """Put back whatever this app recorded as the original value. Runs in a worker thread."""
    if os.name == "nt":
        message = (
            "Display hardware restore is not available on Windows yet. "
            "Saved baselines were left untouched."
        )
        return {
            "status": message, "level": "warn",
            "log": [f"DISPLAY: {message}"], "current": {},
        }
    log, level = [], "ok"
    state = load_display_state()
    if kinds & {"contrast", "preset"} and state["ddc"]:
        monitors, problem = ddc_detect()
        for key, base in list(state["ddc"].items()):
            mon = _pick_monitor(monitors, key, base.get("display_index"))
            if not mon:
                log.append(f"DISPLAY/DDC: baseline for {key} kept - monitor not detected right now ({problem or 'not listed'})")
                level = "warn"
                continue
            if "contrast" in kinds and "contrast" in base:
                ok, msg = ddc_set(mon["sel"], VCP_CONTRAST, base["contrast"])
                log.append(f"DISPLAY/DDC: revert {mon['label']}: {msg}")
                if ok:
                    base.pop("contrast", None)
                    base.pop("contrast_max", None)
                else:
                    level = "err"
            if "preset" in kinds and "preset" in base:
                ok, msg = ddc_set(mon["sel"], VCP_COLOR_PRESET, base["preset"])
                log.append(f"DISPLAY/DDC: revert {mon['label']}: {msg}")
                if ok:
                    base.pop("preset", None)
                else:
                    level = "err"
            if not [k for k in base if k != "contrast_max"]:
                state["ddc"].pop(key, None)
        save_display_state(state)
    if "icc" in kinds and state["kscreen"]:
        for name, base in list(state["kscreen"].items()):
            path = base.get("icc")
            if path and os.path.isfile(path):
                ok, msg = kscreen_set_icc(name, path)
            else:
                ok, msg = kscreen_set_source(name, base.get("source") or "EDID")
            log.append(f"DISPLAY/KDE: revert {name}: {msg}")
            if ok:
                state["kscreen"].pop(name, None)
            else:
                level = "err"
        save_display_state(state)
    if "temp" in kinds and state.get("temp_screen"):
        for bus, baseline in list(state["temp_screen"].items()):
            bus_ok = True
            for code_text, value in list(baseline.items()):
                try:
                    code = int(code_text)
                    ok, msg = ddc_set(["--bus", str(bus)], code, int(value))
                    log.append(f"DISPLAY/TEMP: bus {bus}, VCP 0x{code:02x}: {msg}")
                    if not ok:
                        level = "err"
                        bus_ok = False
                except (TypeError, ValueError, OSError) as exc:
                    log.append(f"DISPLAY/TEMP: bus {bus}, VCP {code_text}: restore failed: {exc}")
                    level = "err"
                    bus_ok = False
            if bus_ok:
                state["temp_screen"].pop(bus, None)
        save_display_state(state)
    if not log:
        log.append("DISPLAY: nothing recorded to revert")
    status = " | ".join(ln.split(": ", 1)[-1] for ln in log)
    return {"status": status, "level": level, "log": log, "current": {}}


class CaffzyGraphicsProgInject:
    def __init__(self, window):
        self.root = window
        self.root.title("Caffzy Graphics Injector")

        self.base_width = 900
        self.base_height = 900
        self.last_width = self.base_width
        self.last_height = self.base_height

        self.is_fullscreen = False
        self.normal_geometry = f"{self.base_width}x{self.base_height}+100+100"
        self._scale_debounce_id = None
        self._scroll_canvases = []

        self.root.withdraw()
        self.root.geometry("1x1+0+0")
        self.root.update_idletasks()
        self.root.overrideredirect(False)
        self.root.geometry(self.normal_geometry)
        self.root.configure(bg=THEME["bg"])
        self.root.deiconify()
        self.root.update_idletasks()

        self.scalable_widgets = []
        self.detected_vram = scan_system_vram_linux()
        # Texture pool: default 55% of VRAM, hard cap 60% (80% stalled an 8 GB card).
        self.pool_cap = compute_safe_texture_pool_mb(self.detected_vram, MAX_VRAM_POOL_RATIO)
        self.allocated_pool_size = compute_safe_texture_pool_mb(self.detected_vram, DEFAULT_VRAM_POOL_RATIO)

        self.factory_presets = FACTORY_PRESETS
        self.custom_presets = self.load_custom_profiles_safely()

        self.settings = {**DEFAULT_SETTINGS, **load_json_dict(SETTINGS_FILE)}
        self.config_dir_override = str(self.settings.get("config_dir_override") or "").strip()
        self.game_install_dir = str(self.settings.get("game_install_dir") or "").strip()
        self.game_executable_path = str(self.settings.get("game_executable_path") or "").strip()
        if not isinstance(self.settings.get("preset_overrides"), dict):
            self.settings["preset_overrides"] = {}
        start_profile = self.settings.get("profile")
        if start_profile not in self.factory_presets and start_profile not in self.custom_presets:
            start_profile = DEFAULT_PROFILE
        self.selected_profile = tk.StringVar(value=start_profile)
        self.lock_var = tk.BooleanVar(value=bool(self.settings["lock"]))

        for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.root.bind_all(seq, self._on_wheel)

        self._apply_ttk_theme()
        self.setup_ui_components()

        self.write_log_message("SYSTEM INITIALIZATION STARTED")
        self.write_log_message(f"TARGET PREFIX: {BASE_PATH}")
        self.write_log_message("FILE-ONLY MODE: no DLL hooks, no WINEDLLOVERRIDES, no debuggers. Only Engine.ini is ever written.")
        self.write_log_message("PROTECTED: Scalability.ini and GameUserSettings.ini are never written, chmod'd, backed up over or purged.")
        self.write_log_message("SAFE MODE: no color/gamma/saturation cvars - your in-game brightness & saturation stay as you set them.")
        self.write_log_message("DISPLAY & COLOR: optional external helpers (ddcutil / kscreen-doctor). Nothing runs until you press a button or enable the inject/purge toggle.")
        self.write_log_message(f"VRAM DIAGNOSTIC: {self.detected_vram}MB detected (texture pool default {self.allocated_pool_size}MB, hard cap {self.pool_cap}MB)")

        if not os.path.isdir(BASE_PATH):
            self.write_log_message("WARNING: Target config folder does not exist. Launch the game once first.")

        self.apply_preset_selection(start_profile)
        self.root.update_idletasks()
        self.root.bind("<Configure>", self.trigger_dynamic_scale_engine)

    def load_custom_profiles_safely(self):
        return load_json_dict(CUSTOM_PROFILES_FILE)

    def save_custom_profiles(self):
        try:
            with open(CUSTOM_PROFILES_FILE, "w", encoding="utf-8") as f:
                json.dump(self.custom_presets, f, indent=4)
        except OSError as e:
            self.write_log_message(f"ERROR: Could not save custom profiles: {e}")

    def _kelvin_to_rgb_hex(self, kelvin):
        import math
        t = max(1000.0, min(40000.0, float(kelvin))) / 100.0
        if t <= 66.0:
            r = 255.0
            g = 99.4708025861 * math.log(t) - 161.1195681661
            b = 0.0 if t <= 19.0 else 138.5177312231 * math.log(t - 10.0) - 305.0447927307
        else:
            r = 329.698727446 * ((t - 60.0) ** -0.1332047592)
            g = 288.1221695283 * ((t - 60.0) ** -0.0755148492)
            b = 255.0
        def _c(v): return max(0, min(255, int(round(v))))
        return f"#{_c(r):02x}{_c(g):02x}{_c(b):02x}"

    def _on_kelvin_slider_change(self, *_):
        try:
            k = int(round(float(self.kelvin_var.get()) / 100.0) * 100)
        except (TypeError, ValueError, tk.TclError):
            return
        self._apply_standalone_screen_temp(k)

    def _temp_to_ddc_preset(self, kelvin):
        k = float(kelvin)
        if k < 9000: return None
        if k < 10000: return 0x08
        if k < 11000: return 0x09
        return 0x0A

    def _apply_temp_ddc_to_all(self, kelvin):
        if not hasattr(self, "display_temp_ddc_cool_var") or not self.display_temp_ddc_cool_var.get():
            return
        code = self._temp_to_ddc_preset(kelvin)
        baseline = getattr(self, "_temp_ddc_baseline", {})
        if code is None and not baseline:
            return
        monitors = getattr(self, "ddc_monitors", [])
        usable = [m for m in monitors if m.get("valid") and m.get("sel")]
        if not usable:
            return
        import threading
        threading.Thread(target=self._temp_ddc_worker_all, args=(usable, code), daemon=True).start()

    def _temp_ddc_worker_all(self, monitors, code):
        if not hasattr(self, "_temp_ddc_baseline"):
            self._temp_ddc_baseline = {}
        logs = []
        for mon in monitors:
            key = mon.get("key") or mon.get("label") or "unknown"
            label = mon.get("label", key)
            if code is None:
                base = self._temp_ddc_baseline.pop(key, None)
                if base is not None:
                    ok, msg = ddc_set(mon["sel"], VCP_COLOR_PRESET, base)
                    logs.append(f"TEMP/DDC: {label}: restore {msg}")
            else:
                if key not in self._temp_ddc_baseline:
                    cur = ddc_read(mon["sel"])
                    if cur.get("preset"):
                        self._temp_ddc_baseline[key] = cur["preset"][0]
                if self._temp_ddc_baseline.get("_last_code_" + key) != code:
                    ok, msg = ddc_set(mon["sel"], VCP_COLOR_PRESET, code)
                    if ok:
                        self._temp_ddc_baseline["_last_code_" + key] = code
                    logs.append(f"TEMP/DDC: {label}: {msg}")
        if logs:
            self._post(self._log_batch, logs)

    def _log_batch(self, logs):
        for line in logs:
            self.write_log_message(line)

    def _kelvin_to_rgb_gains(self, kelvin, max_r=100, max_g=100, max_b=100):
        k = max(2700, min(12000, int(round(float(kelvin) / 100.0) * 100)))
        if abs(k - 6500) <= 100:
            return (
                int(round(max_r * 0.50)),
                int(round(max_g * 0.50)),
                int(round(max_b * 0.50)),
            )
        if k < 6500:
            t = min(1.0, max(0.0, (6500 - k) / 3800.0))
            r_pct = min(0.85, 0.50 + 0.25 * t)
            g_pct = max(0.22, 0.50 - 0.22 * t)
            b_pct = max(0.05, 0.50 - 0.42 * t)
        else:
            t = min(1.0, max(0.0, (k - 6500) / 5500.0))
            r_pct = max(0.08, 0.50 - 0.38 * t)
            g_pct = max(0.25, 0.50 - 0.18 * t)
            b_pct = min(0.90, 0.50 + 0.35 * t)
        return (
            max(1, min(max_r, int(round(max_r * r_pct)))),
            max(1, min(max_g, int(round(max_g * g_pct)))),
            max(1, min(max_b, int(round(max_b * b_pct)))),
        )

    def _kelvin_to_vcp14_preset(self, kelvin):
        k = max(2700, min(12000, int(round(float(kelvin) / 100.0) * 100)))
        if abs(k - 6500) <= 100:
            return "0x05"
        return "0x0b"

    def _query_bus_gain_maxes(self, bus):
        import re, subprocess
        maxes = {"0x16": 100, "0x18": 100, "0x1a": 100}
        if os.name == "nt":
            return maxes
        try:
            res = subprocess.run(
                ["ddcutil", "--bus", str(bus), "getvcp", "0x16", "0x18", "0x1a"],
                capture_output=True,
                text=True,
                timeout=5,
            )
            for line in res.stdout.splitlines():
                m = re.search(r"VCP code\s+(0x[0-9a-fA-F]+).*max value\s*=\s*(\d+)", line)
                if m:
                    maxes[m.group(1).lower()] = max(1, int(m.group(2)))
        except (OSError, subprocess.SubprocessError, ValueError):
            pass
        return maxes

    def _target_temp_bus(self):
        mon = _pick_monitor(getattr(self, "ddc_monitors", []),
                            getattr(self, "ddc_selected_key", ""),
                            getattr(self, "ddc_selected_num", None))
        return str(mon["bus"]) if mon and mon.get("bus") is not None else None

    def _capture_temp_screen_baseline(self, bus):
        state = load_display_state()
        key = str(bus)
        if key in state["temp_screen"]:
            return
        baseline = {}
        selector = ["--bus", key]
        for code in (VCP_COLOR_PRESET, 0x16, 0x18, 0x1A):
            result = run_external(["ddcutil"] + selector + ["getvcp", f"0x{code:02x}"])
            if not result.get("ok"):
                continue
            if code == VCP_COLOR_PRESET:
                parsed = parse_getvcp_preset(result.get("out", ""))
                if parsed:
                    baseline[str(code)] = int(parsed[0])
            else:
                parsed = parse_getvcp_continuous(result.get("out", ""))
                if parsed:
                    baseline[str(code)] = int(parsed[0])
        if baseline:
            state["temp_screen"][key] = baseline
            save_display_state(state)
            self.write_log_message(f"TEMP: captured original monitor color gains/preset on I2C bus {key}")

    def _apply_standalone_screen_temp(self, kelvin):
        if os.name == "nt":
            if hasattr(self, "display_status_label"):
                self._set_label(
                    self.display_status_label,
                    "Screen temperature hardware control is not available on Windows yet.",
                    "warn",
                )
            return
        import subprocess, threading
        k_val = max(2700, min(12000, int(round(float(kelvin) / 100.0) * 100)))
        hex_col = self._kelvin_to_rgb_hex(k_val) if hasattr(self, "_kelvin_to_rgb_hex") else "#fff9f3"
        bus = self._target_temp_bus()
        if bus is None:
            if hasattr(self, "display_status_label"):
                self._set_label(self.display_status_label, "Select a DDC/CI monitor with an I2C bus first.", "warn")
            return
        self._capture_temp_screen_baseline(bus)
        preset_hex = self._kelvin_to_vcp14_preset(k_val)
        maxes = self._query_bus_gain_maxes(bus)
        r_val, g_val, b_val = self._kelvin_to_rgb_gains(k_val, maxes["0x16"], maxes["0x18"], maxes["0x1a"])
        if hasattr(self, "display_temp_label_var"):
            self.display_temp_label_var.set(f"Screen Temp (Bus {bus} | {preset_hex}): {k_val}K  [R:{r_val} G:{g_val} B:{b_val}]")
        if hasattr(self, "display_temp_swatch"):
            try:
                self.display_temp_swatch.configure(bg=hex_col)
            except tk.TclError:
                pass

        def _worker(target_bus=bus, p_code=preset_hex, rgb=(r_val, g_val, b_val)):
            rv, gv, bv = rgb
            last_preset = getattr(self, "_ddc_last_preset_code", None)
            try:
                if last_preset != p_code:
                    subprocess.run(
                        ["ddcutil", "--bus", target_bus, "--noverify", "setvcp", "0x14", p_code],
                        check=False,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        timeout=4,
                    )
                    self._ddc_last_preset_code = p_code
                for code, g_num in (("0x16", rv), ("0x18", gv), ("0x1a", bv)):
                    subprocess.run(
                        ["ddcutil", "--bus", target_bus, "--noverify", "setvcp", code, str(g_num)],
                        check=False,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        timeout=4,
                    )
            except (OSError, subprocess.SubprocessError):
                pass

        def _commit():
            self._display_temp_after_id = None
            threading.Thread(target=_worker, daemon=True).start()

        prev_id = getattr(self, "_display_temp_after_id", None)
        if prev_id is not None:
            try:
                self.root.after_cancel(prev_id)
            except tk.TclError:
                pass
        self._display_temp_after_id = self.root.after(130, _commit)

    def _apply_custom_screen_temp(self,kelvin):
        self._apply_standalone_screen_temp(kelvin)

    def _resolve_kde_output_name(self):
        """Resolve the selected KDE output ID, accepting older combo labels."""
        selected = str(getattr(self, "kde_selected_output", "") or "").strip()
        outputs = getattr(self, "kde_outputs", []) or []
        for output in outputs:
            name = str(output.get("name", ""))
            label = f"{name} ({'ICC ready' if output.get('icc_capable') else 'ICC unsupported'})"
            if selected and selected in (name, label):
                self.kde_selected_output = name
                return name
        combo_var = getattr(self, "kde_combo_var", None)
        if combo_var is not None:
            try:
                chosen = str(combo_var.get() or "").strip()
            except (tk.TclError, RuntimeError):
                chosen = ""
            for output in outputs:
                name = str(output.get("name", ""))
                label = f"{name} ({'ICC ready' if output.get('icc_capable') else 'ICC unsupported'})"
                if chosen and chosen in (name, label):
                    self.kde_selected_output = name
                    return name
        return selected if OUTPUT_NAME_RE.fullmatch(selected) else ""

    def _capture_display_profile(self):
        try:
            vars_ = getattr(self, "display_vars", {})
            return {
                "contrast": int(vars_["contrast"].get()) if "contrast" in vars_ else int(self.settings.get("display_contrast", 50)),
                "preset": str(vars_["preset"].get()) if "preset" in vars_ else str(self.settings.get("display_preset", "")),
                "icc_path": str(vars_["icc_path"].get()).strip() if "icc_path" in vars_ else str(self.settings.get("display_icc_path", "")),
                "icc_output": self._resolve_kde_output_name(),
                "display_monitor": str(getattr(self, "ddc_selected_key", "") or ""),
                "display_index": getattr(self, "ddc_selected_num", None),
                "kelvin": int(self.kelvin_var.get()) if hasattr(self, "kelvin_var") else 6500,
            }
        except Exception:
            return {}

    def _restore_display_profile(self,prof):
        if not isinstance(prof,dict): return
        try:
            for k, converter in (("contrast", int), ("preset", str), ("icc_path", str)):
                if k in getattr(self, "display_vars", {}) and k in prof:
                    self.display_vars[k].set(converter(prof[k]))
            if "kelvin" in prof and hasattr(self, "kelvin_var"):
                kelvin = max(MIN_COLOR_TEMP_K, min(MAX_COLOR_TEMP_K, int(prof["kelvin"])))
                self.kelvin_var.set(kelvin)
                if hasattr(self, "display_temp_label_var"):
                    self.display_temp_label_var.set(f"Monitor Color Temperature (DDC/CI): {kelvin}K")
                if hasattr(self, "display_temp_swatch"):
                    self.display_temp_swatch.configure(bg=self._kelvin_to_rgb_hex(kelvin))
            if prof.get("icc_output"):
                self.kde_selected_output = str(prof["icc_output"]).strip()
                combo_var = getattr(self, "kde_combo_var", None)
                if combo_var is not None:
                    match = next((o for o in getattr(self, "kde_outputs", []) if o.get("name") == self.kde_selected_output), None)
                    if match:
                        combo_var.set(f"{match['name']} ({'ICC ready' if match['icc_capable'] else 'ICC unsupported'})")
            if "display_monitor" in prof:
                self.ddc_selected_key = str(prof.get("display_monitor") or "")
            if "display_index" in prof:
                try:
                    self.ddc_selected_num = int(prof["display_index"]) if prof["display_index"] is not None else None
                except (TypeError, ValueError):
                    self.ddc_selected_num = None
        except Exception:
            pass

    def _save_settings(self):
        profile_displays = self.settings.get("profile_displays")
        if not isinstance(profile_displays, dict):
            profile_displays = {}
        self.settings.update({
            "lock": bool(self.lock_var.get()),
            "profile": self.selected_profile.get(),
            "force_dx12": bool(self.settings.get("force_dx12", False)),
            "config_dir_override": getattr(self, "config_dir_override", ""),
            "game_install_dir": getattr(self, "game_install_dir", ""),
            "game_executable_path": getattr(self, "game_executable_path", ""),
            "profile_displays": {**profile_displays, self.selected_profile.get(): self._capture_display_profile()},
        })
        self.settings.update(self._display_settings_snapshot())
        try:
            save_settings_file(self.settings)
        except OSError as e:
            self.write_log_message(f"ERROR: Could not save settings: {e}")

    def write_log_message(self, text):
        if getattr(self, "log_text_area", None) is None:
            return
        ts = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        self.log_text_area.config(state="normal")
        self.log_text_area.insert(tk.END, f"[{ts}] {text}\n")
        self.log_text_area.see(tk.END)
        self.log_text_area.config(state="disabled")

    def _dialog(self, title, message, kind="info", default_yes=True):
        result = {"value": None}
        done = tk.BooleanVar(master=self.root, value=False)
        color = {"info": THEME["info"], "warn": THEME["warn"], "error": THEME["danger"], "yesno": THEME["accent"]}.get(kind, THEME["accent"])
        panel = tk.Frame(self.root, bg=THEME["panel"], bd=0, highlightthickness=2, highlightbackground=color, padx=20, pady=15)
        tk.Label(panel, text=title, font=("Arial", 11, "bold"), bg=THEME["panel"], fg=color).pack(anchor="w", pady=(0, 10))
        tk.Label(panel, text=message, font=("Arial", 10), bg=THEME["panel"], fg="white", justify="left", wraplength=480).pack(anchor="w")
        btn_row = tk.Frame(panel, bg=THEME["panel"])
        btn_row.pack(fill="x", pady=(15, 0))

        def close(val):
            result["value"] = val
            done.set(True)

        if kind == "yesno":
            tk.Button(btn_row, text="NO", command=lambda: close(False), bg="#222222", fg="white", relief="flat", padx=15, pady=4).pack(side="right", padx=(5, 0))
            tk.Button(btn_row, text="YES", command=lambda: close(True), bg=THEME["accent"], fg="white", relief="flat", padx=15, pady=4).pack(side="right")
        else:
            tk.Button(btn_row, text="OK", command=lambda: close(None), bg=THEME["accent"], fg="white", relief="flat", padx=15, pady=4).pack(side="right")
        panel.update_idletasks()
        panel.place(relx=0.5, rely=0.4, anchor="center")
        panel.lift()
        self.root.bind("<Return>", lambda e: close(default_yes if kind == "yesno" else None))
        self.root.bind("<Escape>", lambda e: close(False if kind == "yesno" else None))
        try:
            self.root.wait_variable(done)
        finally:
            try:
                self.root.unbind("<Return>")
                self.root.unbind("<Escape>")
            except tk.TclError:
                pass
            try:
                panel.destroy()
            except tk.TclError:
                pass
        return result["value"]

    def _dialog_info(self, title, message):
        return self._dialog(title, message, "info")

    def _dialog_warn(self, title, message):
        return self._dialog(title, message, "warn")

    def _dialog_error(self, title, message):
        return self._dialog(title, message, "error")

    def _dialog_yesno(self, title, message, default_yes=True):
        return self._dialog(title, message, "yesno", default_yes)

    def _apply_ttk_theme(self):
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("TNotebook", background=THEME["bg"], borderwidth=0, tabmargins=(4, 6, 4, 0))
        style.configure("TNotebook.Tab", background=THEME["field"], foreground=THEME["fg_dim"],
                        padding=(16, 9), font=("Arial", 10, "bold"))
        style.map("TNotebook.Tab", background=[("selected", THEME["accent"])],
                  foreground=[("selected", "#ffffff")])
        style.configure("Vertical.TScrollbar", background="#222222", troughcolor=THEME["panel"], bordercolor=THEME["panel"], arrowcolor=THEME["fg_dim"])
        self.style = style

    def setup_ui_components(self):
        self._build_title_bar()
        header = tk.Label(self.root, text="CAFFZY  /  GRAPHICS INJECTOR", font=("Arial", 20, "bold"), bg=THEME["bg"], fg=THEME["fg"])
        header.pack(pady=15)
        self.register_scalable_widget(header, "Impact", 22, "pady", 15)

        self._build_status_footer()
        self._build_action_bar()

        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill="both", expand=True, padx=15, pady=5)

        self.tab_presets = tk.Frame(self.notebook, bg=THEME["panel"])
        self.tab_sliders = tk.Frame(self.notebook, bg=THEME["panel"])
        self.tab_quality = tk.Frame(self.notebook, bg=THEME["panel"])
        self.tab_display = tk.Frame(self.notebook, bg=THEME["panel"])
        self.tab_diagnostics = tk.Frame(self.notebook, bg=THEME["panel"])

        self.notebook.add(self.tab_presets, text="PROFILES")
        self.notebook.add(self.tab_sliders, text="LUMEN / RAY TRACING")
        self.notebook.add(self.tab_quality, text="GRAPHICS QUALITY")
        self.notebook.add(self.tab_display, text="DISPLAY & COLOR")
        self.notebook.add(self.tab_diagnostics, text="DIAGNOSTICS")

        self.render_diagnostics_tab()
        self.render_profiles_tab()
        self.render_sliders_tab()
        self.render_quality_tab()
        self.render_display_tab()

    def _build_title_bar(self):
        tb = tk.Frame(self.root, bg=THEME["panel"], height=36, relief="flat")
        tb.pack(fill="x", side="top")
        tb.pack_propagate(False)
        tb.bind("<Button-1>", self.initiate_window_drag_intent)
        tb.bind("<B1-Motion>", self.execute_window_drag_motion)
        title = tk.Label(tb, text="  CAFFZY GRAPHICS INJECTOR", font=("Arial", 10, "bold"), bg=THEME["panel"], fg=THEME["fg_dim"])
        title.pack(side="left")
        title.bind("<Button-1>", self.initiate_window_drag_intent)
        title.bind("<B1-Motion>", self.execute_window_drag_motion)
        for text, cmd, active_bg in [("✕", self.root.destroy, "red"), ("☐", self.toggle_isolated_fullscreen, THEME["accent"]), ("—", self.minimize_window, "#222222")]:
            tk.Button(tb, text=text, command=cmd, bg=THEME["panel"], fg=THEME["fg"], activebackground=active_bg, activeforeground="white", relief="flat", font=("Arial", 10), bd=0, width=4).pack(side="right", fill="y")

    def _build_status_footer(self):
        footer = tk.Frame(self.root, bg=THEME["bg"])
        footer.pack(fill="x", side="bottom", padx=15, pady=5)
        self.status_label = tk.Label(footer, text=f"VRAM Telemetry Cap: {self.allocated_pool_size}MB Set", font=("Arial", 10, "italic"), bg=THEME["bg"], fg=THEME["info"])
        self.status_label.pack(side="left")
        self.register_scalable_widget(self.status_label, "Arial", 10)

        try:
            grip = tk.Label(footer, text="◢", font=("Arial", 12), bg=THEME["bg"], fg=THEME["fg_dim"], cursor="bottom_right_corner")
        except tk.TclError:
            grip = tk.Label(footer, text="◢", font=("Arial", 12), bg=THEME["bg"], fg=THEME["fg_dim"])
        grip.pack(side="right", padx=(8, 0))
        grip.bind("<Button-1>", self._grip_start)
        grip.bind("<B1-Motion>", self._grip_drag)

        ver = tk.Label(footer, text=f"v{VERSION}-steam", font=("Arial", 10, "bold"), bg=THEME["bg"], fg=THEME["accent"])
        ver.pack(side="right")
        self.register_scalable_widget(ver, "Arial", 10)

    def _refresh_inject_profile_btn(self):
        if hasattr(self, "inject_profile_btn") and self.inject_profile_btn.winfo_exists():
            picked = self.settings.get("inject_operating_profile") or self.selected_profile.get()
            self.inject_profile_btn.config(text=f"INJECT PROFILE: {picked}")

    def _build_action_bar(self):
        bar = tk.Frame(self.root, bg=THEME["bg"])
        bar.pack(pady=10, fill="x", padx=15, side="bottom")
        self.register_scalable_widget(bar, None, 0, "pady", 10)
        _init_prof = self.settings.get("inject_operating_profile") or self.selected_profile.get()
        self.inject_profile_btn = tk.Button(bar, text=f"INJECT PROFILE: {_init_prof}", command=self.choose_inject_operating_profile, bg="#162436", fg=THEME["info"], font=("Arial", 9, "bold"), relief="flat", bd=0)
        self.inject_profile_btn.pack(side="left", expand=True, fill="x", padx=4, pady=5)
        self.register_scalable_widget(self.inject_profile_btn, "Arial", 9, "padx", 4)
        actions = [("PURGE", self.execute_factory_purge, "#330011", THEME["danger"]), ("DRY RUN", self.execute_dry_run, "#222222", THEME["info"]), ("INJECT", self.execute_live_injection, THEME["accent"], "white"), ("INJECT & LAUNCH", self.inject_and_launch, "#003311", THEME["success"])]
        for label, cmd, bg, fg in actions:
            btn = tk.Button(bar, text=label, command=cmd, bg=bg, fg=fg, font=("Arial", 9, "bold"), relief="flat", bd=0)
            btn.pack(side="left", expand=True, fill="x", padx=4, pady=5)
            self.register_scalable_widget(btn, "Arial", 9, "padx", 4)

    def _make_scrollable(self, parent):
        canvas = tk.Canvas(parent, bg=THEME["panel"], highlightthickness=0)
        sb = ttk.Scrollbar(parent, orient="vertical", command=canvas.yview)
        inner = tk.Frame(canvas, bg=THEME["panel"])
        window_id = canvas.create_window((0, 0), window=inner, anchor="nw")
        inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(window_id, width=e.width))
        canvas.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)
        self._scroll_canvases.append(canvas)
        return inner

    def _on_wheel(self, event):
        try:
            widget = self.root.winfo_containing(event.x_root, event.y_root)
        except (KeyError, tk.TclError):
            return
        while widget is not None:
            if widget in self._scroll_canvases:
                if event.num == 4:
                    step = -1
                elif event.num == 5:
                    step = 1
                else:
                    step = -1 if event.delta > 0 else 1
                widget.yview_scroll(step * 2, "units")
                return
            widget = widget.master

    def initiate_window_drag_intent(self, event):
        self.drag_start_x = event.x_root
        self.drag_start_y = event.y_root

    def execute_window_drag_motion(self, event):
        if self.is_fullscreen:
            return
        dx = event.x_root - self.drag_start_x
        dy = event.y_root - self.drag_start_y
        self.root.geometry(f"+{self.root.winfo_x() + dx}+{self.root.winfo_y() + dy}")
        self.drag_start_x = event.x_root
        self.drag_start_y = event.y_root

    def _grip_start(self, event):
        self._grip_origin = (event.x_root, event.y_root, self.root.winfo_width(), self.root.winfo_height())

    def _grip_drag(self, event):
        if self.is_fullscreen:
            return
        x0, y0, w0, h0 = self._grip_origin
        w = max(520, w0 + event.x_root - x0)
        h = max(640, h0 + event.y_root - y0)
        self.root.geometry(f"{w}x{h}")

    def toggle_isolated_fullscreen(self):
        if not self.is_fullscreen:
            self.normal_geometry = self.root.geometry()
            # Let the window manager fullscreen on the monitor containing this window.
            self.root.overrideredirect(False)
            self.root.attributes("-fullscreen", True)
            self.is_fullscreen = True
        else:
            self.root.attributes("-fullscreen", False)
            self.root.overrideredirect(True)
            self.root.geometry(self.normal_geometry)
            self.is_fullscreen = False

    def minimize_window(self):
        self.root.overrideredirect(False)
        self.root.iconify()
        self.root.after(200, self._poll_restore_override)

    def _poll_restore_override(self):
        try:
            if self.root.state() == "normal":
                self.root.overrideredirect(True)
                self.root.attributes("-topmost", True)
                self.root.after(100, lambda: self.root.attributes("-topmost", False))
            else:
                self.root.after(200, self._poll_restore_override)
        except tk.TclError:
            pass

    def render_profiles_tab(self):
        for w in self.tab_presets.winfo_children():
            w.destroy()
        top = tk.Frame(self.tab_presets, bg=THEME["panel"])
        top.pack(fill="x", padx=20, pady=10)
        tk.Label(top, text="Choose an Operating Profile", font=("Arial", 12, "bold"), bg=THEME["panel"], fg=THEME["fg"]).pack(anchor="w")

        disp = tk.LabelFrame(self.tab_presets, text=" Injection Setup ", font=("Arial", 9, "bold"), bg=THEME["panel"], fg=THEME["accent"], bd=1, labelanchor="nw")
        disp.pack(fill="x", padx=20, pady=(0, 10))
        row1 = tk.Frame(disp, bg=THEME["panel"])
        row1.pack(fill="x", padx=10, pady=(8, 4))
        tk.Label(row1, text="IMPORTANT: Close NTE before injecting. Only the Lumen settings block in Engine.ini is changed. Scalability.ini and GameUserSettings.ini are never touched.", bg=THEME["panel"], fg=THEME["info"], font=("Arial", 8), wraplength=540, justify="left").pack(anchor="w")

        setup_actions = tk.Frame(disp, bg=THEME["panel"])
        setup_actions.pack(fill="x", padx=10, pady=(6, 4))
        tk.Button(setup_actions, text="SCAN & LINK GAME FILES", command=self.scan_and_link_game_files,
                  bg=THEME["field"], fg=THEME["info"], relief="flat", bd=0,
                  font=("Arial", 9, "bold"), padx=10, pady=6).pack(side="left", padx=(0, 8))
        tk.Button(setup_actions, text="SET DX12 IN ENGINE.INI", command=self.set_dx12_mode,
                  bg=THEME["field"], fg=THEME["success"], relief="flat", bd=0,
                  font=("Arial", 9, "bold"), padx=10, pady=6).pack(side="left")
        tk.Button(setup_actions, text="BROWSE GAME / LAUNCHER",
                  command=self.browse_game_executable,
                  bg=THEME["field"], fg=THEME["info"], relief="flat", bd=0,
                  font=("Arial", 9, "bold"), padx=10, pady=6).pack(side="left", padx=(8, 0))
        tk.Button(setup_actions, text="BROWSE CONFIG FOLDER",
                  command=self.browse_config_directory,
                  bg=THEME["field"], fg=THEME["info"], relief="flat", bd=0,
                  font=("Arial", 9, "bold"), padx=10, pady=6).pack(side="left", padx=(8, 0))
        row2 = tk.Frame(disp, bg=THEME["panel"])
        row2.pack(fill="x", padx=10, pady=(0, 8))
        tk.Checkbutton(row2, text="Lock Engine.ini read-only after injecting", variable=self.lock_var, command=self._on_display_change, bg=THEME["panel"], fg=THEME["fg_dim"], selectcolor=THEME["field"], activebackground=THEME["panel"], activeforeground=THEME["accent"], font=("Arial", 9)).pack(anchor="w")

        creator = tk.LabelFrame(self.tab_presets, text=" Save Current Sliders As Profile ", font=("Arial", 9, "bold"), bg=THEME["panel"], fg=THEME["accent"], bd=1, labelanchor="nw")
        creator.pack(fill="x", padx=20, pady=10)
        self.profile_name_entry = tk.Entry(creator, bg=THEME["field"], fg=THEME["fg"], insertbackground="white", font=("Arial", 10), bd=0, highlightthickness=1, highlightbackground=THEME["border"], highlightcolor=THEME["accent"])
        self.profile_name_entry.pack(side="left", fill="x", expand=True, padx=10, pady=10)
        self.profile_name_entry.bind("<Return>", lambda e: self.create_custom_profile_preset())
        tk.Button(creator, text="SAVE NEW MATRIX", command=self.create_custom_profile_preset, bg=THEME["info"], fg=THEME["bg"], font=("Arial", 9, "bold"), relief="flat", padx=10).pack(side="right", padx=10, pady=10)

        sc = tk.Frame(self.tab_presets, bg=THEME["panel"])
        sc.pack(fill="both", expand=True, padx=20, pady=5)
        self.prof_radio_frame = self._make_scrollable(sc)
        for prof in list(self.factory_presets.keys()) + list(self.custom_presets.keys()):
            self._render_profile_row(prof, is_custom=prof in self.custom_presets)

    def _on_display_change(self):
        self._save_settings()

    def _render_profile_row(self, prof, is_custom):
        card = tk.Frame(self.prof_radio_frame, bg=THEME["panel"], highlightthickness=1, highlightbackground=THEME["border"])
        card.pack(fill="x", anchor="w", padx=5, pady=4)
        row = tk.Frame(card, bg=THEME["panel"], pady=3)
        row.pack(fill="x")
        fg = THEME["accent"] if is_custom else THEME["info"]
        label = f"⭐ {prof} (User Profile)" if is_custom else prof
        rb = tk.Radiobutton(row, text=label, variable=self.selected_profile, value=prof,
            command=lambda p=prof: self._select_operating_profile(p), bg=THEME["panel"], fg=fg,
            selectcolor=THEME["field"], font=("Arial", 11), activebackground=THEME["panel"],
            activeforeground=THEME["accent"])
        rb.pack(side="left", padx=12)
        tk.Button(row, text="▾ SCREENSHOT / ICC", command=lambda p=prof: self._toggle_profile_details(p),
            bg=THEME["field"], fg=THEME["info"], relief="flat", padx=8).pack(side="right", padx=8, pady=3)
        if is_custom:
            tk.Button(row, text="✕", command=lambda p=prof: self.delete_custom_profile_preset(p),
                bg=THEME["panel"], fg="red", font=("Arial", 8, "bold"), relief="flat",
                activebackground=THEME["panel"], bd=0).pack(side="right", padx=4)
        details = tk.Frame(card, bg=THEME["panel"])
        self._profile_detail_frames = getattr(self, "_profile_detail_frames", {})
        self._profile_detail_frames[prof] = details
        if getattr(self, "_expanded_profile_details", None) == prof:
            details.pack(fill="x", padx=12, pady=(0, 10))
            self._populate_profile_details(details, prof)

    def _select_operating_profile(self, prof):
        self.apply_preset_selection(prof)
        # Selecting a profile also expands its inline screenshot/ICC details.
        self._expanded_profile_details = prof
        self.render_profiles_tab()

    def _toggle_profile_details(self, prof):
        current = getattr(self, "_expanded_profile_details", None)
        self._expanded_profile_details = None if current == prof else prof
        self.render_profiles_tab()

    def _refresh_profile_detail(self, prof):
        frame = getattr(self, "_profile_detail_frames", {}).get(prof)
        if frame is not None and frame.winfo_exists():
            for child in frame.winfo_children(): child.destroy()
            self._populate_profile_details(frame, prof)

    def _scan_icc_profiles(self):
        roots = ["/usr/share/color/icc", "/usr/local/share/color/icc",
                 os.path.expanduser("~/.local/share/icc"), os.path.expanduser("~/.local/share/color/icc"),
                 "/var/lib/colord/icc"]
        found = []
        for root in roots:
            if os.path.isdir(root):
                for base, _dirs, files in os.walk(root):
                    for name in files:
                        if name.lower().endswith((".icc", ".icm")):
                            path = os.path.join(base, name)
                            if os.path.isfile(path): found.append(path)
        return sorted(set(found), key=lambda x: (os.path.basename(x).lower(), x.lower()))

    def _profile_icc_path(self, prof):
        entries = self.settings.get("profile_displays", {})
        entry = entries.get(prof, {}) if isinstance(entries, dict) else {}
        path = entry.get("icc_path", "") if isinstance(entry, dict) else ""
        return path if path and os.path.isfile(path) else ""

    def _assign_profile_icc(self, prof, path):
        entries = self.settings.setdefault("profile_displays", {})
        if not isinstance(entries, dict): entries = {}; self.settings["profile_displays"] = entries
        entry = dict(entries.get(prof, {})) if isinstance(entries.get(prof), dict) else {}
        entry["icc_path"] = path
        entries[prof] = entry
        # Keep the active display controls in sync so _save_settings does not
        # overwrite this profile-specific ICC assignment with another profile's value.
        if prof == self.selected_profile.get() and "icc_path" in getattr(self, "display_vars", {}):
            self.display_vars["icc_path"].set(path)
        self._save_settings()
        self._refresh_profile_detail(prof)
        self.write_log_message(f"ICC LIBRARY: assigned {os.path.basename(path) if path else 'no ICC profile'} to '{prof}'")

    def _browse_profile_icc(self, prof):
        self.root.lift()
        self.root.update_idletasks()
        path = filedialog.askopenfilename(
            parent=self.root,title=f"Choose ICC profile for {prof}",
            initialdir="/usr/share/color/icc" if os.path.isdir("/usr/share/color/icc") else os.path.expanduser("~"),
            filetypes=[("ICC profiles", "*.icc *.icm"), ("All files", "*.*")])
        if path: self._assign_profile_icc(prof, path)

    def _apply_profile_icc_now(self, prof):
        if os.name == "nt":
            self.write_log_message(
                "WARNING: Native Windows ICC hardware application is not "
                "implemented yet; profile settings remain available."
            )
            return
        path = self._profile_icc_path(prof)
        output = self._resolve_kde_output_name()
        if not path or not output:
            self._dialog_error("ICC profile", "Choose an existing ICC profile and ensure a KDE output is selected.")
            return
        if not self._dialog_yesno("Apply ICC profile", f"Apply {os.path.basename(path)} to {output} now?"):
            return
        ok, message = kscreen_set_icc(output, path)
        self.write_log_message(("SUCCESS: " if ok else "ERROR: ") + message)

    def _profile_gallery_paths(self, prof):
        settings = self.settings.get("profile_screenshots", {})
        if not isinstance(settings, dict):
            settings = {}
        value = settings.get(prof, [])
        if isinstance(value, str):
            paths = [value] if value else []
        elif isinstance(value, (list, tuple)):
            paths = [str(p) for p in value if isinstance(p, str) and p]
        else:
            paths = []
        if settings.get(prof) != paths:
            settings[prof] = paths
            self.settings["profile_screenshots"] = settings
            self._save_settings()
        return paths

    def _profile_gallery_index(self, prof, count=None):
        indexes = self.settings.setdefault("profile_screenshot_index", {})
        if not isinstance(indexes, dict):
            indexes = {}
            self.settings["profile_screenshot_index"] = indexes
        try:
            index = int(indexes.get(prof, 0))
        except (TypeError, ValueError):
            index = 0
        if count is not None:
            index = max(0, min(index, max(0, count - 1)))
        indexes[prof] = index
        return index

    def _change_profile_screenshot(self, prof, step):
        paths = self._profile_gallery_paths(prof)
        if not paths:
            return
        index = (self._profile_gallery_index(prof, len(paths)) + step) % len(paths)
        self.settings.setdefault("profile_screenshot_index", {})[prof] = index
        self._save_settings()
        self._refresh_profile_detail(prof)

    def _draw_profile_gallery(self, canvas, prof):
        canvas.delete("all")
        paths = self._profile_gallery_paths(prof)
        if not paths:
            canvas.create_text(
                12, 12, anchor="nw",
                text="No screenshots yet. Add or drop game screenshots here.",
                fill=THEME["fg_dim"], font=("Arial", 10)
            )
            canvas.image_ref = None
            return

        index = self._profile_gallery_index(prof, len(paths))
        path = paths[index]

        if not os.path.isfile(path):
            canvas.create_text(
                12, 12, anchor="nw",
                text=f"Screenshot not found:\n{os.path.basename(path)}",
                fill=THEME["warn"], font=("Arial", 9)
            )
            canvas.image_ref = None
            return

        if not HAS_PIL:
            canvas.create_text(
                12, 12, anchor="nw",
                text="Install Pillow to display screenshots.",
                fill=THEME["warn"], font=("Arial", 9)
            )
            canvas.image_ref = None
            return

        try:
            image = Image.open(path).convert("RGB")
            preset = DISPLAY_PROFILE_PRESETS.get(prof, {})
            image = ImageEnhance.Contrast(image).enhance(
                max(0.5, min(1.8, float(preset.get("contrast", 50)) / 50.0))
            )

            width = max(1, canvas.winfo_width())
            height = max(1, canvas.winfo_height())
            if width < 100:
                width = 640
            if height < 60:
                height = 185

            resample = (
                Image.Resampling.LANCZOS
                if hasattr(Image, "Resampling") else Image.LANCZOS
            )
            image.thumbnail((width - 12, height - 12), resample)
            photo = ImageTk.PhotoImage(image)

            canvas.create_image(
                width // 2, height // 2,
                image=photo, anchor="center"
            )
            canvas.image_ref = photo
        except Exception as exc:
            canvas.create_text(
                12, 12, anchor="nw",
                text=f"Could not preview screenshot: {exc}",
                fill=THEME["warn"], font=("Arial", 9)
            )
            canvas.image_ref = None

    def _store_profile_screenshot(self, prof, source):
        folder = os.path.join(HOME, ".nte_profile_screenshots")
        os.makedirs(folder, exist_ok=True)

        safe = re.sub(r"[^A-Za-z0-9._-]+", "_", prof).strip("._") or "profile"
        ext = os.path.splitext(source)[1].lower()
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        dest = os.path.join(folder, f"{safe}_{stamp}{ext}")

        shutil.copy2(source, dest)

        paths = self._profile_gallery_paths(prof)
        paths.append(dest)

        settings = self.settings.get("profile_screenshots", {})
        if not isinstance(settings, dict):
            settings = {}
        settings[prof] = paths
        self.settings["profile_screenshots"] = settings

        indexes = self.settings.setdefault("profile_screenshot_index", {})
        if not isinstance(indexes, dict):
            indexes = {}
            self.settings["profile_screenshot_index"] = indexes
        indexes[prof] = len(paths) - 1

        self._save_settings()

    def _register_profile_drop_target(self, widget, prof):
        """Allow an image to be dropped onto this profile's preview."""
        if not HAS_DND:
            return

        try:
            widget.drop_target_register(DND_FILES)
            widget.dnd_bind(
                "<<Drop>>",
                lambda event, p=prof: self._handle_profile_screenshot_drop(event, p)
            )
        except Exception as exc:
            self.write_log_message(f"DRAG/DROP: registration failed: {exc}")

    def _handle_profile_screenshot_drop(self, event, prof):
        """Store the first supported image dropped onto a profile."""
        try:
            paths = self.root.tk.splitlist(event.data)
            if not paths:
                return "break"

            path = str(paths[0]).strip()
            allowed = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}

            if not path.lower().endswith(tuple(allowed)):
                self._dialog_error(
                    "Unsupported image",
                    "Please drop a PNG, JPG, JPEG, WEBP or BMP image."
                )
                return "break"

            if not os.path.isfile(path):
                self._dialog_error("Image not found", path)
                return "break"

            self._store_profile_screenshot(prof, path)
            self._refresh_profile_detail(prof)
            self.write_log_message(
                f"PROFILE SCREENSHOT: dropped {os.path.basename(path)} "
                f"onto '{prof}'"
            )

        except (OSError, shutil.Error) as exc:
            self._dialog_error("Screenshot copy failed", str(exc))
        except Exception as exc:
            self._dialog_error("Drag-and-drop error", str(exc))

        return "break"

    def _populate_profile_details(self, parent, prof):
        tk.Label(
            parent, text="PROFILE SCREENSHOT GALLERY",
            bg=THEME["panel"], fg=THEME["accent"],
            font=("Arial", 8, "bold")
        ).pack(anchor="w", pady=(2, 4))

        canvas = tk.Canvas(
            parent, height=230, bg="#080d18",
            highlightthickness=1,
            highlightbackground=THEME["border"]
        )
        canvas.pack(fill="x", expand=True, pady=(0, 5))
        self._register_profile_drop_target(canvas, prof)

        self._profile_detail_canvases = getattr(
            self, "_profile_detail_canvases", {}
        )
        self._profile_detail_canvases[prof] = canvas

        canvas.bind(
            "<Configure>",
            lambda event, c=canvas, p=prof: self._draw_profile_gallery(c, p)
        )
        self._draw_profile_gallery(canvas, prof)

        paths = self._profile_gallery_paths(prof)
        index = self._profile_gallery_index(prof, len(paths))
        nav = tk.Frame(parent, bg=THEME["panel"])
        nav.pack(fill="x", pady=(0, 8))

        tk.Button(
            nav, text="◀", width=4,
            command=lambda p=prof: self._change_profile_screenshot(p, -1),
            bg=THEME["field"], fg=THEME["info"],
            relief="flat"
        ).pack(side="left")

        counter = tk.Label(
            nav, text=f"{index + 1} / {len(paths)}" if paths else "0 / 0",
            bg=THEME["panel"], fg=THEME["fg"],
            font=("Arial", 9, "bold")
        )
        counter.pack(side="left", padx=12)

        tk.Button(
            nav, text="▶", width=4,
            command=lambda p=prof: self._change_profile_screenshot(p, 1),
            bg=THEME["field"], fg=THEME["info"],
            relief="flat"
        ).pack(side="left")

        tk.Button(
            nav, text="ADD SCREENSHOTS",
            command=lambda p=prof: self._pick_profile_screenshot(p),
            bg=THEME["field"], fg=THEME["success"],
            relief="flat", padx=8
        ).pack(side="left", padx=(14, 5))

        tk.Button(
            nav, text="REMOVE CURRENT",
            command=lambda p=prof: self._remove_profile_screenshot(p),
            bg=THEME["field"], fg=THEME["danger"],
            relief="flat", padx=8
        ).pack(side="left")

        if HAS_DND:
            tk.Label(
                parent, text="You can also drag and drop screenshots onto the preview.",
                bg=THEME["panel"], fg=THEME["info"],
                font=("Arial", 8)
            ).pack(anchor="w", pady=(0, 6))

        tk.Label(
            parent, text="ICC COLOUR PROFILE (monitor calibration)",
            bg=THEME["panel"], fg=THEME["accent"],
            font=("Arial", 8, "bold")
        ).pack(anchor="w", pady=(4, 3))

        profiles = self._scan_icc_profiles()
        current = self._profile_icc_path(prof)
        options = ["Use monitor default"] + profiles
        var = tk.StringVar(
            value=current if current in profiles
            else (current or "Use monitor default")
        )

        menu = tk.OptionMenu(parent, var, *options)
        menu.configure(
            bg=THEME["field"], fg=THEME["fg"],
            activebackground=THEME["field"],
            highlightthickness=0, relief="flat"
        )
        menu.pack(fill="x", pady=(0, 5))

        actions = tk.Frame(parent, bg=THEME["panel"])
        actions.pack(fill="x")

        tk.Button(
            actions, text="ASSIGN SELECTED ICC",
            command=lambda p=prof, v=var: self._assign_profile_icc(
                p, "" if v.get() == "Use monitor default" else v.get()
            ),
            bg=THEME["field"], fg=THEME["success"],
            relief="flat", padx=8
        ).pack(side="left")

        tk.Button(
            actions, text="BROWSE ICC…",
            command=lambda p=prof: self._browse_profile_icc(p),
            bg=THEME["field"], fg=THEME["info"],
            relief="flat", padx=8
        ).pack(side="left", padx=5)

        tk.Button(
            actions, text="APPLY ICC NOW",
            command=lambda p=prof: self._apply_profile_icc_now(p),
            bg=THEME["field"], fg=THEME["warn"],
            relief="flat"
        ).pack(side="left")

        tk.Label(
            parent,
            text=f"{len(profiles)} ICC/ICM file(s) found in standard system locations. "
                 "ICC profiles describe your display; they are not artistic filters.",
            bg=THEME["panel"], fg=THEME["fg_dim"],
            font=("Arial", 8), wraplength=700, justify="left"
        ).pack(anchor="w", pady=(5, 0))

    def _pick_profile_screenshot(self, prof=None):
        prof = prof or self.selected_profile.get()
        self.root.lift()
        self.root.update_idletasks()

        selected = filedialog.askopenfilenames(
            parent=self.root,
            title=f"Add screenshots to {prof}",
            initialdir=os.path.expanduser("~/Pictures")
            if os.path.isdir(os.path.expanduser("~/Pictures")) else HOME,
            filetypes=[
                ("Game screenshots", "*.png *.jpg *.jpeg *.webp *.bmp"),
                ("All files", "*.*")
            ]
        )
        if not selected:
            return

        try:
            for path in selected:
                self._store_profile_screenshot(prof, path)
            self._refresh_profile_detail(prof)
            self.write_log_message(
                f"PROFILE GALLERY: added {len(selected)} screenshot(s) to '{prof}'"
            )
        except (OSError, shutil.Error) as exc:
            self._dialog_error("Screenshot copy failed", str(exc))

    def _remove_profile_screenshot(self, prof=None):
        prof = prof or self.selected_profile.get()
        paths = self._profile_gallery_paths(prof)

        if not paths:
            return

        index = self._profile_gallery_index(prof, len(paths))
        removed = paths.pop(index)

        folder = os.path.realpath(
            os.path.join(HOME, ".nte_profile_screenshots")
        )
        if (
            removed
            and os.path.realpath(removed).startswith(folder + os.sep)
            and os.path.isfile(removed)
        ):
            try:
                os.remove(removed)
            except OSError:
                pass

        settings = self.settings.get("profile_screenshots", {})
        if not isinstance(settings, dict):
            settings = {}
        settings[prof] = paths
        self.settings["profile_screenshots"] = settings

        indexes = self.settings.setdefault("profile_screenshot_index", {})
        if not isinstance(indexes, dict):
            indexes = {}
            self.settings["profile_screenshot_index"] = indexes
        indexes[prof] = min(index, max(0, len(paths) - 1))

        self._save_settings()
        self._refresh_profile_detail(prof)
        self.write_log_message(
            f"PROFILE GALLERY: removed one screenshot from '{prof}'"
        )

    def _render_profile_screenshot_panel(self):
        # Kept as a compatibility no-op; screenshot controls now live under each operating profile.
        return

    def render_sliders_tab(self):
        self.slider_vars = {}
        for key, lbl, lo, hi, is_int, cat in SLIDER_SPECS:
            if hi is None:
                hi = self.pool_cap
            self.slider_vars[key] = {"lbl": lbl, "min": lo, "max": hi, "val": tk.DoubleVar(), "is_int": is_int, "cat": cat}

        header = tk.Frame(self.tab_sliders, bg=THEME["panel"])
        header.pack(fill="x", padx=15, pady=8)
        tk.Label(header, text="Lumen & Reflection Controls", font=("Arial", 13, "bold"), bg=THEME["panel"], fg=THEME["fg"]).pack(side="left")
        tk.Button(header, text="↻ RESET PROFILE", command=lambda: self.apply_preset_selection(self.selected_profile.get()), bg=THEME["field"], fg=THEME["info"], relief="flat", bd=0, font=("Arial", 9, "bold"), padx=10).pack(side="right")
        tuning_actions = tk.Frame(self.tab_sliders, bg=THEME["panel"])
        tuning_actions.pack(fill="x", padx=15, pady=(0, 4))
        tk.Button(tuning_actions, text="SAVE CURRENT TUNING AS PRESET OVERRIDES", command=self.save_preset_overrides, bg=THEME["field"], fg=THEME["success"], relief="flat", bd=0, font=("Arial", 8, "bold"), padx=8).pack(side="left", padx=(0, 6))
        tk.Button(tuning_actions, text="RESET THIS PRESET TO FACTORY / BASE", command=self.reset_preset_overrides, bg=THEME["field"], fg=THEME["warn"], relief="flat", bd=0, font=("Arial", 8, "bold"), padx=8).pack(side="left")

        note = tk.Label(self.tab_sliders,
                        text="Lumen and reflection quality controls are managed in Engine.ini. NTE menu visibility flags are separate from renderer capabilities; these sliders tune supported Lumen settings and do not enable hardware ray tracing.",
                        font=("Arial", 9), bg=THEME["panel"], fg=THEME["fg_dim"], wraplength=820, justify="left")
        note.pack(anchor="w", padx=16, pady=(2, 6))

        nanite_profiles = self.settings.get("nanite_disabled_profiles", {})
        if not isinstance(nanite_profiles, dict):
            nanite_profiles = {}
        self.nanite_disabled_var = tk.BooleanVar(
            master=self.tab_sliders,
            value=bool(nanite_profiles.get(self.selected_profile.get(), False))
        )
        nanite_row = tk.Frame(self.tab_sliders, bg=THEME["panel"])
        nanite_row.pack(fill="x", padx=16, pady=(0, 8))
        tk.Checkbutton(
            nanite_row,
            text="Disable Nanite (experimental)",
            variable=self.nanite_disabled_var,
            command=self.save_nanite_profile_setting,
            bg=THEME["panel"],
            fg=THEME["warn"],
            activebackground=THEME["panel"],
            activeforeground=THEME["warn"],
            selectcolor=THEME["field"],
            font=("Arial", 9, "bold"),
        ).pack(anchor="w")
        tk.Label(
            nanite_row,
            text="Writes r.Nanite=0 to Engine.ini when enabled. Disabling Nanite "
                 "may increase draw calls and reduce performance in detailed scenes.",
            bg=THEME["panel"],
            fg=THEME["fg_dim"],
            font=("Arial", 8),
            wraplength=820,
            justify="left",
        ).pack(anchor="w", padx=(22, 0))
        rt_profiles = self.settings.get("hardware_rt_profiles", {})
        if not isinstance(rt_profiles, dict):
            rt_profiles = {}
        rt_saved = rt_profiles.get(self.selected_profile.get(), {})
        if not isinstance(rt_saved, dict):
            rt_saved = {}

        self.rt_direct_lighting_var = tk.BooleanVar(
            master=self.tab_sliders,
            value=bool(rt_saved.get("direct_lighting", False)),
        )
        self.rt_radiosity_var = tk.BooleanVar(
            master=self.tab_sliders,
            value=bool(rt_saved.get("radiosity", False)),
        )

        rt_row = tk.LabelFrame(
            self.tab_sliders,
            text=" EXPERIMENTAL HARDWARE RAY TRACING ",
            bg=THEME["panel"],
            fg=THEME["warn"],
            font=("Arial", 9, "bold"),
        )
        rt_row.pack(fill="x", padx=16, pady=(0, 8))

        tk.Checkbutton(
            rt_row,
            text="Hardware RT — Direct Lighting",
            variable=self.rt_direct_lighting_var,
            command=self.save_hardware_rt_profile_setting,
            bg=THEME["panel"],
            fg=THEME["fg"],
            activebackground=THEME["panel"],
            activeforeground=THEME["fg"],
            selectcolor=THEME["field"],
            font=("Arial", 9, "bold"),
        ).pack(anchor="w", padx=8, pady=(4, 0))

        tk.Checkbutton(
            rt_row,
            text="Hardware RT — Radiosity",
            variable=self.rt_radiosity_var,
            command=self.save_hardware_rt_profile_setting,
            bg=THEME["panel"],
            fg=THEME["fg"],
            activebackground=THEME["panel"],
            activeforeground=THEME["fg"],
            selectcolor=THEME["field"],
            font=("Arial", 9, "bold"),
        ).pack(anchor="w", padx=8)

        tk.Label(
            rt_row,
            text=(
                "Experimental Engine settings. Each option is independent and "
                "OFF by default. The game may ignore these CVars; enabling them "
                "does not guarantee hardware ray tracing will work."
            ),
            bg=THEME["panel"],
            fg=THEME["fg_dim"],
            font=("Arial", 8),
            wraplength=820,
            justify="left",
        ).pack(anchor="w", padx=30, pady=(0, 6))

        sc = tk.Frame(self.tab_sliders, bg=THEME["panel"])
        sc.pack(fill="both", expand=True, padx=10, pady=10)
        scroll_frame = self._make_scrollable(sc)

        for cat_id, cat_title in SLIDER_CATEGORIES:
            tk.Label(scroll_frame, text=f"\n--- {cat_title} ---", font=("Arial", 10, "bold"), bg=THEME["panel"], fg=THEME["info"]).pack(anchor="w", pady=4)
            for key, cfg in self.slider_vars.items():
                if cfg["cat"] == cat_id:
                    self._render_slider(scroll_frame, key, cfg)

    def render_quality_tab(self):
        for w in self.tab_quality.winfo_children():
            w.destroy()
        self.quality_vars = {}
        header = tk.Frame(self.tab_quality, bg=THEME["panel"])
        header.pack(fill="x", padx=15, pady=8)
        tk.Label(header, text="Graphics Quality — per operating profile", font=("Arial", 13, "bold"), bg=THEME["panel"], fg=THEME["fg"]).pack(side="left")
        tk.Button(header, text="RESET PROFILE QUALITY", command=self.reset_quality_profile, bg=THEME["field"], fg=THEME["warn"], relief="flat", bd=0, padx=8).pack(side="right")
        tk.Label(self.tab_quality, text="Renderer controls are written to the managed Engine.ini block. Individual CVar support depends on the game's UE build; unknown or overridden CVars may be ignored.", wraplength=820, justify="left", bg=THEME["panel"], fg=THEME["fg_dim"], font=("Arial", 9)).pack(anchor="w", padx=16, pady=(0, 6))
        body = tk.Frame(self.tab_quality, bg=THEME["panel"])
        body.pack(fill="both", expand=True, padx=12, pady=6)
        scroll = self._make_scrollable(body)
        for key, label, lo, hi, is_int in QUALITY_SPECS:
            if key == "r.Streaming.PoolSize":
                hi = min(hi, self.pool_cap)
            row = tk.Frame(scroll, bg=THEME["panel"], pady=3)
            row.pack(fill="x", padx=6)
            var = tk.DoubleVar(value=QUALITY_DEFAULTS.get(self.selected_profile.get(), QUALITY_DEFAULTS[DEFAULT_PROFILE]).get(key, lo))
            self.quality_vars[key] = {"val": var, "min": lo, "max": hi, "is_int": is_int, "label": label}
            tk.Label(row, text=label, width=27, anchor="w", bg=THEME["panel"], fg=THEME["fg"], font=("Arial", 9)).pack(side="left")
            scale = tk.Scale(row, from_=lo, to=hi, resolution=1 if is_int else 0.05, orient="horizontal", variable=var, showvalue=True, length=390, bg=THEME["panel"], fg=THEME["info"], troughcolor=THEME["trough"], highlightthickness=0, bd=0)
            scale.pack(side="left", fill="x", expand=True, padx=8)
        actions = tk.Frame(self.tab_quality, bg=THEME["panel"])
        actions.pack(fill="x", padx=15, pady=8)
        tk.Button(actions, text="SAVE QUALITY TO THIS PROFILE", command=self.save_quality_profile, bg=THEME["field"], fg=THEME["success"], relief="flat", padx=10, pady=6).pack(side="left")
        self._load_quality_for_profile(self.selected_profile.get())

    def save_nanite_profile_setting(self):
        name = self.selected_profile.get()
        profiles = self.settings.get("nanite_disabled_profiles", {})
        if not isinstance(profiles, dict):
            profiles = {}
        profiles[name] = bool(self.nanite_disabled_var.get())
        self.settings["nanite_disabled_profiles"] = profiles
        self._save_settings()
        state = "disabled" if profiles[name] else "normal game behaviour"
        self.write_log_message(f"NANITE: {state} selected for profile '{name}'")

    def save_hardware_rt_profile_setting(self):
        name = self.selected_profile.get()
        profiles = self.settings.get("hardware_rt_profiles", {})
        if not isinstance(profiles, dict):
            profiles = {}

        profiles[name] = {
            "direct_lighting": bool(self.rt_direct_lighting_var.get()),
            "radiosity": bool(self.rt_radiosity_var.get()),
        }
        self.settings["hardware_rt_profiles"] = profiles
        self._save_settings()
        self.write_log_message(
            f"HARDWARE RT: saved independent options for profile {name!r}"
        )

    def _quality_values(self):
        result = {}
        for key, cfg in getattr(self, "quality_vars", {}).items():
            value = cfg["val"].get()
            result[key] = int(round(value)) if cfg["is_int"] else round(float(value), 2)
        return result

    def _load_quality_for_profile(self, name):
        if not hasattr(self, "quality_vars"):
            return
        values = dict(QUALITY_DEFAULTS.get(name, QUALITY_DEFAULTS[DEFAULT_PROFILE]))
        saved = self.settings.get("quality_overrides", {})
        if isinstance(saved, dict) and isinstance(saved.get(name), dict):
            values.update(saved[name])
        for key, cfg in self.quality_vars.items():
            if key in values:
                try:
                    cfg["val"].set(max(cfg["min"], min(cfg["max"], float(values[key]))))
                except (TypeError, ValueError):
                    pass
        self._refresh_profile_screenshot()

    def save_quality_profile(self):
        name = self.selected_profile.get()
        saved = self.settings.get("quality_overrides", {})
        if not isinstance(saved, dict): saved = {}
        saved[name] = self._quality_values()
        self.settings["quality_overrides"] = saved
        self._save_settings()
        self.status_label.config(text=f"Saved graphics quality for: {name}", fg=THEME["success"])
        self.write_log_message(f"GRAPHICS QUALITY: saved per-profile settings for '{name}'")

    def reset_quality_profile(self):
        name = self.selected_profile.get()
        defaults = self.settings.get("quality_overrides", {})
        if isinstance(defaults, dict): defaults.pop(name, None)
        self.settings["quality_overrides"] = defaults
        self._load_quality_for_profile(name)
        self._save_settings()

    def _render_profile_screenshot_panel(self):
        panel = tk.LabelFrame(self.tab_quality, text=" PROFILE SCREENSHOT / LIVE VIEW ", bg=THEME["panel"], fg=THEME["accent"], font=("Arial", 9, "bold"))
        panel.pack(fill="x", padx=15, pady=(4, 10))
        self.profile_preview_canvas = tk.Canvas(panel, height=190, bg="#080d18", highlightthickness=1, highlightbackground=THEME["border"])
        self.profile_preview_canvas.pack(fill="x", padx=8, pady=8)
        row = tk.Frame(panel, bg=THEME["panel"]); row.pack(fill="x", padx=8, pady=(0, 8))
        tk.Button(row, text="LOAD SCREENSHOT FOR THIS PROFILE", command=self._pick_profile_screenshot, bg=THEME["field"], fg=THEME["info"], relief="flat", padx=8).pack(side="left")
        tk.Button(row, text="REMOVE SCREENSHOT", command=self._remove_profile_screenshot, bg=THEME["field"], fg=THEME["danger"], relief="flat", padx=8).pack(side="left", padx=6)
        self.profile_screenshot_label = tk.Label(row, text="No screenshot assigned", bg=THEME["panel"], fg=THEME["fg_dim"], font=("Arial", 8))
        self.profile_screenshot_label.pack(side="left", padx=8)
        self._refresh_profile_screenshot()

    def _profile_screenshot_path(self):
        paths = self.settings.get("profile_screenshots", {})
        return paths.get(self.selected_profile.get(), "") if isinstance(paths, dict) else ""

    def _pick_profile_screenshot(self, prof=None):
        prof = prof or self.selected_profile.get()
        self.root.lift()
        self.root.update_idletasks()

        selected = filedialog.askopenfilenames(
            parent=self.root,
            title=f"Add screenshots to {prof}",
            initialdir=os.path.expanduser("~/Pictures")
            if os.path.isdir(os.path.expanduser("~/Pictures")) else HOME,
            filetypes=[
                ("Game screenshots", "*.png *.jpg *.jpeg *.webp *.bmp"),
                ("All files", "*.*")
            ]
        )
        if not selected:
            return

        try:
            for path in selected:
                self._store_profile_screenshot(prof, path)
            self._refresh_profile_detail(prof)
            self.write_log_message(
                f"PROFILE GALLERY: added {len(selected)} screenshot(s) to '{prof}'"
            )
        except (OSError, shutil.Error) as exc:
            self._dialog_error("Screenshot copy failed", str(exc))

    def _remove_profile_screenshot(self, prof=None):
        prof = prof or self.selected_profile.get()
        paths = self._profile_gallery_paths(prof)

        if not paths:
            return

        index = self._profile_gallery_index(prof, len(paths))
        removed = paths.pop(index)

        folder = os.path.realpath(
            os.path.join(HOME, ".nte_profile_screenshots")
        )
        if (
            removed
            and os.path.realpath(removed).startswith(folder + os.sep)
            and os.path.isfile(removed)
        ):
            try:
                os.remove(removed)
            except OSError:
                pass

        settings = self.settings.get("profile_screenshots", {})
        if not isinstance(settings, dict):
            settings = {}
        settings[prof] = paths
        self.settings["profile_screenshots"] = settings

        indexes = self.settings.setdefault("profile_screenshot_index", {})
        if not isinstance(indexes, dict):
            indexes = {}
            self.settings["profile_screenshot_index"] = indexes
        indexes[prof] = min(index, max(0, len(paths) - 1))

        self._save_settings()
        self._refresh_profile_detail(prof)
        self.write_log_message(
            f"PROFILE GALLERY: removed one screenshot from '{prof}'"
        )

    def _grade_profile_screenshot(self, image):
        """Approximate selected profile display contrast/temperature only."""
        from PIL import ImageEnhance
        prof = DISPLAY_PROFILE_PRESETS.get(self.selected_profile.get(), {})
        contrast = max(0.5, min(1.8, float(prof.get("contrast", 50)) / 50.0))
        image = ImageEnhance.Contrast(image).enhance(contrast)
        kelvin = int(prof.get("kelvin", 6500))
        if kelvin != 6500:
            r, g, b = image.split()
            if kelvin < 6500:
                strength = min(1.0, (6500 - kelvin) / 3500.0)
                r = r.point(lambda v: min(255, int(v * (1.0 + 0.16 * strength))))
                b = b.point(lambda v: max(0, int(v * (1.0 - 0.16 * strength))))
            else:
                strength = min(1.0, (kelvin - 6500) / 5500.0)
                r = r.point(lambda v: max(0, int(v * (1.0 - 0.12 * strength))))
                b = b.point(lambda v: min(255, int(v * (1.0 + 0.18 * strength))))
            image = Image.merge("RGB", (r, g, b))
        return image

    def _refresh_profile_screenshot(self):
        canvas = getattr(self, "profile_preview_canvas", None)
        if canvas is None: return
        canvas.delete("all")
        path = self._profile_screenshot_path()
        if path and os.path.isfile(path) and HAS_PIL:
            try:
                original = Image.open(path).convert("RGB")
                w = max(1, canvas.winfo_width()); h = max(1, canvas.winfo_height())
                if w < 100: w = 800
                half = max(1, (w - 24) // 2)
                thumb_h = max(1, h - 28)
                resample = Image.Resampling.LANCZOS if hasattr(Image, "Resampling") else Image.LANCZOS
                before = original.copy(); before.thumbnail((half, thumb_h), resample)
                after = self._grade_profile_screenshot(original.copy()); after.thumbnail((half, thumb_h), resample)
                p1 = ImageTk.PhotoImage(before); p2 = ImageTk.PhotoImage(after)
                canvas.create_image(8, 24, image=p1, anchor="nw")
                canvas.create_image(16 + half, 24, image=p2, anchor="nw")
                canvas.create_text(8, 7, anchor="nw", text="ORIGINAL", fill=THEME["fg"], font=("Arial", 8, "bold"))
                canvas.create_text(16 + half, 7, anchor="nw", text="PROFILE DISPLAY PREVIEW", fill=THEME["info"], font=("Arial", 8, "bold"))
                canvas.image_pair = (p1, p2)
                self.profile_screenshot_label.config(text=os.path.basename(path))
                return
            except Exception as exc:
                self.write_log_message(f"PROFILE SCREENSHOT: {exc}")
        canvas.create_text(20, 20, anchor="nw", text="Assign a game screenshot to this operating profile.\nThe adjusted preview approximates display contrast and colour temperature only.\nIt cannot synthesize new geometry, shadows, Lumen or view distance.", fill=THEME["fg_dim"], font=("Arial", 10))
        if hasattr(self, "profile_screenshot_label"):
            self.profile_screenshot_label.config(text="No screenshot assigned" if not path else "Screenshot unavailable")


    def _slider_value(self, key):
        cfg = self.slider_vars[key]
        raw = cfg["val"].get()
        if key in POW2_KEYS:
            return snap_pow2(raw, cfg["min"], cfg["max"])
        return int(round(raw)) if cfg["is_int"] else round(raw, 3)

    def _render_slider(self, parent, key, cfg):
        frame = tk.Frame(parent, bg=THEME["panel"], pady=4)
        frame.pack(fill="x", expand=True)
        label_var = tk.StringVar()
        tk.Label(frame, textvariable=label_var, font=("Arial", 9), bg=THEME["panel"], fg=THEME["fg"]).pack(anchor="w")

        def refresh(*_):
            val = self._slider_value(key)
            label_var.set(f"{cfg['lbl']}  [{cfg['min']} – {cfg['max']}]  →  {val}")
            self._schedule_preview_redraw()

        slider = tk.Scale(frame, from_=cfg["min"], to=cfg["max"], variable=cfg["val"], orient="horizontal", resolution=1 if cfg["is_int"] else 0.01, bg=THEME["field"], fg=THEME["accent"], troughcolor=THEME["trough"], highlightthickness=0, bd=0, showvalue=0)
        slider.pack(fill="x", expand=True, pady=1)
        cfg["val"].trace_add("write", refresh)
        refresh()

    def _render_live_preview(self, parent):
        wrapper = tk.Frame(parent, bg=THEME["panel"])
        wrapper.pack(fill="x", padx=15, pady=(8, 4))
        header_row = tk.Frame(wrapper, bg=THEME["panel"])
        header_row.pack(fill="x")
        tk.Label(header_row, text="LIVE PREVIEW", font=("Arial", 9, "bold"), bg=THEME["panel"], fg=THEME["accent"]).pack(side="left")
        self.preview_status_label = tk.Label(header_row, text="", font=("Arial", 8, "italic"), bg=THEME["panel"], fg=THEME["fg_dim"])
        self.preview_status_label.pack(side="left", padx=(10, 0))
        if HAS_PIL:
            tk.Button(header_row, text="BROWSE", command=self._pick_preview_image, bg=THEME["field"], fg=THEME["info"], font=("Arial", 8, "bold"), relief="flat", bd=0, padx=8, pady=2).pack(side="right")
            tk.Button(header_row, text="STEAM", command=self._pick_steam_folder, bg=THEME["field"], fg=THEME["success"], font=("Arial", 8, "bold"), relief="flat", bd=0, padx=8, pady=2).pack(side="right", padx=(0, 4))
            tk.Button(header_row, text=">", command=lambda: self._cycle_preview_image(1), bg=THEME["field"], fg=THEME["fg"], font=("Arial", 8, "bold"), relief="flat", bd=0, padx=6, pady=2).pack(side="right", padx=(0, 4))
            tk.Button(header_row, text="<", command=lambda: self._cycle_preview_image(-1), bg=THEME["field"], fg=THEME["fg"], font=("Arial", 8, "bold"), relief="flat", bd=0, padx=6, pady=2).pack(side="right", padx=(0, 4))
        self.preview_canvas = tk.Canvas(wrapper, bg="#000000", height=240, highlightthickness=1, highlightbackground=THEME["border"], bd=0)
        self.preview_canvas.pack(fill="x", pady=(4, 0))
        self.preview_canvas.bind("<Configure>", lambda e: self._schedule_preview_redraw())
        self._preview_redraw_job = None
        self._preview_source = None
        self._preview_resized_cache = None
        self._preview_canvas_size = (0, 0)
        self._preview_photo = None
        self._preview_current_path = None
        if HAS_PIL:
            path = self._find_preview_image()
            if path and self._load_preview_from_path(path):
                self._set_preview_status(f"image: {os.path.basename(path)}")
            else:
                self._set_preview_status("no image found - click BROWSE")
        else:
            self._set_preview_status("Pillow missing - pip install --user Pillow")
        self._schedule_preview_redraw()

    def _schedule_preview_redraw(self):
        if not hasattr(self, "preview_canvas"):
            return
        if getattr(self, "_preview_redraw_job", None):
            try:
                self.root.after_cancel(self._preview_redraw_job)
            except Exception:
                pass
        self._preview_redraw_job = self.root.after(30, self._redraw_preview)

    def _compute_grading_params(self):
        def val(key, default):
            try:
                return self.slider_vars[key]["val"].get()
            except Exception:
                return default
        return {"temp": val("preview.Temperature", 6500.0), "sat": val("preview.Saturation", 5.0), "contrast": val("preview.Contrast", 3.5), "mid": val("preview.Mid", 0.55), "gamma": val("preview.Gamma", 1.0)}

    def _apply_color_grading(self, hex_color):
        try:
            r = int(hex_color[1:3], 16) / 255.0
            g = int(hex_color[3:5], 16) / 255.0
            b = int(hex_color[5:7], 16) / 255.0
        except Exception:
            return hex_color
        params = getattr(self, "_grade_params", None) or {"temp": 6500.0, "sat": 5.0, "contrast": 3.5, "mid": 0.55, "gamma": 1.0}
        temp = params["temp"]
        if temp < 6500.0:
            f = min(1.0, (6500.0 - temp) / 5000.0)
            r *= 1.0 + 0.35 * f
            g *= 1.0 + 0.10 * f
            b *= 1.0 - 0.35 * f
        elif temp > 6500.0:
            f = min(1.0, (temp - 6500.0) / 5500.0)
            r *= 1.0 - 0.30 * f
            b *= 1.0 + 0.40 * f
        sat_m = max(0.0, params["sat"] / 5.0)
        lum = 0.299 * r + 0.587 * g + 0.114 * b
        r = lum + (r - lum) * sat_m
        g = lum + (g - lum) * sat_m
        b = lum + (b - lum) * sat_m
        con_m = max(0.05, params["contrast"] / 3.5)
        r = (r - 0.5) * con_m + 0.5
        g = (g - 0.5) * con_m + 0.5
        b = (b - 0.5) * con_m + 0.5
        lift = (params["mid"] - 0.55) * 1.5
        r += lift
        g += lift
        b += lift
        gamma = params["gamma"]
        if gamma > 0.01:
            inv = 1.0 / gamma
            r = max(0.0, r) ** inv
            g = max(0.0, g) ** inv
            b = max(0.0, b) ** inv
        r = max(0.0, min(1.0, r))
        g = max(0.0, min(1.0, g))
        b = max(0.0, min(1.0, b))
        return f"#{int(r * 255):02x}{int(g * 255):02x}{int(b * 255):02x}"

    def _find_preview_image(self):
        if not HAS_PIL:
            return None
        try:
            with open(PREVIEW_IMAGE_FILE) as f:
                p = f.read().strip()
            if p and os.path.exists(p):
                return p
        except OSError:
            pass
        project_dir = os.path.join(HOME, "nte-graphics-injector")
        for name in ("preview.png", "preview.jpg", "preview.jpeg", "preview.webp"):
            candidate = os.path.join(project_dir, name)
            if os.path.exists(candidate):
                return candidate
        for folder in steam_screenshot_dirs():
            newest = newest_file(images_in(folder))
            if newest:
                return newest
        return None

    def _load_preview_from_path(self, path):
        if not HAS_PIL or not path or not os.path.exists(path):
            return False
        try:
            img = Image.open(path).convert("RGB")
            if img.width > 1600:
                ratio = 1600 / img.width
                img = img.resize((1600, int(img.height * ratio)), Image.LANCZOS)
            self._preview_source = img
            self._preview_resized_cache = None
            self._preview_canvas_size = (0, 0)
            self._preview_current_path = path
            self.write_log_message(f"PREVIEW: loaded {path} ({img.width}x{img.height})")
            return True
        except Exception as e:
            self.write_log_message(f"PREVIEW: failed to load {path}: {e}")
            return False

    def _resize_preview_to_canvas(self, target_w, target_h):
        src = self._preview_source
        if src is None:
            return None
        if self._preview_resized_cache is not None and self._preview_canvas_size == (target_w, target_h):
            return self._preview_resized_cache
        src_w, src_h = src.size
        if (src_w / src_h) > (target_w / target_h):
            new_h = target_h
            new_w = int(src_w * (target_h / src_h))
            resized = src.resize((new_w, new_h), Image.LANCZOS)
            left = (new_w - target_w) // 2
            resized = resized.crop((left, 0, left + target_w, target_h))
        else:
            new_w = target_w
            new_h = int(src_h * (target_w / src_w))
            resized = src.resize((new_w, new_h), Image.LANCZOS)
            top = (new_h - target_h) // 2
            resized = resized.crop((0, top, target_w, top + target_h))
        self._preview_resized_cache = resized
        self._preview_canvas_size = (target_w, target_h)
        return resized

    def _apply_grading_pil(self, img):
        params = self._grade_params
        temp = params["temp"]
        if abs(temp - 6500.0) > 50:
            r, g, b = img.split()
            if temp < 6500.0:
                f = min(1.0, (6500.0 - temp) / 5000.0)
                r_lut = [min(255, int(i * (1.0 + 0.35 * f))) for i in range(256)]
                g_lut = [min(255, int(i * (1.0 + 0.10 * f))) for i in range(256)]
                b_lut = [max(0, int(i * (1.0 - 0.35 * f))) for i in range(256)]
            else:
                f = min(1.0, (temp - 6500.0) / 5500.0)
                r_lut = [max(0, int(i * (1.0 - 0.30 * f))) for i in range(256)]
                g_lut = list(range(256))
                b_lut = [min(255, int(i * (1.0 + 0.40 * f))) for i in range(256)]
            r = r.point(r_lut)
            g = g.point(g_lut)
            b = b.point(b_lut)
            img = Image.merge("RGB", (r, g, b))
        sat_m = max(0.0, params["sat"] / 5.0)
        if abs(sat_m - 1.0) > 0.02:
            img = ImageEnhance.Color(img).enhance(sat_m)
        con_m = max(0.05, params["contrast"] / 3.5)
        if abs(con_m - 1.0) > 0.02:
            img = ImageEnhance.Contrast(img).enhance(con_m)
        lift = (params["mid"] - 0.55) * 1.5
        if abs(lift) > 0.005:
            img = ImageEnhance.Brightness(img).enhance(max(0.01, 1.0 + lift))
        gamma = params["gamma"]
        if gamma > 0.01 and abs(gamma - 1.0) > 0.01:
            inv = 1.0 / gamma
            lut = [min(255, max(0, int(255 * ((i / 255.0) ** inv)))) for i in range(256)]
            img = img.point(lut * 3)
        return img

    def _redraw_preview(self):
        self._preview_redraw_job = None
        if not hasattr(self, "preview_canvas"):
            return
        c = self.preview_canvas
        try:
            w, h = c.winfo_width(), c.winfo_height()
        except Exception:
            return
        if w < 20 or h < 20:
            return
        self._grade_params = self._compute_grading_params()
        if getattr(self, "_preview_source", None) is not None and HAS_PIL:
            try:
                resized = self._resize_preview_to_canvas(w, h)
                if resized is not None:
                    graded = self._apply_grading_pil(resized)
                    photo = ImageTk.PhotoImage(graded)
                    c.delete("all")
                    c.create_image(0, 0, anchor="nw", image=photo)
                    self._preview_photo = photo
                    return
            except Exception as e:
                self.write_log_message(f"PREVIEW: redraw failed: {e}")
        self._redraw_preview_synthetic()

    def _pick_preview_image(self):
        if not HAS_PIL:
            self._dialog_error("Pillow Missing", "Install Pillow: pip install --user Pillow")
            return
        initial_dir = HOME
        try:
            with open(PREVIEW_DIR_FILE) as f:
                remembered = f.read().strip()
            if os.path.isdir(remembered):
                initial_dir = remembered
        except OSError:
            pass
        if initial_dir == HOME:
            steam_dir = self._find_steam_screenshots_dir()
            if steam_dir:
                initial_dir = steam_dir
        self.root.lift()
        self.root.update_idletasks()
        path = filedialog.askopenfilename(
            parent=self.root,title="Pick a screenshot to use as preview", initialdir=initial_dir, filetypes=[("Image files", "*.png *.jpg *.jpeg *.webp *.bmp"), ("All files", "*.*")])
        if path:
            self._apply_preview_path(path)

    def _find_steam_screenshots_dir(self):
        dirs = steam_screenshot_dirs()
        return dirs[0] if dirs else None

    def _apply_preview_path(self, path):
        if self._load_preview_from_path(path):
            self._set_preview_status(f"image: {os.path.basename(path)}")
            try:
                with open(PREVIEW_IMAGE_FILE, "w") as f:
                    f.write(path)
                with open(PREVIEW_DIR_FILE, "w") as f:
                    f.write(os.path.dirname(path))
            except OSError as e:
                self.write_log_message(f"PREVIEW: save path failed: {e}")
            self._schedule_preview_redraw()
        else:
            self._dialog_error("Preview Load Failed", f"Could not open:\n{path}")

    def _cycle_preview_image(self, direction=1):
        current = self._preview_current_path
        if not current:
            try:
                with open(PREVIEW_IMAGE_FILE) as f:
                    current = f.read().strip()
            except OSError:
                current = None
        if not current or not os.path.exists(current):
            self._pick_preview_image()
            return
        files = images_in(os.path.dirname(current))
        if not files:
            self._pick_preview_image()
            return
        try:
            idx = files.index(current)
        except ValueError:
            idx = 0
        self._apply_preview_path(files[(idx + direction) % len(files)])

    def _pick_steam_folder(self):
        steam_dir = self._find_steam_screenshots_dir()
        if not steam_dir:
            self._dialog_warn("Steam Screenshots", "No Steam screenshot folder found yet.\nTake a screenshot in-game with F12.")
            return
        newest = newest_file(images_in(steam_dir))
        if not newest:
            self._dialog_warn("Steam Screenshots", f"Folder is empty:\n{steam_dir}\n\nTake an F12 screenshot in-game.")
            return
        self._apply_preview_path(newest)

    def _set_preview_status(self, text):
        if hasattr(self, "preview_status_label"):
            try:
                self.preview_status_label.config(text=text)
            except Exception:
                pass

    def _redraw_preview_synthetic(self):
        self._preview_redraw_job = None
        if not hasattr(self, "preview_canvas"):
            return
        c = self.preview_canvas
        try:
            w, h = c.winfo_width(), c.winfo_height()
        except Exception:
            return
        if w < 20 or h < 20:
            return
        self._grade_params = self._compute_grading_params()

        def val(key, default):
            try:
                return self.slider_vars[key]["val"].get()
            except Exception:
                return default

        c.delete("all")
        horizon_y = h * 0.62
        steps = max(1, int(horizon_y))
        for i in range(steps):
            t = i / steps
            c.create_line(0, i, w, i, fill=self._apply_color_grading(f"#{int(8 + t * 25):02x}{int(12 + t * 18):02x}{int(28 + t * 35):02x}"))
        buildings = [(w * 0.03, horizon_y - 35, w * 0.14, horizon_y, "#1a1a2e"), (w * 0.14, horizon_y - 55, w * 0.24, horizon_y, "#0f0f1e"), (w * 0.24, horizon_y - 28, w * 0.31, horizon_y, "#1a1a2e"), (w * 0.52, horizon_y - 65, w * 0.66, horizon_y, "#0f0f1e"), (w * 0.66, horizon_y - 40, w * 0.77, horizon_y, "#1a1a2e"), (w * 0.82, horizon_y - 50, w * 0.94, horizon_y, "#0f0f1e")]
        for x1, y1, x2, y2, base_col in buildings:
            c.create_rectangle(x1, y1, x2, y2, fill=self._apply_color_grading(base_col), outline="")
        for i in range(int(horizon_y), int(h)):
            t = (i - horizon_y) / max(1, (h - horizon_y))
            c.create_line(0, i, w, i, fill=self._apply_color_grading(f"#{int(4 + t * 6):02x}{int(4 + t * 6):02x}{int(14 + t * 12):02x}"))
        lights = [(w * 0.20, horizon_y - 12, "#ff6600", 5), (w * 0.50, horizon_y - 22, "#ff00ff", 4), (w * 0.75, horizon_y - 18, "#00ccff", 5), (w * 0.35, horizon_y + 12, "#ffaa00", 2), (w * 0.65, horizon_y + 16, "#ff00aa", 2)]
        bloom_q = val("r.BloomQuality", 4)
        bloom_int, bloom_scale, bloom_thresh = bloom_q * 1.5, bloom_q * 3.0, 0.0
        for lx, ly, base_col, base_r in lights:
            r_c, g_c, b_c = int(base_col[1:3], 16), int(base_col[3:5], 16), int(base_col[5:7], 16)
            lum_light = (0.299 * r_c + 0.587 * g_c + 0.114 * b_c) / 255.0
            intensity_use = bloom_int * 0.15 if lum_light < bloom_thresh else bloom_int
            for ring in range(6):
                t = (ring + 1) / 6
                radius = base_r + (4 + bloom_scale * 1.6 + bloom_int * 1.8) * t
                alpha = (1 - t) * min(1.0, intensity_use / 18.0)
                if alpha < 0.03:
                    continue
                c.create_oval(lx - radius, ly - radius, lx + radius, ly + radius, fill="", outline=self._apply_color_grading(f"#{int(r_c * alpha):02x}{int(g_c * alpha):02x}{int(b_c * alpha):02x}"), width=2)
            c.create_oval(lx - base_r, ly - base_r, lx + base_r, ly + base_r, fill=self._apply_color_grading(base_col), outline="")
        refl_strength = max(0.0, min(1.0, val("r.SSR.Quality", 3) / 4.0))
        if refl_strength > 0.05:
            for lx, ly, base_col, base_r in lights:
                if ly > horizon_y:
                    continue
                ry = horizon_y + (horizon_y - ly) * 0.65
                r_c, g_c, b_c = int(base_col[1:3], 16), int(base_col[3:5], 16), int(base_col[5:7], 16)
                for i in range(8):
                    y = ry + i * 2
                    if y > h:
                        break
                    alpha = (1 - i / 8) * 0.30 * refl_strength
                    c.create_oval(lx - base_r - i * 2, y - 2, lx + base_r + i * 2, y + 2, fill=self._apply_color_grading(f"#{int(r_c * alpha):02x}{int(g_c * alpha):02x}{int(b_c * alpha):02x}"), outline="")
        # Preview effects are driven only by sliders that exist in CVAR_SPECS.
        # Tonemapper/color cvars intentionally remain forbidden by Safe Mode.
        motion_blur = max(0, min(4, int(round(val("r.MotionBlurQuality", 0)))))
        if motion_blur:
            for lx, ly, base_col, base_r in lights:
                if ly < horizon_y:
                    trail = 2 + motion_blur * 2
                    c.create_line(lx - base_r - trail, ly, lx + base_r + trail, ly,
                                  fill=self._apply_color_grading(base_col), width=motion_blur)
        dof_quality = max(0, min(4, int(round(val("r.DepthOfFieldQuality", 0)))))
        if dof_quality:
            for lx, ly, base_col, base_r in lights:
                radius = base_r + dof_quality * 2
                c.create_oval(lx - radius, ly - radius, lx + radius, ly + radius,
                              fill="", outline=self._apply_color_grading(base_col), width=1)
        # Shadow and view-distance sliders affect silhouette detail, not grain.
        shadow_detail = max(0, min(5, int(round(val("r.ShadowQuality", 4)))))
        distant_detail = max(0.6, min(1.5, float(val("r.ViewDistanceScale", 1.0))))
        window_count = int((1 + shadow_detail) * distant_detail * 2)
        for bx1, by1, bx2, by2, _base_col in buildings:
            usable_w = max(1.0, bx2 - bx1 - 8)
            for idx in range(window_count):
                wx = bx1 + 4 + (idx + 0.5) * usable_w / max(1, window_count)
                wy = by1 + 8 + (idx % 2) * 9
                if wy < horizon_y - 3:
                    c.create_rectangle(wx, wy, wx + 2, wy + 3,
                                       fill=self._apply_color_grading("#536078"), outline="")
        fringe = val("r.SceneColorFringeQuality", 0)
        if fringe > 0.5:
            for lx, ly, base_col, base_r in lights:
                off = int(fringe * 1.5)
                c.create_oval(lx - base_r - off, ly - base_r, lx + base_r - off, ly + base_r, fill="", outline="#ff0000", width=1)
                c.create_oval(lx - base_r + off, ly - base_r, lx + base_r + off, ly + base_r, fill="", outline="#0000ff", width=1)

    def render_diagnostics_tab(self):
        top = tk.Frame(self.tab_diagnostics, bg=THEME["panel"])
        top.pack(fill="x", padx=15, pady=10)
        tk.Label(top, text="Active Telemetry Pipeline Buffers", font=("Arial", 11, "bold"), bg=THEME["panel"], fg=THEME["fg"]).pack(side="left", anchor="w")
        tk.Button(top, text="SEND TO SUPPORT", command=self.transmit_logs_via_smtp, bg="#221133", fg=THEME["info"], font=("Arial", 9, "bold"), relief="flat", bd=0, padx=10).pack(side="right", padx=(4, 0))
        tk.Button(top, text="SAVE", command=self.save_log_to_file, bg=THEME["field"], fg=THEME["success"], font=("Arial", 9, "bold"), relief="flat", bd=0, padx=10).pack(side="right", padx=(4, 0))
        tk.Button(top, text="COPY", command=self.copy_log_to_clipboard, bg=THEME["field"], fg=THEME["info"], font=("Arial", 9, "bold"), relief="flat", bd=0, padx=10).pack(side="right", padx=(4, 0))
        wrapper = tk.Frame(self.tab_diagnostics, bg=THEME["bg"], bd=1, relief="solid")
        wrapper.pack(fill="both", expand=True, padx=15, pady=5)
        self.log_text_area = tk.Text(wrapper, bg="#020202", fg=THEME["success"], insertbackground="white", font=("Courier", 9), wrap="word", state="disabled", highlightthickness=0, bd=0)
        lsb = ttk.Scrollbar(wrapper, orient="vertical", command=self.log_text_area.yview)
        self.log_text_area.configure(yscrollcommand=lsb.set)
        self.log_text_area.pack(side="left", fill="both", expand=True, padx=5, pady=5)
        lsb.pack(side="right", fill="y")

    def _captured_log(self):
        return self.log_text_area.get("1.0", tk.END).strip()

    def copy_log_to_clipboard(self):
        text = self._captured_log()
        if not text:
            self._dialog_warn("Empty Context", "No active diagnostics recorded yet.")
            return
        self.root.clipboard_clear()
        self.root.clipboard_append(text)
        self.status_label.config(text="Log copied to clipboard", fg=THEME["info"])

    def save_log_to_file(self):
        text = self._captured_log()
        if not text:
            self._dialog_warn("Empty Context", "No active diagnostics recorded yet.")
            return
        path = os.path.join(HOME, f"caffzy_graphics_log_{datetime.now():%Y%m%d_%H%M%S}.txt")
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write(text + "\n")
        except OSError as e:
            self._dialog_error("Save Failed", str(e))
            return
        self.write_log_message(f"LOG: saved to {path}")
        self._dialog_info("Log Saved", f"Saved to:\n{path}\n\nAttach this file when contacting support: {SUPPORT_EMAIL}")

    def transmit_logs_via_smtp(self):
        captured = self._captured_log()
        if not captured:
            self._dialog_warn("Empty Context", "No active diagnostics recorded yet.")
            return
        prompt = tk.Toplevel(self.root)
        prompt.title("SMTP Relay Setup")
        prompt.geometry("420x400")
        prompt.configure(bg=THEME["panel"])
        prompt.transient(self.root)
        prompt.grab_set()
        tk.Label(prompt, text="SMTP Relay Access Gateway Required", font=("Arial", 10, "bold"), bg=THEME["panel"], fg=THEME["accent"]).pack(pady=10)
        tk.Label(prompt, text="465 = SSL, 587 = STARTTLS. No relay? Close this and use COPY or SAVE instead.", font=("Arial", 8), bg=THEME["panel"], fg=THEME["fg_dim"], wraplength=380).pack(padx=20)
        entries = {}
        for label, default, mask in [("Your Email Address:", "caffzy@example.com", ""), ("SMTP Relay Host:", "localhost", ""), ("SMTP Port:", "25", ""), ("SMTP Username (optional):", "", ""), ("SMTP Password (optional):", "", "*")]:
            tk.Label(prompt, text=label, bg=THEME["panel"], fg=THEME["fg"]).pack(anchor="w", padx=20)
            e = tk.Entry(prompt, bg=THEME["field"], fg=THEME["fg"], insertbackground="white", bd=0, highlightthickness=1, show=mask)
            e.insert(0, default)
            e.pack(fill="x", padx=20, pady=2)
            entries[label] = e

        def worker(sender, host, port, user, password, result_q):
            try:
                msg = MIMEMultipart()
                msg["From"] = sender
                msg["To"] = SUPPORT_EMAIL
                msg["Subject"] = f"Caffzy Graphics Log - {datetime.now():%Y-%m-%d %H:%M:%S}"
                msg.attach(MIMEText(f"Diagnostic dump:\n\n{captured}", "plain"))
                ctx = ssl.create_default_context()
                if port == 465:
                    mailer = smtplib.SMTP_SSL(host, port, timeout=15, context=ctx)
                else:
                    mailer = smtplib.SMTP(host, port, timeout=15)
                with mailer:
                    if port == 587:
                        mailer.starttls(context=ctx)
                    if user:
                        mailer.login(user, password)
                    mailer.send_message(msg)
                result_q.put(("ok", ""))
            except Exception as err:
                result_q.put(("err", str(err)))

        def fire():
            sender = entries["Your Email Address:"].get().strip()
            host = entries["SMTP Relay Host:"].get().strip()
            port_s = entries["SMTP Port:"].get().strip()
            user = entries["SMTP Username (optional):"].get().strip()
            password = entries["SMTP Password (optional):"].get()
            if not (sender and host and port_s.isdigit()):
                self._dialog_warn("Missing Details", "Enter your email, a relay host, and a numeric port.")
                return
            port = int(port_s)
            if not 1 <= port <= 65535:
                self._dialog_warn("Invalid SMTP Port", "The SMTP port must be between 1 and 65535.")
                return
            prompt.destroy()
            self.write_log_message(f"SMTP PIPELINE: Initializing to {SUPPORT_EMAIL} via {host}:{port_s}...")
            self.status_label.config(text="Sending log to support...", fg=THEME["info"])
            result_q = queue.Queue()
            # Password remains only in this worker's arguments/closure; it is
            # never copied into self.settings or written to ~/.nte_settings.json.
            threading.Thread(target=worker, args=(sender, host, port, user, password, result_q), daemon=True).start()

            def poll():
                try:
                    status, detail = result_q.get_nowait()
                except queue.Empty:
                    self.root.after(150, poll)
                    return
                if status == "ok":
                    self.write_log_message("SMTP PIPELINE: Transmission successful.")
                    self.status_label.config(text="Log sent to support", fg=THEME["success"])
                    self._dialog_info("Transmission Success", f"Diagnostic package sent to {SUPPORT_EMAIL}")
                else:
                    self.write_log_message(f"SMTP TRANSMISSION FAULT: {detail}")
                    self.status_label.config(text="SMTP send failed", fg="red")
                    self._dialog_error("SMTP Pipeline Error", f"{detail}\n\nTip: use COPY or SAVE and send the log manually.")

            self.root.after(150, poll)

        tk.Button(prompt, text="EXECUTE NETWORK TRANSMISSION", command=fire, bg=THEME["accent"], fg="white", relief="flat").pack(pady=15)

    # ───────────── Display & Color Hardware tab (external, opt-in) ─────────────
    def _display_settings_snapshot(self):
        v = getattr(self, "display_vars", None)
        if not v:
            return {}
        selected_monitor = _pick_monitor(
            getattr(self, "ddc_monitors", []),
            getattr(self, "ddc_selected_key", ""),
            getattr(self, "ddc_selected_num", None),
        )
        return {
            "display_with_injection": bool(v["with_injection"].get()),
            "display_inc_contrast": bool(v["inc_contrast"].get()),
            "display_inc_preset": bool(v["inc_preset"].get()),
            "display_inc_icc": bool(v["inc_icc"].get()),
            "display_contrast": int(round(v["contrast"].get())),
            "display_preset": v["preset"].get(),
            "display_icc_path": v["icc_path"].get().strip(),
            "display_monitor": selected_monitor.get("key", "") if selected_monitor else getattr(self, "ddc_selected_key", ""),
            "display_index": selected_monitor.get("num") if selected_monitor else getattr(self, "ddc_selected_num", None),
            "display_kde_output": self._resolve_kde_output_name(),
            "display_kelvin": int(self.kelvin_var.get()) if hasattr(self, "kelvin_var") else 6500,
            "display_auto_apply_profile": bool(self.display_auto_profile_var.get()) if hasattr(self, "display_auto_profile_var") else bool(self.settings.get("display_auto_apply_profile", True)),
        }

    def _post(self, fn, *args):
        """Marshal a UI/log update from a worker thread back onto the Tk thread."""
        try:
            self.root.after(0, lambda: fn(*args))
        except (RuntimeError, tk.TclError):
            pass

    def _set_label(self, label, text, level="info"):
        color = {"ok": THEME["success"], "warn": THEME["warn"], "err": THEME["danger"], "info": THEME["info"]}.get(level, THEME["info"])
        try:
            label.config(text=text, fg=color)
        except tk.TclError:
            pass

    def _display_frame(self, parent, title):
        frame = tk.LabelFrame(parent, text=title, font=("Arial", 9, "bold"), bg=THEME["panel"], fg=THEME["accent"], bd=1, labelanchor="nw")
        frame.pack(fill="x", padx=10, pady=(0, 10))
        return frame

    def _display_note(self, parent, text, fg=None, size=8):
        label = tk.Label(parent, text=text, font=("Arial", size), bg=THEME["panel"], fg=fg or THEME["fg_dim"], wraplength=520, justify="left")
        label.pack(anchor="w", padx=10, pady=(6, 2))
        return label

    def _display_btn(self, parent, text, command, fg=None):
        btn = tk.Button(parent, text=text, command=command, bg=THEME["field"], fg=fg or THEME["info"], font=("Arial", 8, "bold"), relief="flat", bd=0, padx=8, pady=3, activebackground=THEME["accent"], activeforeground="white", disabledforeground="#555555")
        hardware_only = str(text).strip().upper() in {
            "DETECT", "PROBE", "CAPS",
            "APPLY CONTRAST", "REVERT CONTRAST",
            "APPLY PRESET", "REVERT PRESET",
            "REFRESH OUTPUTS", "APPLY ICC", "REVERT ICC",
        }
        btn._nte_hardware_only = hardware_only
        if os.name == "nt" and hardware_only:
            btn.config(state="disabled")
        self._display_buttons.append(btn)
        return btn

    def _display_combo(self, parent, var, width=44):
        combo = ttk.Combobox(parent, textvariable=var, state="readonly", width=width, style="Caffzy.TCombobox")
        for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            combo.bind(seq, lambda e: "break")
        return combo

    def _display_check(self, parent, text, var):
        return tk.Checkbutton(parent, text=text, variable=var, bg=THEME["panel"], fg=THEME["fg_dim"], selectcolor=THEME["field"], activebackground=THEME["panel"], activeforeground=THEME["accent"], font=("Arial", 9), anchor="w", justify="left")

    def _set_display_busy(self, busy):
        self._display_busy = bool(busy)
        for btn in getattr(self, "_display_buttons", []):
            try:
                unavailable = os.name == "nt" and getattr(btn, "_nte_hardware_only", False)
                state = "disabled" if self._display_busy or unavailable else "normal"
                btn.config(state=state)
            except tk.TclError:
                pass

    def _run_display_task(self, work_fn, done_fn):
        if getattr(self, "_display_busy", False):
            self.write_log_message("DISPLAY: another hardware/compositor check is still running")
            return
        self._set_display_busy(True)

        def _worker():
            try:
                res = work_fn()
            except Exception as exc:
                res = {"status": f"unexpected error: {exc}", "level": "err", "log": [f"DISPLAY ERROR: {exc}"]}
            self._post(self._finish_display_task, res, done_fn)

        threading.Thread(target=_worker, daemon=True).start()

    def _finish_display_task(self, res, done_fn=None):
        self._set_display_busy(False)
        for line in res.get("log", []):
            self.write_log_message(line)
        if res.get("status"):
            self._set_label(self.display_status_label, res["status"], res.get("level", "info"))
        if done_fn:
            done_fn(res)

    def _active_ddc_selection(self):
        mon = _pick_monitor(getattr(self, "ddc_monitors", []), self.ddc_selected_key, getattr(self, "ddc_selected_num", None))
        return mon["sel"] if mon else None

    def _active_ddc_key(self):
        mon = _pick_monitor(getattr(self, "ddc_monitors", []), self.ddc_selected_key, getattr(self, "ddc_selected_num", None))
        return mon["key"] if mon else (self.ddc_selected_key or None)

    def _populate_preset_combo(self, supported_map=None):
        items = []
        source_map = supported_map if supported_map else DDC_PRESET_NAMES
        for code in sorted(source_map):
            items.append(preset_label(code, source_map[code]))
        if not items:
            items = [preset_label(c, n) for c, n in sorted(DDC_PRESET_NAMES.items())]
        self.ddc_preset_combo["values"] = items
        cur_val = self.display_vars["preset"].get()
        if cur_val not in items:
            default_item = preset_label(0x05, DDC_PRESET_NAMES.get(0x05))
            self.display_vars["preset"].set(default_item if default_item in items else items[0])

    def _on_ddc_combo_selected(self, *_):
        chosen = self.ddc_combo_var.get()
        for m in self.ddc_monitors:
            if m["label"] == chosen:
                self.ddc_selected_key = m["key"]
                self.ddc_selected_num = m.get("num")
                self._save_settings()
                break

    def _on_kde_combo_selected(self, *_):
        chosen = self.kde_combo_var.get()
        for o in self.kde_outputs:
            desc = f"{o['name']} ({'ICC ready' if o['icc_capable'] else 'ICC unsupported'})"
            if desc == chosen or o["name"] == chosen:
                self.kde_selected_output = o["name"]
                self._save_settings()
                break

    def trigger_ddc_detect(self):
        self._set_label(self.display_status_label, "Detecting DDC/CI monitors...", "info")

        def _done(res):
            mons = res.get("monitors", [])
            self.ddc_monitors = mons
            usable = [m for m in mons if m["valid"] and m["sel"]]
            labels = [m["label"] for m in usable]
            self.ddc_combo["values"] = labels
            if usable:
                picked = _pick_monitor(usable, self.ddc_selected_key, getattr(self, "ddc_selected_num", None)) or usable[0]
                self.ddc_selected_key = picked["key"]
                self.ddc_selected_num = picked.get("num")
                self.ddc_combo_var.set(picked["label"])
                self._save_settings()
            else:
                self.ddc_combo_var.set("")

        self._run_display_task(display_detect_work, _done)

    def trigger_ddc_probe(self, with_caps=False):
        sel = self._active_ddc_selection()
        if not sel:
            self._set_label(self.display_status_label, "No DDC/CI monitor selected - press DETECT first", "warn")
            return
        self._set_label(self.display_status_label, "Probing VCP contrast & color preset...", "info")

        def _done(res):
            probe = res.get("probe") or {}
            c_info = probe.get("contrast")
            if c_info and c_info[1] > 0:
                cmax = c_info[1]
                cur_val = int(round(self.display_vars["contrast"].get()))
                lo = max(-(-cmax * CONTRAST_MIN_PCT // 100), 0)
                self.contrast_scale.config(from_=lo, to=cmax)
                if cur_val < lo or cur_val > cmax:
                    self.display_vars["contrast"].set(max(lo, min(cmax, c_info[0])))
            sup = probe.get("supported") or {}
            self._populate_preset_combo(sup if sup else None)

        self._run_display_task(lambda: display_probe_work(sel, with_caps), _done)

    def trigger_ddc_apply_contrast(self):
        val = int(round(self.display_vars["contrast"].get()))
        key = self._active_ddc_key()
        if not key:
            self._set_label(self.display_status_label, "No DDC/CI monitor selected - press DETECT first", "warn")
            return
        self._set_label(self.display_status_label, f"Setting monitor contrast -> {val}...", "info")
        self._run_display_task(
            lambda: display_apply_work({"monitor": key, "display_index": self.ddc_selected_num, "contrast": val, "preset": None, "icc": None}),
            lambda _r: self._save_settings(),
        )

    def trigger_ddc_apply_preset(self):
        code = parse_preset_label(self.display_vars["preset"].get())
        if code is None:
            self._set_label(self.display_status_label, "Pick a valid color preset first", "warn")
            return
        key = self._active_ddc_key()
        self._set_label(self.display_status_label, f"Setting monitor color preset 0x{code:02x}...", "info")
        self._run_display_task(
            lambda: display_apply_work({"monitor": key, "display_index": self.ddc_selected_num, "contrast": None, "preset": code, "icc": None}),
            lambda _r: self._save_settings(),
        )

    def trigger_display_revert(self, kinds):
        self._set_label(self.display_status_label, f"Reverting {', '.join(sorted(kinds))} baseline...", "info")
        self._run_display_task(lambda: display_revert_work(set(kinds)), None)

    def reset_all_display_settings(self):
        if not self._dialog_yesno(
            "Reset All Display & Color",
            "Restore recorded monitor contrast, color preset, ICC profile and screen-temperature baselines? "
            "The app will also reset its display controls to neutral defaults. Continue?"
        ):
            return
        pending_temp = getattr(self, "_display_temp_after_id", None)
        if pending_temp is not None:
            try:
                self.root.after_cancel(pending_temp)
            except tk.TclError:
                pass
            self._display_temp_after_id = None
        self.display_vars["contrast"].set(50)
        self.display_vars["preset"].set(preset_label(0x05, DDC_PRESET_NAMES.get(0x05)))
        self.display_vars["icc_path"].set("")
        self.kelvin_var.set(6500)
        self.display_temp_label_var.set("Monitor Color Temperature (DDC/CI): 6500K")
        self.display_temp_swatch.configure(bg=self._kelvin_to_rgb_hex(6500))
        for key in ("inc_contrast", "inc_preset", "inc_icc", "with_injection"):
            self.display_vars[key].set(False)
        if hasattr(self, "display_auto_profile_var"):
            self.display_auto_profile_var.set(True)
        self._save_settings()
        self._set_label(self.display_status_label, "Restoring all saved display/color baselines...", "info")
        self._run_display_task(
            lambda: display_revert_work({"contrast", "preset", "icc", "temp"}),
            lambda _res: self._save_settings(),
        )

    def trigger_kde_refresh(self):
        if os.name == "nt":
            self._set_label(
                self.display_status_label,
                "KDE ICC output controls are not available on Windows yet.",
                "warn",
            )
            return
        self._set_label(self.display_status_label, "Querying KDE Plasma outputs via kscreen-doctor...", "info")

        def _work():
            outs, problem = kscreen_list()
            if problem:
                return {"outputs": [], "status": problem, "level": "err", "log": [f"DISPLAY/KDE: {problem}"]}
            summary = ", ".join(f"{o['name']} ({'ICC' if o['icc_capable'] else 'no ICC'})" for o in outs)
            return {"outputs": outs, "status": f"KDE outputs: {summary}", "level": "ok", "log": [f"DISPLAY/KDE: {summary}"]}

        def _done(res):
            outs = res.get("outputs", [])
            self.kde_outputs = outs
            choices = [f"{o['name']} ({'ICC ready' if o['icc_capable'] else 'ICC unsupported'})" for o in outs]
            self.kde_combo["values"] = choices
            if outs:
                picked = next((o for o in outs if o["name"] == self.kde_selected_output), outs[0])
                self.kde_selected_output = picked["name"]
                self.kde_combo_var.set(f"{picked['name']} ({'ICC ready' if picked['icc_capable'] else 'ICC unsupported'})")
                self._save_settings()
            else:
                self.kde_combo_var.set("")

        self._run_display_task(_work, _done)

    def _pick_icc_file(self):
        existing = self.display_vars["icc_path"].get().strip()
        default_dir = "/usr/share/color/icc/colord" if os.path.isdir("/usr/share/color/icc/colord") else str(HOME)
        cur_dir = existing or default_dir
        if os.path.isfile(cur_dir):
            cur_dir = os.path.dirname(cur_dir)
        if not os.path.isdir(cur_dir):
            cur_dir = default_dir
        dlg = tk.Toplevel(self.root)
        dlg.withdraw()
        dlg.title("Select an ICC / ICM color profile")
        dlg.configure(bg="#18181b")
        dlg.geometry("620x400")
        dir_var = tk.StringVar(value=cur_dir)
        path_var = tk.StringVar(value=existing or "/usr/share/color/icc/colord/sRGB.icc")
        tk.Label(dlg, text="Folder:", bg="#18181b", fg="#f4f4f5", font=("Arial", 9)).pack(anchor="w", padx=12, pady=(10, 2))
        dir_entry = tk.Entry(dlg, textvariable=dir_var, bg="#27272a", fg="#ffffff", insertbackground="#ffffff")
        dir_entry.pack(fill="x", padx=12)
        listbox = tk.Listbox(dlg, bg="#27272a", fg="#ffffff", selectbackground="#d946ef", selectforeground="#ffffff", font=("Arial", 9))
        listbox.pack(fill="both", expand=True, padx=12, pady=8)
        def populate(target_dir):
            d = str(target_dir).strip()
            if not os.path.isdir(d):
                d = default_dir
            dir_var.set(d)
            listbox.delete(0, tk.END)
            parent = os.path.dirname(d)
            if parent and parent != d:
                listbox.insert(tk.END, "../")
            try:
                names = sorted(os.listdir(d), key=lambda x: (not os.path.isdir(os.path.join(d, x)), x.lower()))
            except Exception:
                names = []
            for name in names:
                full = os.path.join(d, name)
                if os.path.isdir(full):
                    listbox.insert(tk.END, name + "/")
                elif name.lower().endswith((".icc", ".icm")):
                    listbox.insert(tk.END, name)
        def on_double(_event=None):
            sel = listbox.curselection()
            if not sel:
                return
            item = listbox.get(sel[0])
            d = dir_var.get()
            if item == "../":
                populate(os.path.dirname(d))
            elif item.endswith("/"):
                populate(os.path.join(d, item[:-1]))
            else:
                path_var.set(os.path.join(d, item))
        def on_single(_event=None):
            sel = listbox.curselection()
            if not sel:
                return
            item = listbox.get(sel[0])
            d = dir_var.get()
            if not item.endswith("/") and item != "../":
                path_var.set(os.path.join(d, item))
        def confirm():
            chosen = path_var.get().strip()
            if chosen:
                self.display_vars["icc_path"].set(chosen)
                self._save_settings()
            dlg.destroy()
        listbox.bind("<<ListboxSelect>>", on_single)
        listbox.bind("<Double-Button-1>", on_double)
        dir_entry.bind("<Return>", lambda _e: populate(dir_var.get()))
        tk.Label(dlg, text="Selected Profile Path:", bg="#18181b", fg="#f4f4f5", font=("Arial", 9)).pack(anchor="w", padx=12)
        tk.Entry(dlg, textvariable=path_var, bg="#27272a", fg="#ffffff", insertbackground="#ffffff").pack(fill="x", padx=12, pady=(2, 8))
        quick = tk.Frame(dlg, bg="#18181b")
        quick.pack(fill="x", padx=12, pady=(0, 6))
        tk.Button(quick, text="sRGB.icc", command=lambda: path_var.set("/usr/share/color/icc/colord/sRGB.icc")).pack(side="left", padx=(0, 6))
        tk.Button(quick, text="Rec709.icc", command=lambda: path_var.set("/usr/share/color/icc/colord/Rec709.icc")).pack(side="left", padx=(0, 6))
        tk.Button(quick, text="AdobeRGB1998.icc", command=lambda: path_var.set("/usr/share/color/icc/colord/AdobeRGB1998.icc")).pack(side="left")
        btns = tk.Frame(dlg, bg="#18181b")
        btns.pack(fill="x", padx=12, pady=(0, 12))
        tk.Button(btns, text="Cancel", command=dlg.destroy).pack(side="right", padx=(6, 0))
        tk.Button(btns, text="Use Profile", command=confirm).pack(side="right")
        populate(cur_dir)
        try:
            dlg.transient(self.root)
        except Exception:
            pass
        dlg.update_idletasks()
        dlg.deiconify()
        try:
            dlg.attributes("-topmost", True)
            dlg.lift()
            dlg.focus_force()
        except Exception:
            pass
        def _finish_stacking():
            try:
                if dlg.winfo_exists() and dlg.winfo_viewable():
                    dlg.lift()
                    dlg.grab_set()
                    dlg.after(150, lambda: dlg.attributes("-topmost", False) if dlg.winfo_exists() else None)
            except Exception:
                pass
        dlg.after(60, _finish_stacking)
    def trigger_kde_apply_icc(self):
        path = self.display_vars["icc_path"].get().strip()
        if not path:
            self._set_label(self.display_status_label, "Choose an .icc or .icm profile file first", "warn")
            return
        out_name = self._resolve_kde_output_name() or None
        self._set_label(self.display_status_label, f"Applying ICC profile to {out_name or 'output'}...", "info")
        self._run_display_task(
            lambda: display_apply_work({"monitor": None, "contrast": None, "preset": None, "icc": {"output": out_name, "path": path}}),
            None,
        )

    def _build_display_plan_from_toggles(self):
        v = self.display_vars
        if not v["with_injection"].get():
            return None
        contrast = int(round(v["contrast"].get())) if v["inc_contrast"].get() else None
        preset = parse_preset_label(v["preset"].get()) if v["inc_preset"].get() else None
        icc_path = v["icc_path"].get().strip() if v["inc_icc"].get() else ""
        icc = {"output": self._resolve_kde_output_name() or None, "path": icc_path} if icc_path else None
        if contrast is None and preset is None and icc is None:
            return None
        return {"monitor": self._active_ddc_key(), "display_index": getattr(self, "ddc_selected_num", None), "contrast": contrast, "preset": preset, "icc": icc}

    def choose_inject_operating_profile(self):
        profiles = list(self.factory_presets.keys()) + [k for k in self.custom_presets.keys() if k not in self.factory_presets]
        if not profiles:
            return
        win = tk.Toplevel(self.root)
        win.title("Choose Operating Profile for Inject / Launch")
        win.configure(bg=THEME["panel"])
        win.geometry("380x420")
        win.transient(self.root)
        win.grab_set()
        current = str(self.settings.get("inject_operating_profile") or self.selected_profile.get())
        choice_var = tk.StringVar(value=current if current in profiles else profiles[0])
        tk.Label(win, text="Select Operating Profile on Inject / Launch:", bg=THEME["panel"], fg=THEME["fg"], font=("Arial", 10, "bold")).pack(anchor="w", padx=12, pady=(12, 6))
        lb = tk.Listbox(win, bg=THEME["field"], fg=THEME["fg"], selectbackground=THEME["accent"], height=12, font=("Arial", 10))
        for idx, prof in enumerate(profiles):
            lb.insert(tk.END, prof)
            if prof == choice_var.get():
                lb.selection_set(idx)
                lb.activate(idx)
        lb.pack(fill="both", expand=True, padx=12, pady=4)
        def _confirm():
            sel = lb.curselection()
            picked = lb.get(sel[0]) if sel else choice_var.get()
            self.settings["inject_operating_profile"] = picked
            self._save_settings()
            if hasattr(self, "inject_profile_btn_var"):
                self.inject_profile_btn_var.set(f"INJECT PROFILE: {picked}")
            self._refresh_inject_profile_btn()
            self.write_log_message(f"DISPLAY/PROFILE: Set inject/launch operating profile to '{picked}'")
            win.destroy()
        btns = tk.Frame(win, bg=THEME["panel"])
        btns.pack(fill="x", padx=12, pady=10)
        tk.Button(btns, text="SET PROFILE", command=_confirm, bg=THEME["success"], fg="#000000", relief="flat", padx=12, pady=4).pack(side="left", padx=(0, 8))
        tk.Button(btns, text="CANCEL", command=win.destroy, bg=THEME["field"], fg=THEME["fg"], relief="flat", padx=12, pady=4).pack(side="left")
    def _apply_chosen_inject_profile(self):
        picked = self.settings.get("inject_operating_profile")
        if picked in self.factory_presets or picked in self.custom_presets:
            if picked != self.selected_profile.get():
                self.apply_preset_selection(picked)
            else:
                self._apply_profile_display_entry(picked)

    def _write_profile_display_bundle(self, target_prof):
        prof = str(target_prof or "").strip()
        if not prof:
            return
        snap = self._capture_display_profile() or {}
        p_disp = self.settings.get("profile_displays")
        if not isinstance(p_disp, dict):
            p_disp = {}
            self.settings["profile_displays"] = p_disp
        p_disp[prof] = dict(snap)
        self.settings["profile_displays"] = p_disp
        try:
            save_settings_file(self.settings)
        except OSError as e:
            self.write_log_message(f"ERROR: Could not write settings.json: {e}")
            return
        self.write_log_message(f"DISPLAY/PROFILE: Bound display & color bundle to operating profile '{prof}'")
    def _open_profile_display_picker(self, dialog_title, action_label):
        profiles = list(self.factory_presets.keys()) + [k for k in self.custom_presets.keys() if k not in self.factory_presets]
        cur = str(self.selected_profile.get() or "").strip()
        if cur and cur not in profiles:
            profiles.insert(0, cur)
        if not profiles:
            self.write_log_message("DISPLAY/PROFILE: No operating profiles found.")
            return
        win = tk.Toplevel(self.root)
        win.title(dialog_title)
        win.configure(bg=THEME["panel"])
        win.geometry("380x400")
        win.transient(self.root)
        win.lift()
        try:
            win.focus_force()
        except Exception:
            pass
        tk.Label(win, text="Select operating profile:", bg=THEME["panel"], fg=THEME["fg"], font=("Arial", 10, "bold")).pack(anchor="w", padx=12, pady=(12, 6))
        lb = tk.Listbox(win, bg=THEME["field"], fg=THEME["fg"], selectbackground=THEME["accent"], height=12, font=("Arial", 10), exportselection=False)
        default_idx = 0
        for i, prof in enumerate(profiles):
            lb.insert(tk.END, prof)
            if prof == cur:
                default_idx = i
        lb.selection_set(default_idx)
        lb.activate(default_idx)
        lb.pack(fill="both", expand=True, padx=12, pady=4)
        def _commit():
            sel = lb.curselection()
            chosen = lb.get(sel[0]) if sel else (cur or profiles[0])
            self._write_profile_display_bundle(chosen)
            win.destroy()
        btns = tk.Frame(win, bg=THEME["panel"])
        btns.pack(fill="x", padx=12, pady=10)
        tk.Button(btns, text=action_label, command=_commit, bg=THEME["success"], fg="#000000", relief="flat", padx=12, pady=4).pack(side="left", padx=(0, 8))
        tk.Button(btns, text="CANCEL", command=win.destroy, bg=THEME["field"], fg=THEME["fg"], relief="flat", padx=12, pady=4).pack(side="left")
    def save_display_to_operating_profile(self):
        self._open_profile_display_picker("Save Display & Color to Operating Profile", "SAVE TO PROFILE")
    def set_display_to_operating_profile(self):
        self._open_profile_display_picker("Set Display & Color to Operating Profile", "SET TO PROFILE")

    def _apply_profile_display_entry(self, prof_name=None):
        prof = str(prof_name or self.selected_profile.get() or "")
        p_disp = self.settings.get("profile_displays") if isinstance(self.settings, dict) else None
        defaults = DISPLAY_PROFILE_PRESETS.get(
            prof, {"contrast": 50, "preset": "6500 K (0x05)", "kelvin": 6500}
        )
        saved = p_disp.get(prof) if isinstance(p_disp, dict) else None
        profile_data = {**defaults, **(saved if isinstance(saved, dict) else {})}
        self._restore_display_profile(profile_data)
        if os.name == "nt":
            return
        auto_var = getattr(self, "display_auto_profile_var", None)
        auto_apply = bool(auto_var.get()) if auto_var is not None else bool(
            self.settings.get("display_auto_apply_profile", True)
        )
        # A profile selection updates the UI immediately. Physical monitor changes
        # require a DDC/KDE target and a confirmation each time.
        if not auto_apply:
            return
        has_ddc = bool(self._active_ddc_key())
        icc_path = str(profile_data.get("icc_path") or "").strip()
        has_icc = bool(icc_path and os.path.isfile(icc_path) and self._resolve_kde_output_name())
        if not has_ddc and not has_icc:
            return
        if not self._dialog_yesno(
            "Apply Profile Display Preset",
            f"Apply the display/color preset for '{prof}' to the selected monitor/output now? "
            "The current hardware values will be saved as a revert baseline."
        ):
            return
        contrast = int(profile_data.get("contrast", 50)) if has_ddc else None
        preset = parse_preset_label(str(profile_data.get("preset", ""))) if has_ddc else None
        icc = {"output": self._resolve_kde_output_name() or None, "path": icc_path} if has_icc else None
        plan = {
            "monitor": self._active_ddc_key() if has_ddc else None,
            "display_index": getattr(self, "ddc_selected_num", None),
            "contrast": contrast,
            "preset": preset,
            "icc": icc,
        }
        kelvin = int(profile_data.get("kelvin", 6500))
        def _done(_res):
            if has_ddc and hasattr(self, "kelvin_var"):
                self.kelvin_var.set(kelvin)
                self._apply_standalone_screen_temp(kelvin)
            self._save_settings()
        self._run_display_task(lambda: display_apply_work(plan), _done)

    def _maybe_run_display_on_inject(self):
        if os.name == "nt":
            return
        auto_var = getattr(self, "display_auto_profile_var", None)
        if auto_var is not None and auto_var.get():
            return
        plan = self._build_display_plan_from_toggles()
        if not plan:
            return
        self.write_log_message("DISPLAY: applying selected opt-in display/color bundle alongside injection...")
        self._run_display_task(lambda: display_apply_work(plan), None)

    def _maybe_run_display_on_purge(self):
        if os.name == "nt":
            return
        # Purge is the natural rollback point for any hardware adjustments
        # this application has recorded, regardless of the current UI toggles.
        kinds = {"contrast", "preset", "icc", "temp"}
        self.write_log_message("DISPLAY: restoring all recorded monitor/compositor baselines on purge")
        self._run_display_task(lambda: display_revert_work(kinds), None)

    def render_display_tab(self):
        s = self.settings
        self.display_vars = {
            "with_injection": tk.BooleanVar(value=bool(s.get("display_with_injection", False))),
            "inc_contrast": tk.BooleanVar(value=bool(s.get("display_inc_contrast", False))),
            "inc_preset": tk.BooleanVar(value=bool(s.get("display_inc_preset", False))),
            "inc_icc": tk.BooleanVar(value=bool(s.get("display_inc_icc", False))),
            "contrast": tk.DoubleVar(value=float(s.get("display_contrast", 50) or 50)),
            "preset": tk.StringVar(value=str(s.get("display_preset", "") or "")),
            "icc_path": tk.StringVar(value=str(s.get("display_icc_path", "") or "")),
        }
        self.ddc_selected_key = str(s.get("display_monitor", "") or "")
        saved_index = s.get("display_index")
        try:
            self.ddc_selected_num = int(saved_index) if saved_index is not None else None
        except (TypeError, ValueError):
            self.ddc_selected_num = None
        self.kde_selected_output = str(s.get("display_kde_output", "") or "")
        self.ddc_monitors = []
        self.kde_outputs = []
        self._display_busy = False
        self._display_buttons = []
        self.ddc_combo_var = tk.StringVar()
        self.kde_combo_var = tk.StringVar()
        for key in ("with_injection", "inc_contrast", "inc_preset", "inc_icc", "preset", "icc_path"):
            self.display_vars[key].trace_add("write", lambda *_: self._save_settings())
        if hasattr(self, "display_auto_profile_var"):
            self.display_auto_profile_var.trace_add("write", lambda *_: self._save_settings())

        st = self.style
        st.configure("Caffzy.TCombobox", fieldbackground=THEME["field"], background=THEME["field"], foreground=THEME["fg"], arrowcolor=THEME["accent"], bordercolor=THEME["border"], lightcolor=THEME["field"], darkcolor=THEME["field"], selectbackground=THEME["field"], selectforeground=THEME["fg"])
        st.map("Caffzy.TCombobox", fieldbackground=[("readonly", THEME["field"])], foreground=[("readonly", THEME["fg"])], selectbackground=[("readonly", THEME["field"])], selectforeground=[("readonly", THEME["fg"])])
        self.root.option_add("*TCombobox*Listbox.background", THEME["field"])
        self.root.option_add("*TCombobox*Listbox.foreground", THEME["fg"])
        self.root.option_add("*TCombobox*Listbox.selectBackground", THEME["accent"])
        self.root.option_add("*TCombobox*Listbox.selectForeground", "white")

        outer = tk.Frame(self.tab_display, bg=THEME["panel"])
        outer.pack(fill="both", expand=True, padx=10, pady=10)
        page = self._make_scrollable(outer)

        tk.Label(page, text="Display & Color Hardware", font=("Arial", 12, "bold"), bg=THEME["panel"], fg=THEME["fg"]).pack(anchor="w", padx=10, pady=(4, 0))
        self._display_note(page, "External monitor and compositor adjustments only. Nothing here touches Scalability.ini, Engine.ini or GameUserSettings.ini, and nothing runs until you press a button or switch on the inject/purge toggle at the bottom.")
        if os.name == "nt":
            self._display_note(
                page,
                "Windows: DDC/CI and KDE ICC hardware controls are disabled. "
                "Profile display settings and ICC file selection remain "
                "available; native Windows display support is not implemented yet.",
                fg=THEME["warn"],
            )
        self.display_status_label = self._display_note(page, "Ready: monitor and compositor changes are opt-in and reversible.", fg=THEME["info"], size=8)
        display_top_actions = tk.Frame(page, bg=THEME["panel"])
        display_top_actions.pack(fill="x", padx=10, pady=(4, 8))
        self.display_auto_profile_var = tk.BooleanVar(value=bool(s.get("display_auto_apply_profile", True)))
        self.display_auto_profile_var.trace_add("write", lambda *_: self._save_settings())
        self._display_check(display_top_actions, "Auto-apply the selected profile's display preset (asks before changing hardware)",
                            self.display_auto_profile_var).pack(side="left", padx=(0, 8))
        self._display_btn(display_top_actions, "RESET ALL DISPLAY", self.reset_all_display_settings, THEME["warn"]).pack(side="right")

        # ── 1. Monitor DDC/CI (Contrast & Color Preset) ───────────────────────
        ddc_box = self._display_frame(page, " Monitor Hardware (DDC/CI: Contrast & Color Preset) ")
        self._display_note(ddc_box, "Talks directly to external monitors over I2C (VCP 0x12 contrast, VCP 0x14 color preset). Contrast is clamped to at least 25% so the screen never blacks out.")

        mon_row = tk.Frame(ddc_box, bg=THEME["panel"])
        mon_row.pack(fill="x", padx=10, pady=4)
        self.ddc_combo = self._display_combo(mon_row, self.ddc_combo_var, width=38)
        self.ddc_combo.pack(side="left", fill="x", expand=True, padx=(0, 6))
        self.ddc_combo.bind("<<ComboboxSelected>>", self._on_ddc_combo_selected)
        self._display_btn(mon_row, "DETECT", self.trigger_ddc_detect, THEME["info"]).pack(side="left", padx=2)
        self._display_btn(mon_row, "PROBE", lambda: self.trigger_ddc_probe(False), THEME["fg"]).pack(side="left", padx=2)
        self._display_btn(mon_row, "CAPS", lambda: self.trigger_ddc_probe(True), THEME["fg_dim"]).pack(side="left", padx=2)

        c_lbl_var = tk.StringVar()
        tk.Label(ddc_box, textvariable=c_lbl_var, font=("Arial", 9), bg=THEME["panel"], fg=THEME["fg"]).pack(anchor="w", padx=10, pady=(6, 0))


        if not hasattr(self, "kelvin_var"):
            self.kelvin_var = tk.IntVar(value=int(s.get("display_kelvin", 6500) or 6500))
        self.display_temp_label_var = tk.StringVar(value="Monitor Color Temperature (DDC/CI): 6500K")
        _dt_box = tk.LabelFrame(page, text=" Monitor Color Temperature (DDC/CI) ", bg=THEME["panel"], fg=THEME["accent"], font=("Arial", 9, "bold"), bd=1, relief="groove")
        _dt_box.pack(fill="x", padx=10, pady=(8, 6))
        _dt_top = tk.Frame(_dt_box, bg=THEME["panel"])
        _dt_top.pack(fill="x", padx=8, pady=(4, 2))
        tk.Label(_dt_top, textvariable=self.display_temp_label_var, font=("Arial", 9, "bold"), bg=THEME["panel"], fg=THEME["fg"]).pack(side="left")
        self.display_temp_swatch = tk.Label(_dt_top, text="  TEMP  ", font=("Arial", 8, "bold"), bg="#fff9f3", fg="#111111", padx=8, pady=1)
        self.display_temp_swatch.pack(side="right")
        self.display_temp_scale = tk.Scale(_dt_box, from_=MIN_COLOR_TEMP_K, to=MAX_COLOR_TEMP_K, resolution=100, orient="horizontal", variable=self.kelvin_var, command=lambda v: self._apply_custom_screen_temp(v), bg=THEME["field"], fg=THEME["accent"], troughcolor=THEME["trough"], highlightthickness=0, bd=0, showvalue=0)
        self.display_temp_scale.pack(fill="x", padx=8, pady=(2, 8))

        def _refresh_c_lbl(*_):
            c_lbl_var.set(f"Contrast Target (VCP 0x12, min {CONTRAST_MIN_PCT}%)  →  {int(round(self.display_vars['contrast'].get()))}")

        self.contrast_scale = tk.Scale(
            ddc_box, from_=CONTRAST_MIN_PCT, to=100, variable=self.display_vars["contrast"],
            orient="horizontal", resolution=1, bg=THEME["field"], fg=THEME["accent"],
            troughcolor=THEME["trough"], highlightthickness=0, bd=0, showvalue=0,
        )
        self.contrast_scale.pack(fill="x", padx=10, pady=2)
        self.display_vars["contrast"].trace_add("write", _refresh_c_lbl)
        _refresh_c_lbl()

        c_act = tk.Frame(ddc_box, bg=THEME["panel"])
        c_act.pack(fill="x", padx=10, pady=(2, 6))
        self._display_btn(c_act, "APPLY CONTRAST", self.trigger_ddc_apply_contrast, THEME["success"]).pack(side="left", padx=(0, 6))
        self._display_btn(c_act, "REVERT CONTRAST", lambda: self.trigger_display_revert({"contrast"}), THEME["warn"]).pack(side="left")

        p_row = tk.Frame(ddc_box, bg=THEME["panel"])
        p_row.pack(fill="x", padx=10, pady=(4, 8))
        self.inject_profile_btn_var = tk.StringVar(value=f"INJECT PROFILE: {self.settings.get('inject_operating_profile') or self.selected_profile.get()}")
        prof_row = tk.Frame(ddc_box, bg=THEME["panel"])
        prof_row.pack(fill="x", padx=10, pady=(2, 8))
        tk.Label(prof_row, text="Operating Profile:", font=("Arial", 9), bg=THEME["panel"], fg=THEME["fg"]).pack(side="left", padx=(0, 6))
        self._display_btn(prof_row, "SET TO PROFILE...", self.set_display_to_operating_profile, THEME["info"]).pack(side="left", padx=(6, 0))
        self._display_btn(prof_row, "SAVE TO PROFILE...", self.save_display_to_operating_profile, THEME["info"]).pack(side="left", padx=(6, 0))
        tk.Button(prof_row, textvariable=self.inject_profile_btn_var, command=self.choose_inject_operating_profile, bg=THEME["field"], fg=THEME["info"], relief="flat", bd=0, font=("Arial", 8, "bold"), padx=8, pady=3).pack(side="left", padx=(6, 0))
        tk.Label(p_row, text="Color Preset (0x14):", font=("Arial", 9), bg=THEME["panel"], fg=THEME["fg"]).pack(side="left", padx=(0, 6))
        self.ddc_preset_combo = self._display_combo(p_row, self.display_vars["preset"], width=22)
        self.ddc_preset_combo.pack(side="left", padx=(0, 6))
        self._populate_preset_combo()
        self._display_btn(p_row, "APPLY PRESET", self.trigger_ddc_apply_preset, THEME["success"]).pack(side="left", padx=2)
        self._display_btn(p_row, "REVERT PRESET", lambda: self.trigger_display_revert({"preset"}), THEME["warn"]).pack(side="left", padx=2)

        # ── 2. KDE Plasma Wayland ICC Profile ─────────────────────────────────
        kde_box = self._display_frame(page, " KDE Plasma Compositor (ICC Color Profile) ")
        self._display_note(kde_box, "Applies an .icc/.icm profile on a KDE Plasma output via kscreen-doctor. For saturation/brightness tweaks, use in-game sliders or KDE System Settings > Display and Monitor.")

        kde_row = tk.Frame(kde_box, bg=THEME["panel"])
        kde_row.pack(fill="x", padx=10, pady=4)
        self.kde_combo = self._display_combo(kde_row, self.kde_combo_var, width=40)
        self.kde_combo.pack(side="left", fill="x", expand=True, padx=(0, 6))
        self.kde_combo.bind("<<ComboboxSelected>>", self._on_kde_combo_selected)
        self._display_btn(kde_row, "REFRESH OUTPUTS", self.trigger_kde_refresh, THEME["info"]).pack(side="left")

        icc_row = tk.Frame(kde_box, bg=THEME["panel"])
        icc_row.pack(fill="x", padx=10, pady=4)
        tk.Entry(
            icc_row, textvariable=self.display_vars["icc_path"], bg=THEME["field"], fg=THEME["fg"],
            insertbackground="white", font=("Arial", 9), bd=0, highlightthickness=1,
            highlightbackground=THEME["border"], highlightcolor=THEME["accent"],
        ).pack(side="left", fill="x", expand=True, padx=(0, 6))
        self._display_btn(icc_row, "BROWSE .ICC", self._pick_icc_file, THEME["info"]).pack(side="left")

        icc_act = tk.Frame(kde_box, bg=THEME["panel"])
        icc_act.pack(fill="x", padx=10, pady=(2, 8))
        self._display_btn(icc_act, "APPLY ICC", self.trigger_kde_apply_icc, THEME["success"]).pack(side="left", padx=(0, 6))
        self._display_btn(icc_act, "REVERT ICC", lambda: self.trigger_display_revert({"icc"}), THEME["warn"]).pack(side="left")

        # ── 3. Opt-In Hook With Inject / Purge ───────────────────────────────
        hook_box = self._display_frame(page, " Optional Inject / Purge Automation (Off By Default) ")
        self._display_check(hook_box, "Also apply/revert selected display items during INJECT and PURGE", self.display_vars["with_injection"]).pack(fill="x", padx=10, pady=(6, 2))
        self._display_check(hook_box, "Include monitor contrast (VCP 0x12)", self.display_vars["inc_contrast"]).pack(fill="x", padx=24, pady=1)
        self._display_check(hook_box, "Include monitor color preset (VCP 0x14)", self.display_vars["inc_preset"]).pack(fill="x", padx=24, pady=1)
        self._display_check(hook_box, "Include KDE ICC profile (.icc / .icm)", self.display_vars["inc_icc"]).pack(fill="x", padx=24, pady=(1, 8))

    def register_scalable_widget(self, widget, font_family, base_size, padding_type=None, base_padding=0):
        self.scalable_widgets.append({"widget": widget, "family": font_family, "base_size": base_size, "pad_type": padding_type, "base_pad": base_padding})

    def trigger_dynamic_scale_engine(self, event=None):
        if not event or event.widget != self.root:
            return
        w, h = event.width, event.height
        if w <= 1 or h <= 1 or (w == self.last_width and h == self.last_height):
            return
        if self._scale_debounce_id:
            self.root.after_cancel(self._scale_debounce_id)
        self._scale_debounce_id = self.root.after(40, lambda: self._apply_scale(w, h))

    def _apply_scale(self, w, h):
        self._scale_debounce_id = None
        self.last_width, self.last_height = w, h
        ratio = max(0.5, min(w / self.base_width, h / self.base_height))
        self.style.configure("TNotebook.Tab", padding=[int(12 * ratio), int(4 * ratio)])
        for s in self.scalable_widgets:
            try:
                if s["family"]:
                    s["widget"].config(font=(s["family"], max(int(s["base_size"] * ratio), 6)))
                if s["pad_type"]:
                    px = int(s["base_pad"] * ratio)
                    if s["pad_type"] == "pady":
                        s["widget"].pack_configure(pady=px)
                    elif s["pad_type"] == "padx":
                        s["widget"].pack_configure(padx=px)
            except tk.TclError:
                pass

    def apply_preset_selection(self, target):
        if target in self.factory_presets:
            preset = self.factory_presets[target]
        elif target in self.custom_presets:
            preset = self.custom_presets[target]
        else:
            target = DEFAULT_PROFILE
            preset = self.factory_presets[target]
        data = {**PRESET_BASE, **preset}
        overrides = self.settings.get("preset_overrides", {})
        if isinstance(overrides, dict) and isinstance(overrides.get(target), dict):
            for key, value in overrides[target].items():
                # Only existing sliders can influence the UI; disk output is
                # independently protected by the strict cvar allowlist.
                if key in self.slider_vars and (key not in CVAR_LIMITS or is_cvar_safe(key)):
                    data[key] = value
        data["r.Streaming.PoolSize"] = self.allocated_pool_size
        for key, cfg in self.slider_vars.items():
            if key in data:
                cfg["val"].set(clamp_cvar(key, data[key], self.pool_cap) if key in CVAR_LIMITS else data[key])
        self.selected_profile.set(target)
        nanite_profiles = self.settings.get("nanite_disabled_profiles", {})
        if not isinstance(nanite_profiles, dict):
            nanite_profiles = {}
        if hasattr(self, "nanite_disabled_var"):
            self.nanite_disabled_var.set(bool(nanite_profiles.get(target, False)))

        rt_profiles = self.settings.get("hardware_rt_profiles", {})
        if not isinstance(rt_profiles, dict):
            rt_profiles = {}
        rt_saved = rt_profiles.get(target, {})
        if not isinstance(rt_saved, dict):
            rt_saved = {}
        if hasattr(self, "rt_direct_lighting_var"):
            self.rt_direct_lighting_var.set(
                bool(rt_saved.get("direct_lighting", False))
            )
        if hasattr(self, "rt_radiosity_var"):
            self.rt_radiosity_var.set(
                bool(rt_saved.get("radiosity", False))
            )

        self._apply_profile_display_entry(target)
        self._load_quality_for_profile(target)
        self._save_settings()
        self.status_label.config(text=f"Switched matrix to: {target}", fg=THEME["info"])
        self.write_log_message(f"UI CONTROL: Applied preset allocation matrix for '{target}'")
        self._schedule_preview_redraw()

    def save_preset_overrides(self):
        """Persist the current slider state as a named preset's custom tuning."""
        target = str(self.selected_profile.get() or "").strip()
        if not target:
            return
        overrides = {key: self._slider_value(key) for key in self.slider_vars
                     if key not in CVAR_LIMITS or is_cvar_safe(key)}
        current = self.settings.get("preset_overrides")
        if not isinstance(current, dict):
            current = {}
        current[target] = overrides
        self.settings["preset_overrides"] = current
        self._save_settings()
        self.status_label.config(text=f"Saved tuning overrides for: {target}", fg=THEME["success"])
        self.write_log_message(f"PRESET TUNING: saved {len(overrides)} slider override(s) for '{target}'")

    def reset_preset_overrides(self):
        """Remove only this profile's overrides, then restore its base values."""
        target = str(self.selected_profile.get() or "").strip()
        overrides = self.settings.get("preset_overrides")
        if isinstance(overrides, dict) and target in overrides:
            overrides.pop(target, None)
            self.settings["preset_overrides"] = overrides
            self._save_settings()
        self.apply_preset_selection(target)
        self.status_label.config(text=f"Reset preset to factory/base values: {target}", fg=THEME["warn"])
        self.write_log_message(f"PRESET TUNING: cleared overrides for '{target}' and restored base values")

    def create_custom_profile_preset(self):
        name = self.profile_name_entry.get().strip()
        if not name:
            self._dialog_warn("Missing Label", "Please input a descriptive profile label first.")
            return
        if name in self.factory_presets:
            self._dialog_error("Protected Namespace", "That profile name is reserved by system factories.")
            return
        self.custom_presets[name] = {key: self._slider_value(key) for key in self.slider_vars}
        self.save_custom_profiles()
        self.selected_profile.set(name)
        self.settings.setdefault("profile_displays", {})[name] = self._capture_display_profile()
        self._save_settings()
        self.render_profiles_tab()
        self.profile_name_entry.delete(0, tk.END)
        self.status_label.config(text=f"Custom preset generated: {name}", fg=THEME["success"])
        self.write_log_message(f"USER PROFILE: Created custom matrix '{name}'")

    def delete_custom_profile_preset(self, name):
        if name not in self.custom_presets:
            return
        if not self._dialog_yesno("Delete Profile", f"Delete custom profile '{name}'?"):
            return
        del self.custom_presets[name]
        if isinstance(self.settings.get("preset_overrides"), dict):
            self.settings["preset_overrides"].pop(name, None)
        if isinstance(self.settings.get("profile_displays"), dict):
            self.settings["profile_displays"].pop(name, None)
        self.save_custom_profiles()
        self.render_profiles_tab()
        self.apply_preset_selection(DEFAULT_PROFILE)
        self.status_label.config(text=f"Purged profile: {name}", fg=THEME["warn"])
        self.write_log_message(f"USER PROFILE: Removed custom node '{name}'")

    def browse_game_executable(self):
        """Select the exact game or launcher executable."""
        initial = getattr(self, "game_install_dir", "") or HOME
        if not os.path.isdir(initial):
            initial = HOME
        self.root.lift()
        self.root.update_idletasks()
        path = filedialog.askopenfilename(
            parent=self.root,
            title="Choose NTE game or launcher executable",
            initialdir=initial,
            filetypes=[("Windows executables", "*.exe"), ("All files", "*.*")],
        )
        if not path:
            return
        if not os.path.isfile(path):
            self._dialog_warn("Invalid Executable", "The selected executable does not exist.")
            return
        self.game_executable_path = os.path.abspath(path)
        self.game_install_dir = os.path.dirname(self.game_executable_path)
        self.settings["game_executable_path"] = self.game_executable_path
        self.settings["game_install_dir"] = self.game_install_dir
        self._save_settings()
        self.write_log_message(f"GAME LINK: selected executable={self.game_executable_path}")
        self.status_label.config(text="Game executable linked", fg=THEME["success"])

    def browse_config_directory(self):
        """Select the directory containing the game Engine.ini."""
        initial = getattr(self, "config_dir_override", "") or BASE_PATH
        if not os.path.isdir(initial):
            initial = HOME
        self.root.lift()
        self.root.update_idletasks()
        path = filedialog.askdirectory(
            parent=self.root,
            title="Choose NTE Config folder (contains Engine.ini)",
            initialdir=initial,
            mustexist=True,
        )
        if not path:
            return
        if not os.path.isdir(path):
            self._dialog_warn("Invalid Config Folder", "The selected config directory does not exist.")
            return
        self.config_dir_override = os.path.abspath(path)
        self.settings["config_dir_override"] = self.config_dir_override
        self._save_settings()
        self.write_log_message(f"GAME LINK: selected config={self.config_dir_override}")
        self.status_label.config(text="NTE config folder linked", fg=THEME["success"])

    def scan_and_link_game_files(self):
        """Locate the Steam install and matching Proton config directory without editing game binaries."""
        matches = []
        for library in steam_library_roots():
            manifest = os.path.join(library, "steamapps", f"appmanifest_{STEAM_APP_ID}.acf")
            install_name = "Neverness to Everness"
            if os.path.isfile(manifest):
                try:
                    with open(manifest, encoding="utf-8", errors="replace") as handle:
                        raw = handle.read()
                    found = re.search(r'"installdir"\s+"([^"]+)"', raw)
                    if found:
                        install_name = found.group(1)
                except OSError:
                    pass
            install_dir = os.path.join(library, "steamapps", "common", install_name)
            exe_candidates = [
                os.path.join(install_dir, "NTEGlobal", "NTEGlobalGame.exe"),
                os.path.join(install_dir, "NTEGlobal", "NTEGlobalLauncher.exe"),
                os.path.join(install_dir, "HTGame.exe"),
            ]
            executable = next((item for item in exe_candidates if os.path.isfile(item)), "")
            config_dir = resolve_config_dir(library)
            if executable or os.path.isdir(config_dir):
                matches.append((library, install_dir, executable, config_dir))

        if not matches:
            self._dialog_warn(
                "NTE Installation Not Found",
                "No NTE Steam installation or matching Proton config folder was found. "
                "Launch the game once through Steam, then scan again."
            )
            return False

        # Prefer a match with both the game executable and existing Engine.ini.
        library, install_dir, executable, config_dir = max(
            matches,
            key=lambda item: (
                os.path.isdir(item[3]),
                os.path.isfile(os.path.join(item[3], "Engine.ini")),
                bool(item[2]),
            )
        )
        if not os.path.isdir(config_dir):
            self._dialog_warn(
                "Game Found, Config Missing",
                f"Game installation: {install_dir}\\n"
                "The Proton config folder has not been created yet. Launch NTE once, close it, and scan again."
            )
            return False

        self.config_dir_override = config_dir
        self.game_install_dir = install_dir if os.path.isdir(install_dir) else ""
        self.settings["config_dir_override"] = self.config_dir_override
        self.settings["game_install_dir"] = self.game_install_dir
        self._save_settings()
        exe_note = executable or "game executable not found at the usual path"
        self.write_log_message(f"GAME LINK: install={self.game_install_dir or 'not found'}")
        self.write_log_message(f"GAME LINK: config={self.config_dir_override}")
        self._dialog_info(
            "NTE Files Linked",
            f"Steam library: {library}\\n"
            f"Game install: {self.game_install_dir or 'not found'}\\n"
            f"Executable: {exe_note}\\n"
            f"Config target: {self.config_dir_override}\\n\\n"
            "The injector is linked to Engine.ini. No game executable or protected config was modified."
        )
        return True

    def set_dx12_mode(self):
        if not self._dialog_yesno(
            "Set DirectX 12",
            "Back up Engine.ini, replace any managed DX11 RHI value with DefaultGraphicsRHI_DX12, "
            "and reinject the current Lumen profile? GameUserSettings.ini and Scalability.ini will remain untouched. "
            "Any Steam launch option containing -d3d11 must still be removed manually."
        ):
            return
        previous = bool(self.settings.get("force_dx12", False))
        self.settings["force_dx12"] = True
        self._save_settings()
        if not self.execute_live_injection():
            self.settings["force_dx12"] = previous
            self._save_settings()
            return
        self.write_log_message("RHI: requested DX12 in Engine.ini; launch helper will also pass -dx12.")

    def _config_dir(self):
        """Single config-directory resolver shared by dry-run, inject, and purge."""
        override = getattr(self, "config_dir_override", "")
        return override if override and os.path.isdir(override) else resolve_config_dir(BASE_PATH)

    def _cfg_path(self, name):
        return os.path.join(self._config_dir(), name)

    def _target_path(self, name):
        """The only way this tool gets a path it may write, chmod or remove."""
        if name.lower() in PROTECTED_FILES or name not in CONFIG_FILES:
            raise PermissionError(f"{name} is protected - never written, chmod'd, backed up over or purged by this tool")
        return os.path.join(self._config_dir(), name)

    def _is_ours(self, path):
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                return any(line.lstrip().startswith(MARKER) for line in f)
        except OSError:
            return False

    def _confirm_game_closed(self, action):
        procs = find_game_processes()
        if not procs:
            return True
        names = ", ".join(f"{name} (PID {pid})" for pid, name in procs[:3])
        self.write_log_message(f"GAME CHECK: {GAME_EXE_NAME} appears to be running -> {names}")
        self.status_label.config(text="NTE appears to be running", fg=THEME["warn"])
        proceed = self._dialog_yesno(
            "NTE Appears To Be Running",
            f"{GAME_EXE_NAME} looks like it is running ({names}).\n\nClose the game first so the {action} applies cleanly. Engine.ini is read when the game starts, so a change made now only takes effect on the next launch.\n\nContinue anyway?",
            default_yes=False)
        if not proceed:
            self.write_log_message(f"GAME CHECK: {action} cancelled - close the game and try again")
        return bool(proceed)

    def clear_write_locks(self):
        """Give the owner read/write on the configured target and drop any stale temp file."""
        for name in CONFIG_FILES:
            path = self._target_path(name)
            stale = path + ".caffzy.tmp"
            if os.path.exists(stale):
                try:
                    os.remove(stale)
                except OSError as e:
                    self.write_log_message(f"WARN: could not remove stale temp file: {e}")
            if os.path.exists(path):
                try:
                    os.chmod(path, RW_MODE)
                except OSError as e:
                    self.write_log_message(f"WARN: could not unlock {name}: {e}")


    def backup_original_configs(self):
        """Snapshot the current Engine.ini before every modifying operation."""
        os.makedirs(BACKUP_DIR, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")

        for name in CONFIG_FILES:
            src = self._target_path(name)
            if not os.path.isfile(src):
                continue

            # Always preserve the exact current file before a write or purge.
            dst = os.path.join(BACKUP_DIR, f"{name}.{stamp}.bak")
            shutil.copy2(src, dst)
            os.chmod(dst, RW_MODE)
            self.write_log_message(
                f"IO PIPELINE: Current-file backup -> {os.path.basename(dst)}"
            )

            # Keep the first archival copy, but never use it for automatic purge.
            archival = os.path.join(BACKUP_DIR, f"{name}.original")
            if not os.path.exists(archival) and not self._is_ours(src):
                shutil.copy2(src, archival)
                os.chmod(archival, RW_MODE)
                self.write_log_message(
                    f"IO PIPELINE: Created archival copy -> {os.path.basename(archival)}"
                )

        self._prune_backups()

    def _prune_backups(self):
        for name in CONFIG_FILES:
            baks = sorted(glob.glob(os.path.join(BACKUP_DIR, f"{name}.*.bak")))
            for old in baks[:-MAX_ROLLING_BACKUPS]:
                try:
                    os.remove(old)
                except OSError:
                    pass



    def build_scalability_payload(self):
        """Build and validate the managed Lumen Engine.ini payload."""
        values = {key: self._slider_value(key) for key in self.slider_vars if key in CVAR_LIMITS}
        quality = self._quality_values() if hasattr(self, "quality_vars") else {}
        values.update(quality)
        profiles = self.settings.get("nanite_disabled_profiles", {})
        if not isinstance(profiles, dict):
            profiles = {}
        profile = self.selected_profile.get()
        rt_profiles = self.settings.get("hardware_rt_profiles", {})
        if not isinstance(rt_profiles, dict):
            rt_profiles = {}
        rt_saved = rt_profiles.get(profile, {})
        if not isinstance(rt_saved, dict):
            rt_saved = {}

        payload = build_lumen_only_payload(
            values,
            profile,
            force_dx12=bool(self.settings.get("force_dx12", False)),
            disable_nanite=bool(profiles.get(profile, False)),
            enable_rt_direct_lighting=bool(
                rt_saved.get("direct_lighting", False)
            ),
            enable_rt_radiosity=bool(
                rt_saved.get("radiosity", False)
            ),
        )
        problems = validate_lumen_payload(payload, self.pool_cap)
        if problems:
            raise ValueError("Lumen payload validation failed: " + "; ".join(problems))
        return payload

    def _write_text_atomic(self, filename, text):
        path = self._target_path(filename)
        tmp = path + ".caffzy.tmp"
        try:
            with open(tmp, "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
                f.flush()
                os.fsync(f.fileno())
            os.chmod(tmp, RW_MODE)
            os.replace(tmp, path)
        except Exception:
            try:
                os.remove(tmp)
            except OSError:
                pass
            raise
        os.chmod(path, LOCK_MODE if self.lock_var.get() else RW_MODE)
        mode = "read-only" if self.lock_var.get() else "writable"
        self.write_log_message(f"INJECTION SUCCESS: wrote {len(text.splitlines())} lines -> {filename} ({mode})")
        return text

    def _restore_atomic(self, src, filename):
        target = self._target_path(filename)
        tmp = target + ".caffzy.tmp"
        try:
            with open(src, "rb") as source, open(tmp, "wb") as destination:
                shutil.copyfileobj(source, destination)
                destination.flush()
                os.fsync(destination.fileno())
            os.chmod(tmp, RW_MODE)
            os.replace(tmp, target)
        except Exception:
            try:
                os.remove(tmp)
            except OSError:
                pass
            raise

    def _read_first_cvars(self, path, n=4):
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                return [ln.strip() for ln in f if "=" in ln and not ln.strip().startswith(";")][:n]
        except OSError:
            return []

    def _verify_write(self, filename, expected_text):
        try:
            with open(self._cfg_path(filename), encoding="utf-8", errors="replace", newline="") as f:
                return f.read() == expected_text
        except OSError:
            return False


    def execute_dry_run(self):
        """Validate the Lumen payload and Engine.ini target without writing."""
        config_dir = self._config_dir()
        path_ok = os.path.isdir(config_dir)

        try:
            payload = self.build_scalability_payload()
        except (ValueError, TypeError) as err:
            self.status_label.config(text="DRY RUN FAILED: unsafe payload", fg="red")
            self.write_log_message(f"DRY RUN: {err}")
            self._dialog_error("Dry Run Diagnostic Report", str(err))
            return False

        engine_path = self._cfg_path("Engine.ini")
        exists = os.path.isfile(engine_path)
        game_note = "not detected"
        procs = find_game_processes()
        if procs:
            game_note = "running - close NTE before injecting"

        report = (
            f"Target config folder exists: {path_ok}\n{config_dir}\n\n"
            f"Profile: {self.selected_profile.get()}\n"
            f"Engine.ini exists: {exists}\n"
            f"Lumen payload: {count_cvars(payload)} cvars, "
            f"{len(payload.splitlines())} lines\n"
            "Scalability.ini and GameUserSettings.ini: PROTECTED\n"
            f"Game process: {game_note}\n\n"
            + ("Ready to inject." if path_ok else
               "Target folder missing. Launch the game once, close it, then retry.")
        )

        self.status_label.config(
            text=("DRY RUN COMPLETE: Lumen payload validated"
                  if path_ok else "DRY RUN FAILED: Target path missing"),
            fg=(THEME["success"] if path_ok else "red"),
        )
        self.write_log_message("DRY RUN: Engine.ini Lumen payload validated; no files changed.")
        self._dialog_info("Dry Run Diagnostic Report", report)
        return path_ok


    def execute_live_injection(self):
        config_dir = self._config_dir()
        if not os.path.isdir(config_dir):
            self.status_label.config(text="DEPLOYMENT FAILURE: Target path invalid", fg="red")
            self.write_log_message(f"CRITICAL: Path validation failed -> {config_dir}")
            self._dialog_error(
                "IO Routing Fault",
                f"Config path invalid:\n{config_dir}\n\n"
                "Launch the game once, close it, then reopen this app."
            )
            return False

        if not self._confirm_game_closed("injection"):
            self.status_label.config(text="Injection cancelled - close NTE first", fg=THEME["warn"])
            return False

        self._apply_chosen_inject_profile()
        try:
            payload = self.build_scalability_payload()
        except (ValueError, TypeError) as err:
            self.status_label.config(text="Injection blocked: unsafe payload", fg="red")
            self.write_log_message(f"BLOCKED: {err}")
            self._dialog_error("Unsafe Payload Blocked", str(err))
            return False

        try:
            # Backup BEFORE chmod or any other operation that changes the target.
            self.backup_original_configs()
            self.clear_write_locks()

            preset = self.selected_profile.get()
            self.write_log_message(f"INJECTING LUMEN PRESET: {preset}")

            for cfg_name in CONFIG_FILES:
                target = self._target_path(cfg_name)
                existing_text = ""

                if os.path.isfile(target):
                    with open(target, encoding="utf-8", newline="") as source_file:
                        existing_text = source_file.read()

                # Fail closed on malformed markers. Never fall back to .original.
                merged_text = merge_lumen_config(existing_text, payload)
                self._write_text_atomic(cfg_name, merged_text)

                if not self._verify_write(cfg_name, merged_text):
                    raise OSError(f"{cfg_name} does not match the verified write")

            size = os.path.getsize(self._cfg_path("Engine.ini"))
            lock_note = "read-only" if self.lock_var.get() else "writable"

            self.status_label.config(
                text="SUCCESSFUL: LUMEN INJECTION ACTIVE",
                fg=THEME["success"],
            )
            self.write_log_message(
                "INJECTION VERIFIED: Engine.ini updated; protected files untouched"
            )
            self._dialog_info(
                "Injection Complete",
                f"Preset: {preset}\n\n"
                f"Engine.ini: {count_cvars(payload)} Lumen cvars, "
                f"{size} bytes ({lock_note})\n"
                "Scalability.ini / GameUserSettings.ini: untouched\n"
                "No display or colour settings were applied.\n\n"
                "Launch the game to test."
            )
            self._maybe_run_display_on_inject()
            return True

        except Exception as err:
            self.status_label.config(text="System Fault during write operations", fg="red")
            self.write_log_message(f"CRITICAL INJECTION EXCEPTION: {err}")
            self._dialog_error("Execution Fault", str(err))
            return False

    def _inject(self):
        """Internal compatibility entry point; shares execute_live_injection paths."""
        return self.execute_live_injection()


    def execute_factory_purge(self):
        """Compatibility entry point; removes only this injector's Lumen block."""
        return self._purge_scalability()


    def _purge_scalability(self):
        config_dir = self._config_dir()
        if not os.path.isdir(config_dir):
            self.status_label.config(text="PURGE ERROR: Path target missing", fg="red")
            return False

        if not self._confirm_game_closed("Lumen removal"):
            self.status_label.config(text="Purge cancelled - close NTE first", fg=THEME["warn"])
            return False

        if not self._dialog_yesno(
            "Confirm Lumen Purge",
            "Remove only the marked Lumen block created by this injector? "
            "All other Engine.ini content will be preserved. "
            "Scalability.ini and GameUserSettings.ini remain untouched."
        ):
            return False

        try:
            target = self._target_path("Engine.ini")
            if not os.path.isfile(target):
                self._dialog_warn("Nothing To Remove", "Engine.ini does not exist.")
                return False

            with open(target, encoding="utf-8", newline="") as source_file:
                current_text = source_file.read()

            if not self._is_ours(target):
                self._dialog_warn(
                    "Nothing To Remove",
                    "No injector marker was found. Engine.ini was left untouched."
                )
                return False

            # Snapshot current file before changing permissions or contents.
            self.backup_original_configs()
            self.clear_write_locks()

            # A malformed marker raises ValueError; no write occurs.
            cleaned_text = merge_lumen_config(current_text, "")

            if cleaned_text == current_text:
                self._dialog_warn(
                    "Nothing To Remove",
                    "No complete managed Lumen block could be removed."
                )
                return False

            self._write_text_atomic("Engine.ini", cleaned_text)
            if not self._verify_write("Engine.ini", cleaned_text):
                raise OSError("Engine.ini purge verification failed")
            result = "Removed the injector's Lumen block. Other content preserved."

            self.status_label.config(text="LUMEN PURGE COMPLETE", fg=THEME["warn"])
            self.write_log_message("PURGE VERIFIED: only the marked Lumen block was removed")
            self._maybe_run_display_on_purge()
            self._dialog_info("Lumen Purge Complete", result)
            return True

        except Exception as err:
            self.status_label.config(text="Purge Operation Failed", fg="red")
            self.write_log_message(f"PURGE ERROR: {err}")
            self._dialog_error("Purge Fault", str(err))
            return False

    def launch_game(self):
        if os.name == "nt":
            executable = str(getattr(self, "game_executable_path", "") or "").strip()
            if executable:
                executable = os.path.abspath(os.path.expandvars(os.path.expanduser(executable)))
                if not os.path.isfile(executable):
                    self._dialog_error("Launch Failed", f"Selected executable was not found: {executable}")
                    return
                args = [executable]
                if self.settings.get("force_dx12"):
                    args.append("-dx12")
                working_dir = str(getattr(self, "game_install_dir", "") or "").strip()
                if not os.path.isdir(working_dir):
                    working_dir = os.path.dirname(executable)
                try:
                    subprocess.Popen(args, cwd=working_dir or None)
                    self.write_log_message(f"LAUNCHING: {executable}")
                    self.status_label.config(text="Launching selected executable...", fg=THEME["info"])
                except OSError as err:
                    self.write_log_message(f"LAUNCH ERROR: {err}")
                    self._dialog_error("Launch Failed", str(err))
                return

            url = (f"steam://run/{STEAM_APP_ID}//-dx12"
                   if self.settings.get("force_dx12") else f"steam://rungameid/{STEAM_APP_ID}")
            try:
                os.startfile(url)
                self.write_log_message(f"LAUNCHING: {url} via Windows URL handler")
                self.status_label.config(text="Launching game via Steam...", fg=THEME["info"])
            except OSError as err:
                self.write_log_message(f"LAUNCH ERROR: {err}")
                self._dialog_error("Launch Failed", "Could not open the Steam game link. Select the game executable or launch it from Steam manually.")
            return

        # Preserve the existing Linux Steam launch behaviour.
        url = (f"steam://run/{STEAM_APP_ID}//-dx12"
               if self.settings.get("force_dx12") else f"steam://rungameid/{STEAM_APP_ID}")
        for cmd in (["xdg-open", url], ["steam", url]):
            if shutil.which(cmd[0]):
                try:
                    subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    self.write_log_message(f"LAUNCHING: {url} via {cmd[0]}")
                    self.status_label.config(text="Launching game via Steam...", fg=THEME["info"])
                    return
                except OSError as err:
                    self.write_log_message(f"LAUNCH: {cmd[0]} failed: {err}")
        self._dialog_error("Launch Failed", "Could not find xdg-open or steam to start the game. Launch it from Steam manually.")

    def inject_and_launch(self):
        if self.execute_live_injection():
            self.launch_game()
        else:
            self.write_log_message("INJECT & LAUNCH: aborted - injection failed, game not launched")


def validate_lumen_payload(payload, pool_cap=8192):
    """Reject malformed or unapproved settings before Engine.ini is changed."""
    problems = []
    lines = str(payload).splitlines()

    if not lines or not lines[0].lstrip().startswith(MARKER):
        return ["missing managed-block start marker"]
    if lines[-1].strip() != "; END CAFFZY LUMEN OVERRIDES":
        return ["missing managed-block end marker"]

    quality_ranges = {
        key: (
            lo,
            min(hi, pool_cap) if key == "r.Streaming.PoolSize" else hi,
            is_int,
        )
        for key, _label, lo, hi, is_int in QUALITY_SPECS
    }

    allowed_sections = {
        "[/Script/Engine.RendererSettings]",
        "[SystemSettings]",
        "[/Script/WindowsTargetPlatform.WindowsTargetSettings]",
    }
    seen = set()
    section = ""

    for line_number, raw in enumerate(lines, 1):
        line = raw.strip()
        if not line or line.startswith((";", "#")):
            continue

        if line.startswith("[") and line.endswith("]"):
            section = line
            if section not in allowed_sections:
                problems.append(f"line {line_number}: unexpected section {section}")
            continue

        if "=" not in line:
            problems.append(f"line {line_number}: malformed setting")
            continue

        key, value = (part.strip() for part in line.split("=", 1))
        identity = (section, key)
        if identity in seen:
            problems.append(f"line {line_number}: duplicate key {key}")
            continue
        seen.add(identity)


        if key in NTE_UI_FLAGS:
            if section != "[SystemSettings]" or value != "1":
                problems.append(f"line {line_number}: invalid NTE graphics-menu flag {key}")
            continue

        if key in NTE_EXPERIMENTAL_RT_CVARS:
            if section != "[SystemSettings]" or value not in {"0", "1"}:
                problems.append(
                    f"line {line_number}: invalid experimental hardware RT setting {key}"
                )
            continue

        if key == "r.Nanite":
            if section != "[SystemSettings]" or value != "0":
                problems.append(f"line {line_number}: invalid Nanite setting")
            continue

        if key == "DefaultGraphicsRHI":
            if (
                section != "[/Script/WindowsTargetPlatform.WindowsTargetSettings]"
                or value != "DefaultGraphicsRHI_DX12"
            ):
                problems.append(f"line {line_number}: invalid DX12 setting")
            continue

        if key in CVAR_LIMITS:
            expected_section = (
                "[/Script/Engine.RendererSettings]"
                if key == "r.DynamicGlobalIlluminationMethod"
                else "[SystemSettings]"
            )
            lo, hi, is_int = CVAR_LIMITS[key]
        elif key in quality_ranges:
            expected_section = "[SystemSettings]"
            lo, hi, is_int = quality_ranges[key]
        else:
            problems.append(f"line {line_number}: unapproved CVar {key}")
            continue

        if section != expected_section:
            problems.append(f"line {line_number}: {key} in unexpected section")
            continue

        try:
            number = float(value)
            if not __import__("math").isfinite(number):
                raise ValueError
        except (TypeError, ValueError, OverflowError):
            problems.append(f"line {line_number}: invalid numeric value for {key}")
            continue

        if number < lo - 1e-6 or number > hi + 1e-6:
            problems.append(f"line {line_number}: {key} outside {lo}-{hi}")
        if is_int and abs(number - round(number)) > 1e-6:
            problems.append(f"line {line_number}: {key} must be an integer")

    return problems


def merge_lumen_config(existing_text, payload):
    """Reversibly replace Lumen CVars in matching sections only."""
    import base64

    begin = MARKER
    end = "; END CAFFZY LUMEN OVERRIDES"
    snapshot_prefix = "; CAFFZY-BASELINE:"

    lines = existing_text.splitlines(keepends=True)
    starts = [
        i for i, line in enumerate(lines)
        if line.lstrip().startswith(begin)
    ]
    ends = [
        i for i, line in enumerate(lines)
        if line.strip() == end
    ]

    if not starts and not ends:
        baseline = existing_text
        had_block = False
    else:
        if len(starts) != 1 or len(ends) != 1 or ends[0] <= starts[0]:
            raise ValueError("Malformed or duplicate Lumen markers. No file was changed.")

        start, finish = starts[0], ends[0]
        metadata = [
            line.strip()[len(snapshot_prefix):]
            for line in lines[start + 1:finish]
            if line.strip().startswith(snapshot_prefix)
        ]
        if not metadata:
            raise ValueError(
                "Existing Lumen block has no reversible snapshot. "
                "No file was changed."
            )

        try:
            baseline = base64.b64decode(
                "".join(metadata), validate=True
            ).decode("utf-8")
        except Exception as exc:
            raise ValueError(
                "Saved original Engine.ini snapshot is invalid. No file was changed."
            ) from exc

        had_block = True

    if not payload.strip():
        return baseline if had_block else existing_text

    payload_lines = payload.splitlines()
    if (
        not payload_lines
        or not payload_lines[0].lstrip().startswith(begin)
        or payload_lines[-1].strip() != end
    ):
        raise ValueError("New Lumen payload has invalid markers.")

    # Build a set of keys for each INI section represented by the payload.
    keys_by_section = {}
    section = ""
    for line in payload_lines:
        stripped = line.strip()
        if not stripped or stripped.startswith((";", "#")):
            continue
        if stripped.startswith("[") and stripped.endswith("]"):
            section = stripped
            keys_by_section.setdefault(section, set())
            continue
        if "=" in stripped:
            key = stripped.split("=", 1)[0].strip()
            keys_by_section.setdefault(section, set()).add(key)

    # Remove only matching keys inside the same section.
    filtered_lines = []
    section = ""
    for line in baseline.splitlines(keepends=True):
        stripped = line.strip()

        if stripped.startswith("[") and stripped.endswith("]"):
            section = stripped
            filtered_lines.append(line)
            continue

        if not stripped or stripped.startswith((";", "#")) or "=" not in stripped:
            filtered_lines.append(line)
            continue

        key = stripped.split("=", 1)[0].strip()
        if key not in keys_by_section.get(section, set()):
            filtered_lines.append(line)

    filtered = "".join(filtered_lines)
    newline = "\r\n" if "\r\n" in baseline else "\n"

    # Keep the exact original UTF-8 text in comments for exact restoration.
    encoded = base64.b64encode(baseline.encode("utf-8")).decode("ascii")
    snapshot_lines = [
        snapshot_prefix + encoded[i:i + 72]
        for i in range(0, len(encoded), 72)
    ]

    managed_lines = payload_lines[:1] + snapshot_lines + payload_lines[1:]
    managed = newline.join(managed_lines) + newline

    if filtered:
        if not filtered.endswith(("\n", "\r")):
            filtered += newline
        if not filtered.endswith(newline + newline):
            filtered += newline

    return filtered + managed





def build_lumen_only_payload(
    values=None, profile_name="", force_dx12=False, disable_nanite=False,
    enable_rt_direct_lighting=False, enable_rt_radiosity=False,
):
    vals = values or {}
    def iv(key, default, lo, hi):
        try:
            value = int(round(float(vals.get(key, default))))
        except (TypeError, ValueError, OverflowError):
            value = default
        return max(lo, min(hi, value))

    gi_method = iv("r.DynamicGlobalIlluminationMethod", 1, 0, 2)
    diff_allow = iv("r.Lumen.DiffuseIndirect.Allow", 1, 0, 1)
    bounce = iv("r.Lumen.DiffuseIndirect.NumDiffuseBounces", 2, 1, 4)
    radiosity = iv("r.LumenScene.Radiosity", 1, 0, 1)
    spacing = iv("r.LumenScene.Radiosity.ProbeSpacing", 4, 2, 32)
    down = iv("r.Lumen.ScreenProbeGather.DownsampleFactor", 20, 8, 128)
    gi_screen_traces = iv("r.Lumen.ScreenProbeGather.ScreenTraces", 1, 0, 1)
    reflections = iv("r.Lumen.Reflections.Allow", 1, 0, 1)
    reflection_screen_traces = iv("r.Lumen.Reflections.ScreenTraces", 1, 0, 1)
    reflection_downsample = iv("r.Lumen.Reflections.DownsampleFactor", 1, 1, 2)
    mesh_sdf = iv("r.Lumen.TraceMeshSDFs.Allow", 1, 0, 1)
    translucency_grid = iv("r.Lumen.TranslucencyVolume.GridPixelSize", 32, 8, 64)
    out = [
        f"{MARKER} (Lumen-Only Mode)",
        f"; Profile: {ascii_label(profile_name)}",
        "[/Script/Engine.RendererSettings]",
        f"r.DynamicGlobalIlluminationMethod={gi_method}",
        "",
        "[SystemSettings]",
        "UI.ShowLumenSettings=1",
        "UI.ShowRayTracingSettings=1",
        "UI.ShowFullRayTracingSettings=1",
        "r.LumenScene.DirectLighting.HardwareRayTracing="
        + ("1" if enable_rt_direct_lighting is True else "0"),
        "r.LumenScene.Radiosity.HardwareRayTracing="
        + ("1" if enable_rt_radiosity is True else "0"),
        f"r.Lumen.DiffuseIndirect.Allow={diff_allow}",
        f"r.Lumen.DiffuseIndirect.NumDiffuseBounces={bounce}",
        f"r.LumenScene.Radiosity={radiosity}",
        f"r.LumenScene.Radiosity.ProbeSpacing={spacing}",
        f"r.Lumen.ScreenProbeGather.DownsampleFactor={down}",
        f"r.Lumen.ScreenProbeGather.ScreenTraces={gi_screen_traces}",
        f"r.Lumen.Reflections.Allow={reflections}",
        f"r.Lumen.Reflections.ScreenTraces={reflection_screen_traces}",
        f"r.Lumen.Reflections.DownsampleFactor={reflection_downsample}",
        f"r.Lumen.TraceMeshSDFs.Allow={mesh_sdf}",
        f"r.Lumen.TranslucencyVolume.GridPixelSize={translucency_grid}",
    ]
    if disable_nanite:
        out.append("r.Nanite=0")
    quality_ranges = {key: (lo, hi, is_int) for key, _label, lo, hi, is_int in QUALITY_SPECS}
    for key, (lo, hi, is_int) in quality_ranges.items():
        try:
            value = float(vals.get(key, QUALITY_DEFAULTS.get(profile_name, QUALITY_DEFAULTS[DEFAULT_PROFILE]).get(key, lo)))
        except (TypeError, ValueError, OverflowError):
            value = float(lo)
        value = max(lo, min(hi, value))
        if is_int:
            value = int(round(value))
        else:
            value = round(value, 2)
        out.append(f"{key}={value}")
    if force_dx12:
        out.extend([
            "",
            "[/Script/WindowsTargetPlatform.WindowsTargetSettings]",
            "DefaultGraphicsRHI=DefaultGraphicsRHI_DX12",
        ])
    out.append("; END CAFFZY LUMEN OVERRIDES")
    return chr(10).join(out) + chr(10)




if __name__ == "__main__":
    app_window = TkinterDnD.Tk() if HAS_DND else tk.Tk()
    CaffzyGraphicsProgInject(app_window)
    app_window.mainloop()
