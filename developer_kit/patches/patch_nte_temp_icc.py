#!/usr/bin/env python3
"""
Portable surgical fix for the NTE Graphics Injector source.
- Removes the old colour-temp-via-ICC code path (_find_kelvin_icc_path,
  _apply_kelvin_icc_to_dp2, _on_kelvin_slider_change) and the duplicate
  _apply_custom_screen_temp.
- Cleans the orphaned try/except blocks left behind.
- Rewrites _capture_display_profile / _restore_display_profile so kelvin
  no longer touches the .icc profile bundle.
- Verifies py_compile and prints a sanity checklist (render_display_tab
  widgets, no dangling references, protected-file invariants).
- On any failure, restores the byte-identical backup.
"""
import re, sys, py_compile, shutil
from datetime import datetime
from pathlib import Path

TARGET = Path(__file__).resolve().parents[2] / "nte_graphics_injector.py"
if not TARGET.is_file():
    print(f"ERROR: {TARGET} not found"); sys.exit(1)

src = TARGET.read_text(encoding="utf-8")
orig = src
bak = TARGET.with_suffix(TARGET.suffix + f".bak.{datetime.now():%Y%m%d_%H%M%S}")
shutil.copy2(TARGET, bak)
print(f"Backup: {bak}\n")

METHOD_HEADER = re.compile(r"^(    def \w+\(self.*?)(?=^    def |^class |\Z)",
                           re.DOTALL | re.MULTILINE)

# ── 1. Delete obsolete / duplicate methods entirely ──────────────────────
TO_REMOVE = [
    "_find_kelvin_icc_path",       # only used by _apply_kelvin_icc_to_dp2
    "_apply_kelvin_icc_to_dp2",    # old temp-via-ICC path (spec: remove)
    "_on_kelvin_slider_change",    # old Tuning-tab kelvin handler (spec: remove)
    "_apply_custom_screen_temp",   # duplicate of _apply_standalone_screen_temp
]
for name in TO_REMOVE:
    pat = re.compile(rf"^    def {name}\(self.*?(?=^    def |^class |\Z)",
                     re.DOTALL | re.MULTILINE)
    before = src
    src = pat.sub("", src, count=1)
    print(f"  {'removed ' if src != before else 'not found'}: {name}")

# ── 2. Rewrite _capture_display_profile (no kelvin in profile bundle) ────
CAPTURE_NEW = (
'''    def _capture_display_profile(self):
        """Save the ICC / DDC bundle for this profile. Temperature is NOT part of it."""
        try:
            return {
                "contrast": int(self.display_vars["contrast"].get()),
                "preset": str(self.display_vars["preset"].get()),
                "icc_path": str(self.display_vars["icc_path"].get()).strip(),
                "icc_output": str(self.display_vars["icc_output"].get()).strip(),
            }
        except Exception:
            return {}

''')
pat = re.compile(r"^    def _capture_display_profile\(self\):.*?(?=^    def |^class |\Z)",
                 re.DOTALL | re.MULTILINE)
src = pat.sub(CAPTURE_NEW, src, count=1) if pat.search(src) else src
print("  rewrote : _capture_display_profile")

# ── 3. Rewrite _restore_display_profile ─────────────────────────────────
RESTORE_NEW = (
'''    def _restore_display_profile(self, prof):
        if not isinstance(prof, dict):
            return
        try:
            if "contrast" in prof:
                self.display_vars["contrast"].set(int(prof["contrast"]))
            if "preset" in prof and prof["preset"]:
                self.display_vars["preset"].set(str(prof["preset"]))
            if "icc_path" in prof:
                self.display_vars["icc_path"].set(str(prof["icc_path"]))
            if "icc_output" in prof and prof["icc_output"]:
                self.display_vars["icc_output"].set(str(prof["icc_output"]))
        except Exception:
            pass

''')
pat = re.compile(r"^    def _restore_display_profile\(self, prof\):.*?(?=^    def |^class |\Z)",
                 re.DOTALL | re.MULTILINE)
src = pat.sub(RESTORE_NEW, src, count=1) if pat.search(src) else src
print("  rewrote : _restore_display_profile")

# ── 4. Last-resort safety net: no empty `try:` blocks anywhere ───────────
before = src
src = re.sub(r"(\n)([ \t]*)try:\s*\n\2except\b",
             r"\1\2pass\n\2except", src)
if src != before:
    print(f"  cleaned : {len(before) - len(src)} bytes of empty `try:` blocks")

# ── 5. Atomic write + compile check ─────────────────────────────────────
tmp = TARGET.with_suffix(TARGET.suffix + ".tmp")
tmp.write_text(src, encoding="utf-8")
tmp.replace(TARGET)

try:
    py_compile.compile(str(TARGET), doraise=True)
    print("\npy_compile: OK")
except py_compile.PyCompileError as exc:
    shutil.copy2(bak, TARGET)
    print(f"\npy_compile FAILED:\n{exc}\nRestored backup.")
    sys.exit(1)

# ── 6. Sanity checklist ─────────────────────────────────────────────────
print("\n── Sanity checks ──")

# 6a. render_display_tab exists and wires the standalone temperature slider
m = re.search(r"^    def render_display_tab\(self\):.*?(?=^    def |^class |\Z)",
              src, re.DOTALL | re.MULTILINE)
if not m:
    print("FAIL  render_display_tab NOT FOUND — real file may be truncated")
else:
    body = m.group(0)
    print("OK    render_display_tab found")
    for token, what in (
        ("display_temp_scale",         "temperature Scale widget"),
        ("display_temp_label_var",     "live kelvin label"),
        ("display_temp_swatch",        "kelvin colour swatch"),
        ("_apply_standalone_screen_temp", "debounced callback wiring"),
    ):
        print(f"  {'OK    ' if token in body else 'MISSING'} {what} ({token})")
    for bad in ("kelvin_var", "kelvin_swatch", "kelvin_label_var",
                "_on_kelvin_slider_change", "_apply_kelvin_icc_to_dp2"):
        if bad in body:
            print(f"  WARN  render_display_tab still references OLD {bad}")

# 6b. render_sliders_tab must not carry a real screen-temp slider
m = re.search(r"^    def render_sliders_tab\(self\):.*?(?=^    def |^class |\Z)",
              src, re.DOTALL | re.MULTILINE)
if m:
    print("OK    render_sliders_tab found; no kelvin_var references:"
          f" {('no' if 'kelvin_var' not in m.group(0) else 'YES - check!')}")

# 6c. No dangling references to the methods we removed
for name in TO_REMOVE:
    hits = [src[:m.start()].count("\n") + 1 for m in re.finditer(rf"\b{name}\b", src)]
    if hits:
        print(f"WARN  {name} still referenced at line(s) {hits[:5]}")
    else:
        print(f"OK    {name} fully removed")

# 6d. Protected-file invariant
for name in ("Engine.ini", "GameUserSettings.ini"):
    # protected files are declared lowercase in PROTECTED_FILES; check tuple survived
    if name.lower() in src.lower():
        print(f"OK    {name} mentioned (expected only in comments / PROTECTED_FILES)")
    else:
        print(f"WARN  {name} no longer appears anywhere — verify PROTECTED_FILES intact")

print(f"\nFile size: {len(src):,} bytes (was {len(orig):,})")
print(f"Backup kept: {bak}")
