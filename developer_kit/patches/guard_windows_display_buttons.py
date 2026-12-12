from pathlib import Path
from datetime import datetime
import os
import py_compile
import tempfile

path = Path("nte_graphics_injector.py")
source = path.read_text()

old_btn = '''    def _display_btn(self, parent, text, command, fg=None):
        btn = tk.Button(parent, text=text, command=command, bg=THEME["field"], fg=fg or THEME["info"], font=("Arial", 8, "bold"), relief="flat", bd=0, padx=8, pady=3, activebackground=THEME["accent"], activeforeground="white", disabledforeground="#555555")
        self._display_buttons.append(btn)
        return btn
'''

new_btn = '''    def _display_btn(self, parent, text, command, fg=None):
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
'''

old_busy = '''    def _set_display_busy(self, busy):
        self._display_busy = bool(busy)
        state = "disabled" if self._display_busy else "normal"
        for btn in getattr(self, "_display_buttons", []):
            try:
                btn.config(state=state)
            except tk.TclError:
                pass
'''

new_busy = '''    def _set_display_busy(self, busy):
        self._display_busy = bool(busy)
        for btn in getattr(self, "_display_buttons", []):
            try:
                unavailable = os.name == "nt" and getattr(btn, "_nte_hardware_only", False)
                state = "disabled" if self._display_busy or unavailable else "normal"
                btn.config(state=state)
            except tk.TclError:
                pass
'''

if source.count(old_btn) != 1:
    raise SystemExit("ABORT: _display_btn source did not match exactly once.")
if source.count(old_busy) != 1:
    raise SystemExit("ABORT: _set_display_busy source did not match exactly once.")

updated = source.replace(old_btn, new_btn, 1).replace(old_busy, new_busy, 1)
compile(updated, str(path), "exec")

backup = path.with_name(
    path.name + ".bak-windows-display-buttons-" +
    datetime.now().strftime("%Y%m%d-%H%M%S")
)
backup.write_text(source)

fd, temp_name = tempfile.mkstemp(
    prefix=path.name + ".", suffix=".tmp", dir=str(path.parent)
)
try:
    with os.fdopen(fd, "w") as f:
        f.write(updated)
    os.replace(temp_name, path)
except Exception:
    try:
        os.unlink(temp_name)
    except FileNotFoundError:
        pass
    raise

try:
    py_compile.compile(str(path), doraise=True)
except Exception:
    path.write_text(source)
    raise

print("Windows display button patch applied.")
print(f"Backup: {backup}")
print("In-memory compilation: PASS")
print("Written-file compilation: PASS")
print("Hardware-only buttons will remain disabled on Windows.")
print("Profile editing, ICC browsing, and reset controls remain available.")
