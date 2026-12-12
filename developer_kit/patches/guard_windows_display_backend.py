
from pathlib import Path
from datetime import datetime
import os
import shutil
import tempfile
import py_compile

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "nte_graphics_injector.py"


def replace_once(source, old, new, label):
    count = source.count(old)
    if count != 1:
        raise SystemExit(
            f"ABORT: {label}: expected exactly 1 match, found {count}"
        )
    return source.replace(old, new, 1)


s = SOURCE.read_text(encoding="utf-8")

# Block Linux-only display commands on Windows.
s = replace_once(
    s,
    '''def run_external(argv, timeout=DISPLAY_TIMEOUT_S):
    """Run one external command with a hard timeout. No shell, no stdin."""
    env = dict(os.environ, LC_ALL="C.UTF-8", LANG="C.UTF-8")''',
    '''def run_external(argv, timeout=DISPLAY_TIMEOUT_S):
    """Run one external command with a hard timeout. No shell, no stdin."""
    exe = os.path.basename(str(argv[0])).lower() if argv else ""
    if os.name == "nt" and exe in {"ddcutil", "kscreen-doctor"}:
        return {
            "ok": False, "rc": None, "out": "",
            "err": f"{exe} is only available in the Linux display backend.",
            "missing": False, "timeout": False,
        }
    env = dict(os.environ, LC_ALL="C.UTF-8", LANG="C.UTF-8")''',
    "external command guard",
)

# Worker-level guards provide clear status messages.
s = replace_once(
    s,
    '''def display_detect_work():
    monitors, problem = ddc_detect()''',
    '''def display_detect_work():
    if os.name == "nt":
        message = "DDC/CI monitor controls are not available on Windows yet."
        return {
            "monitors": [], "status": message, "level": "warn",
            "log": [f"DISPLAY/DDC: {message}"],
        }
    monitors, problem = ddc_detect()''',
    "display detect guard",
)

s = replace_once(
    s,
    '''def display_probe_work(sel, with_caps):
    data = ddc_read(sel, want_caps=with_caps)''',
    '''def display_probe_work(sel, with_caps):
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
    data = ddc_read(sel, want_caps=with_caps)''',
    "display probe guard",
)

s = replace_once(
    s,
    '''    log, current, level = [], {}, "ok"
    state = load_display_state()''',
    '''    if os.name == "nt":
        message = (
            "DDC/CI and KDE display hardware changes are not available "
            "on Windows yet. Saved baselines were left untouched."
        )
        return {
            "status": message, "level": "warn",
            "log": [f"DISPLAY: {message}"], "current": {},
        }
    log, current, level = [], {}, "ok"
    state = load_display_state()''',
    "display apply worker guard",
)

s = replace_once(
    s,
    '''    log, level = [], "ok"
    state = load_display_state()''',
    '''    if os.name == "nt":
        message = (
            "Display hardware restore is not available on Windows yet. "
            "Saved baselines were left untouched."
        )
        return {
            "status": message, "level": "warn",
            "log": [f"DISPLAY: {message}"], "current": {},
        }
    log, level = [], "ok"
    state = load_display_state()''',
    "display revert worker guard",
)

# Protect direct subprocess calls which bypass run_external().
s = replace_once(
    s,
    '''    def _query_bus_gain_maxes(self, bus):
        import re, subprocess
        maxes = {"0x16": 100, "0x18": 100, "0x1a": 100}
        try:''',
    '''    def _query_bus_gain_maxes(self, bus):
        import re, subprocess
        maxes = {"0x16": 100, "0x18": 100, "0x1a": 100}
        if os.name == "nt":
            return maxes
        try:''',
    "direct DDC gain query",
)

s = replace_once(
    s,
    '''    def _apply_standalone_screen_temp(self, kelvin):
        import subprocess, threading''',
    '''    def _apply_standalone_screen_temp(self, kelvin):
        if os.name == "nt":
            if hasattr(self, "display_status_label"):
                self._set_label(
                    self.display_status_label,
                    "Screen temperature hardware control is not available on Windows yet.",
                    "warn",
                )
            return
        import subprocess, threading''',
    "screen temperature guard",
)

# Restore saved profile values in the UI, but do not apply hardware changes.
s = replace_once(
    s,
    '''        self._restore_display_profile(profile_data)
        auto_var = getattr(self, "display_auto_profile_var", None)''',
    '''        self._restore_display_profile(profile_data)
        if os.name == "nt":
            return
        auto_var = getattr(self, "display_auto_profile_var", None)''',
    "profile display restore",
)

s = replace_once(
    s,
    '''    def _maybe_run_display_on_inject(self):
        auto_var = getattr(self, "display_auto_profile_var", None)''',
    '''    def _maybe_run_display_on_inject(self):
        if os.name == "nt":
            return
        auto_var = getattr(self, "display_auto_profile_var", None)''',
    "automatic inject display",
)

s = replace_once(
    s,
    '''    def _maybe_run_display_on_purge(self):
        # Purge is the natural rollback point for any hardware adjustments''',
    '''    def _maybe_run_display_on_purge(self):
        if os.name == "nt":
            return
        # Purge is the natural rollback point for any hardware adjustments''',
    "automatic purge display",
)

# Prevent the KDE ICC hardware application path on Windows.
s = replace_once(
    s,
    '''    def _apply_profile_icc_now(self, prof):
        path = self._profile_icc_path(prof)''',
    '''    def _apply_profile_icc_now(self, prof):
        if os.name == "nt":
            self.write_log_message(
                "WARNING: Native Windows ICC hardware application is not "
                "implemented yet; profile settings remain available."
            )
            return
        path = self._profile_icc_path(prof)''',
    "profile ICC apply",
)

s = replace_once(
    s,
    '''    def trigger_kde_refresh(self):
        self._set_label(self.display_status_label, "Querying KDE Plasma outputs via kscreen-doctor...", "info")''',
    '''    def trigger_kde_refresh(self):
        if os.name == "nt":
            self._set_label(
                self.display_status_label,
                "KDE ICC output controls are not available on Windows yet.",
                "warn",
            )
            return
        self._set_label(self.display_status_label, "Querying KDE Plasma outputs via kscreen-doctor...", "info")''',
    "KDE output refresh",
)

# Explain the current Windows limitation in the display tab.
notice = '''        self._display_note(page, "External monitor and compositor adjustments only. Nothing here touches Scalability.ini, Engine.ini or GameUserSettings.ini, and nothing runs until you press a button or switch on the inject/purge toggle at the bottom.")'''

s = replace_once(
    s,
    notice,
    notice + '''
        if os.name == "nt":
            self._display_note(
                page,
                "Windows: DDC/CI and KDE ICC hardware controls are disabled. "
                "Profile display settings and ICC file selection remain "
                "available; native Windows display support is not implemented yet.",
                fg=THEME["warn"],
            )''',
    "Windows display tab notice",
)

# Validate the entire proposed source before creating a backup or writing it.
compile(s, str(SOURCE), "exec")

backup = SOURCE.with_name(
    SOURCE.name + ".bak-windows-display-" +
    datetime.now().strftime("%Y%m%d-%H%M%S")
)
shutil.copy2(SOURCE, backup)

fd, temp_name = tempfile.mkstemp(
    prefix=SOURCE.name + ".",
    suffix=".tmp",
    dir=str(ROOT),
)

try:
    with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
        handle.write(s)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temp_name, SOURCE)
except Exception:
    try:
        os.unlink(temp_name)
    except OSError:
        pass
    raise

try:
    py_compile.compile(str(SOURCE), doraise=True)
except Exception:
    shutil.copy2(backup, SOURCE)
    raise SystemExit(
        f"Written-file compilation failed; original source restored from {backup}"
    )

print("Windows display safety patch applied.")
print(f"Backup: {backup.name}")
print("In-memory compilation: PASS")
print("Written-file compilation: PASS")
print("Linux display command paths remain enabled.")
print("Windows hardware operations are blocked; profile editing remains available.")
