#!/usr/bin/env python3
"""Add an opt-in Global Illumination control to nte_graphics_injector.py.

Usage (fish):
    cd ~/nte-graphics-injector
    python3 patch_gi_control.py                       # patches nte_graphics_injector.py here
    python3 patch_gi_control.py path/to/script.py     # or name the file
    python3 patch_gi_control.py --check               # verify only, write nothing

What it does, in order (nothing is written until every step passes):
  1. Applies 11 exact-match edits in memory. If any anchor is missing or
     ambiguous it stops and your file is not touched.
  2. py_compile + AST parse of the patched text (in a temp file).
  3. Runs a payload/validation check against the patched module in a throwaway
     HOME: every preset, every GI mode, hostile values, forbidden cvars,
     protected-file invariants.
  4. Backs up your file to <name>.bak-gi-<timestamp>, then replaces it atomically.

Scalability.ini stays the only game file the script writes. Engine.ini and
GameUserSettings.ini remain protected. No color/brightness cvars are added.
"""
import ast
import os
import py_compile
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime

DEFAULT_TARGET = "nte_graphics_injector.py"
args = [a for a in sys.argv[1:] if not a.startswith("--")]
CHECK_ONLY = "--check" in sys.argv[1:]
target = os.path.abspath(args[0] if args else DEFAULT_TARGET)

if not os.path.isfile(target):
    sys.exit(f"ERROR: {target} not found. Run this from your project folder or pass the file path.")

text = open(target, encoding="utf-8").read()
if "GI_WRITE_KEY" in text:
    print(f"{target} already has the Global Illumination control - nothing to do.")
    sys.exit(0)


def sub(label, old, new):
    global text
    n = text.count(old)
    if n != 1:
        sys.exit(f"ERROR in edit '{label}': expected exactly 1 match, found {n}.\n"
                 f"Your file differs from the version this patch was written for, so nothing was changed.\n"
                 f"Anchor was:\n{old[:200]}")
    text = text.replace(old, new)


# 1 ── scalability group list: add the stock UE5 GI group
sub("group order",
    '    "ViewDistanceQuality", "ShadowQuality", "TextureQuality", "ReflectionQuality",\n',
    '    "ViewDistanceQuality", "ShadowQuality", "TextureQuality", "ReflectionQuality", "GlobalIlluminationQuality",\n')

# 2 ── CVAR_SPECS: real GI cvars (these become sliders AND are validated/clamped)
sub("cvar specs",
    '    ("r.SSR.HalfResSceneColor", "ReflectionQuality", "SSR Half-Res Scene Color (1 = faster)", 0, 1, True, "ref"),\n',
    '''    ("r.SSR.HalfResSceneColor", "ReflectionQuality", "SSR Half-Res Scene Color (1 = faster)", 0, 1, True, "ref"),

    # Global Illumination (opt-in via gi.Write). Ranges stop at UE's "High" level so an
    # 8 GB RX 6600 is never asked for Epic/Cinematic Lumen.
    ("r.DynamicGlobalIlluminationMethod", "GlobalIlluminationQuality", "GI Method (0 Off, 1 Lumen, 2 Screen Space)", 0, 2, True, "gi"),
    ("r.LumenScene.Radiosity.ProbeSpacing", "GlobalIlluminationQuality", "Lumen Probe Spacing (px, higher = faster)", 8, 16, True, "gi"),
    ("r.Lumen.ScreenProbeGather.DownsampleFactor", "GlobalIlluminationQuality", "Lumen Gather Downsample (higher = faster)", 32, 64, True, "gi"),
    ("r.LumenScene.Radiosity.HemisphereProbeResolution", "GlobalIlluminationQuality", "Lumen Radiosity Probe Resolution", 2, 3, True, "gi"),
    ("r.SSGI.Quality", "GlobalIlluminationQuality", "Screen-Space GI Quality (SSGI mode only)", 1, 4, True, "gi"),
''')

# 3 ── power-of-two snapping for the downsample factor (32 or 64)
sub("pow2 keys",
    'POW2_KEYS = {"r.Shadow.MaxResolution", "r.Shadow.MaxCSMResolution", "r.TranslucencyLightingVolumeDim"}',
    'POW2_KEYS = {"r.Shadow.MaxResolution", "r.Shadow.MaxCSMResolution", "r.TranslucencyLightingVolumeDim",\n             "r.Lumen.ScreenProbeGather.DownsampleFactor"}')

# 4 ── GI policy block (registered BEFORE ALLOWED_CVARS is computed)
sub("gi block",
    'CVAR_LIMITS = {k: (lo, hi, is_int) for k, _g, _l, lo, hi, is_int, _c in CVAR_SPECS}\n',
    r'''CVAR_LIMITS = {k: (lo, hi, is_int) for k, _g, _l, lo, hi, is_int, _c in CVAR_SPECS}

# ── Global Illumination (opt-in) ──────────────────────────────────────────────
# gi.Write is a UI-only switch, not a cvar: 0 = leave the game's own GI alone
# (nothing is written), 1 = write the chosen GI method and its scalability cvars.
# r.DynamicGlobalIlluminationMethod is backed by a project setting, which can
# outrank Scalability.ini, so the stock scalability-priority gate
# r.Lumen.DiffuseIndirect.Allow is written with it (1 for Lumen, 0 for Off / SSGI).
GI_GROUP = "GlobalIlluminationQuality"
GI_WRITE_KEY = "gi.Write"
GI_METHOD_KEY = "r.DynamicGlobalIlluminationMethod"
GI_ALLOW_KEY = "r.Lumen.DiffuseIndirect.Allow"
GI_LUMEN_KEYS = ("r.LumenScene.Radiosity.ProbeSpacing", "r.Lumen.ScreenProbeGather.DownsampleFactor",
                 "r.LumenScene.Radiosity.HemisphereProbeResolution")
GI_SSGI_KEYS = ("r.SSGI.Quality",)
GI_DEFAULTS = {
    GI_METHOD_KEY: 1, "r.LumenScene.Radiosity.ProbeSpacing": 8,
    "r.Lumen.ScreenProbeGather.DownsampleFactor": 32,
    "r.LumenScene.Radiosity.HemisphereProbeResolution": 3, "r.SSGI.Quality": 3,
}
GROUP_KEYS[GI_GROUP].insert(0, GI_ALLOW_KEY)
CVAR_LIMITS[GI_ALLOW_KEY] = (0, 1, True)
GI_SPECS = [(GI_WRITE_KEY, "Write GI settings (0 = leave the game's GI alone)", 0, 1, True, "gi")]
SLIDER_VALUE_NAMES = {
    GI_WRITE_KEY: {0: "OFF - the game's own GI is left alone", 1: "ON - GI cvars are written"},
    GI_METHOD_KEY: {0: "Off", 1: "Lumen", 2: "Screen Space GI"},
}


def slider_value_name(key, val):
    try:
        name = SLIDER_VALUE_NAMES.get(key, {}).get(int(round(float(val))))
    except (TypeError, ValueError):
        name = None
    return f"  ({name})" if name else ""


def apply_gi_policy(values):
    """Return `values` with the right Global Illumination cvars for the chosen mode.
    Missing or odd GI values fall back to GI_DEFAULTS, so no caller can hit a KeyError."""
    out = {k: v for k, v in values.items() if k != GI_WRITE_KEY and k not in GROUP_KEYS[GI_GROUP]}
    try:
        write = int(round(float(values.get(GI_WRITE_KEY, 0)))) == 1
    except (TypeError, ValueError):
        write = False
    if not write:
        return out
    method = clamp_cvar(GI_METHOD_KEY, values.get(GI_METHOD_KEY, GI_DEFAULTS[GI_METHOD_KEY]), 0)
    out[GI_METHOD_KEY] = method
    out[GI_ALLOW_KEY] = 1 if method == 1 else 0
    wanted = GI_LUMEN_KEYS if method == 1 else (GI_SSGI_KEYS if method == 2 else ())
    for k in wanted:
        out[k] = clamp_cvar(k, values.get(k, GI_DEFAULTS[k]), 0)
    return out

''')

# 5 ── sliders: GI switch first, then the cvar sliders, then preview-only
sub("slider specs",
    'SLIDER_SPECS = [(k, l, lo, hi, ii, c) for k, _g, l, lo, hi, ii, c in CVAR_SPECS] + PREVIEW_SPECS',
    'SLIDER_SPECS = GI_SPECS + [(k, l, lo, hi, ii, c) for k, _g, l, lo, hi, ii, c in CVAR_SPECS] + PREVIEW_SPECS')

# 6 ── slider category (the UI only draws categories listed here)
sub("slider category",
    '    ("ref", "REFLECTIONS"),\n',
    '    ("ref", "REFLECTIONS"),\n    ("gi", "GLOBAL ILLUMINATION (OPT-IN, 8 GB SAFE)"),\n')

# 7 ── defaults for every preset / custom profile / override / reset path
sub("preset base",
    '''    "r.PostProcessAAQuality": 5, "r.TemporalAASamples": 8, "r.TSR.History.UpdateQuality": 3,
    # preview-only, neutral''',
    '''    "r.PostProcessAAQuality": 5, "r.TemporalAASamples": 8, "r.TSR.History.UpdateQuality": 3,
    # Global Illumination: OFF by default (gi.Write = 0), so existing presets behave exactly as before.
    "gi.Write": 0, "r.DynamicGlobalIlluminationMethod": 1, "r.LumenScene.Radiosity.ProbeSpacing": 8,
    "r.Lumen.ScreenProbeGather.DownsampleFactor": 32, "r.LumenScene.Radiosity.HemisphereProbeResolution": 3,
    "r.SSGI.Quality": 3,
    # preview-only, neutral''')

# 8 ── the generator applies the GI policy first
sub("generator",
    '''    """Generate only allowlisted cvars in their declared UE scalability group."""
    lines = [''',
    '''    """Generate only allowlisted cvars in their declared UE scalability group."""
    values = apply_gi_policy(values)
    lines = [''')

# 9 ── helpers for the dry-run report
sub("helpers",
    'def count_cvars(text):',
    '''def count_groups(text):
    """Distinct scalability groups actually present in generated text."""
    return len(set(re.findall(r"^\\[([A-Za-z]+)@\\d\\]$", text, re.M)))


def gi_summary(text):
    m = re.search(r"^r\\.DynamicGlobalIlluminationMethod=(\\d)$", text, re.M)
    if not m:
        return "not written (the game's own GI is left alone)"
    name = {0: "Off", 1: "Lumen", 2: "Screen Space GI"}.get(int(m.group(1)), "?")
    return f"{name} (r.DynamicGlobalIlluminationMethod={m.group(1)} + its scalability cvars)"


def count_cvars(text):''')

# 10 ── payload: the pseudo-slider gi.Write must reach the generator
sub("payload",
    'values = {key: self._slider_value(key) for key in self.slider_vars if key in CVAR_LIMITS}',
    'values = {key: self._slider_value(key) for key in self.slider_vars if key in CVAR_LIMITS or key == GI_WRITE_KEY}')

# 11 ── readable slider labels + accurate dry-run
sub("slider label",
    '''label_var.set(f"{cfg['lbl']}  [{cfg['min']} – {cfg['max']}]  →  {val}")''',
    '''label_var.set(f"{cfg['lbl']}  [{cfg['min']} – {cfg['max']}]  →  {val}{slider_value_name(key, val)}")''')
sub("dry run groups", 'x {len(GROUP_ORDER)} groups x 5 tiers', 'x {count_groups(text)} groups x 5 tiers')
sub("dry run gi line",
    r'''all clamped for {self.detected_vram} MB VRAM\nEngine.ini / GameUserSettings.ini: PROTECTED''',
    r'''all clamped for {self.detected_vram} MB VRAM\nGlobal Illumination: {gi_summary(text)}\nEngine.ini / GameUserSettings.ini: PROTECTED''')

# ── verify before touching the real file ─────────────────────────────────────
VERIFY = r'''
import importlib.util, re, sys
spec = importlib.util.spec_from_file_location("inj_check", sys.argv[1])
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
fails = []
def check(cond, msg):
    if not cond:
        fails.append(msg)

check(m.CONFIG_FILES == ("Scalability.ini",), "CONFIG_FILES must be only Scalability.ini")
check({"engine.ini", "gameusersettings.ini"} <= set(m.PROTECTED_FILES), "PROTECTED_FILES lost an entry")
try:
    m.CaffzyGraphicsProgInject._target_path(None, "Engine.ini")
    fails.append("_target_path no longer refuses Engine.ini")
except PermissionError:
    pass
POOL = 4864

def vals(preset, **over):
    data = {**m.PRESET_BASE, **m.FACTORY_PRESETS[preset], **over}
    data["r.Streaming.PoolSize"] = 4352
    return {k: v for k, v in data.items() if k in m.CVAR_LIMITS or k == m.GI_WRITE_KEY}

modes = 0
for name in m.FACTORY_PRESETS:
    t = m.build_scalability_text(vals(name), POOL, name)
    check(not m.validate_scalability_text(t, POOL), f"{name}: GI-off payload failed validation")
    check("GlobalIlluminationQuality" not in t and "DynamicGlobalIllumination" not in t, f"{name}: GI written while gi.Write=0")
    for method in (0, 1, 2):
        t = m.build_scalability_text(vals(name, **{"gi.Write": 1, m.GI_METHOD_KEY: method}), POOL, name)
        probs = m.validate_scalability_text(t, POOL)
        check(not probs, f"{name}: GI method {method} failed validation: {probs[:2]}")
        check(f"r.DynamicGlobalIlluminationMethod={method}" in t, f"{name}: method {method} not written")
        check(t.count("[GlobalIlluminationQuality@") == 5, f"{name}: GI group must appear at 5 tiers")
        allow = "1" if method == 1 else "0"
        check(f"r.Lumen.DiffuseIndirect.Allow={allow}" in t, f"{name}: Allow gate wrong for method {method}")
        check(("ProbeSpacing" in t) == (method == 1) and ("r.SSGI.Quality" in t) == (method == 2), f"{name}: wrong knobs for method {method}")
        modes += 1

# hostile / partial input never crashes and never leaves the safe range
t = m.build_scalability_text({"gi.Write": 1, m.GI_METHOD_KEY: 99, "r.LumenScene.Radiosity.ProbeSpacing": 1,
                              "r.Lumen.ScreenProbeGather.DownsampleFactor": 8}, POOL, "x")
check(not m.validate_scalability_text(t, POOL), "hostile GI values produced an invalid payload")
check("DynamicGlobalIlluminationMethod=2" in t, "method 99 should clamp to 2")
t = m.build_scalability_text({"gi.Write": 1, m.GI_METHOD_KEY: 1}, POOL, "x")
check("ProbeSpacing=8" in t and "DownsampleFactor=32" in t and "HemisphereProbeResolution=3" in t, "missing GI knobs must fall back to defaults")
check("DownsampleFactor=32" in m.build_scalability_text({"gi.Write": 1, m.GI_METHOD_KEY: 1, "r.Lumen.ScreenProbeGather.DownsampleFactor": 16}, POOL, "x"), "downsample must clamp up to 32 (never Epic)")
check("GlobalIlluminationQuality" not in m.build_scalability_text({"r.ShadowQuality": 4}, POOL, "x"), "old-style caller must get no GI")

# validator is NOT weakened
bad = "\n".join([m.MARKER, "[GlobalIlluminationQuality@3]", "r.Color.Saturation=7", "sg.ShadowQuality=2", "r.Gamma=2",
                 "r.LumenScene.Radiosity.ProbeSpacing=1", "r.Lumen.ScreenProbeGather.DownsampleFactor=8"])
probs = m.validate_scalability_text(bad, POOL)
check(len(probs) >= 5, f"validator should reject all 5 bad lines, found {len(probs)}")
wrong_group = "\n".join([m.MARKER, "[ShadowQuality@3]", "r.DynamicGlobalIlluminationMethod=1"])
check(m.validate_scalability_text(wrong_group, POOL), "GI cvar in the wrong group must be rejected")
check(m.FORBIDDEN_CVAR_RE.match("r.Color.Saturation") and m.FORBIDDEN_CVAR_RE.match("sg.ShadowQuality"), "FORBIDDEN_CVAR_RE weakened")
check(not any(m.FORBIDDEN_CVAR_RE.match(k) for k in m.GROUP_KEYS["GlobalIlluminationQuality"]), "a GI cvar matches the forbidden pattern")
check("gi.Write" in m.PRESET_BASE and all(k in m.PRESET_BASE for k in m.GROUP_KEYS["GlobalIlluminationQuality"] if k != m.GI_ALLOW_KEY), "PRESET_BASE missing GI defaults")
check(any(c == "gi" for c, _ in m.SLIDER_CATEGORIES) and {k for k, *_r in m.SLIDER_SPECS if _r[-1] == "gi"} >= {"gi.Write", m.GI_METHOD_KEY}, "GI sliders not registered in the UI tables")
print("VERIFY-OK" if not fails else "VERIFY-FAIL")
for f in fails:
    print(" -", f)
print(f"checked {len(m.FACTORY_PRESETS)} presets, {modes} GI mode payloads")
sys.exit(0 if not fails else 1)
'''

work = tempfile.mkdtemp(prefix="gi_patch_")
patched = os.path.join(work, "patched_check.py")
with open(patched, "w", encoding="utf-8") as f:
    f.write(text)
try:
    py_compile.compile(patched, cfile=os.path.join(work, "p.pyc"), doraise=True)
    ast.parse(text)
except (py_compile.PyCompileError, SyntaxError) as exc:
    sys.exit(f"ERROR: patched file does not compile, nothing changed:\n{exc}")
print("py_compile + AST: OK")

fake_home = os.path.join(work, "home")
os.makedirs(fake_home)
res = subprocess.run([sys.executable, "-c", VERIFY, patched], capture_output=True, text=True,
                     env=dict(os.environ, HOME=fake_home), timeout=60)
print((res.stdout + res.stderr).strip())
if res.returncode != 0:
    shutil.rmtree(work, ignore_errors=True)
    sys.exit("ERROR: payload/validation check failed, nothing changed.")

if CHECK_ONLY:
    shutil.rmtree(work, ignore_errors=True)
    print("--check: all good, no file written.")
    sys.exit(0)

backup = f"{target}.bak-gi-{datetime.now().strftime('%Y%m%d_%H%M%S')}"
shutil.copy2(target, backup)
tmp = target + ".gi-tmp"
with open(tmp, "w", encoding="utf-8") as f:
    f.write(text)
os.replace(tmp, target)
shutil.rmtree(work, ignore_errors=True)
print(f"Backup:  {backup}")
print(f"Patched: {target}")
print("Done. Restart the app: Tuning tab -> GLOBAL ILLUMINATION. GI stays OFF (nothing written) until you set 'Write GI settings' to 1.")
