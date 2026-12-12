
from pathlib import Path
from datetime import datetime
import shutil
import py_compile
import sys

target = Path("nte_graphics_injector.py")
if not target.is_file():
    sys.exit("Injector script not found.")

source = target.read_text(encoding="utf-8")

def replace_once(old, new, description):
    global source
    count = source.count(old)
    if count != 1:
        sys.exit(
            f"Expected one occurrence of {description}; found {count}. "
            "No changes have been written."
        )
    source = source.replace(old, new, 1)

# Add optional drag-and-drop support.
replace_once(
    "from tkinter import filedialog, ttk\n",
    """from tkinter import filedialog, ttk

try:
    from tkinterdnd2 import DND_FILES, TkinterDnD
    HAS_DND = True
except ImportError:
    DND_FILES = None
    TkinterDnD = None
    HAS_DND = False
""",
    "Tkinter imports"
)

# Add the drop handler before the existing profile detail renderer.
replace_once(
    "    def _populate_profile_details(self, parent, prof):\n",
    '''    def _register_profile_drop_target(self, widget, prof):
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
''',
    "profile detail renderer"
)

# Register the existing inline screenshot preview canvas.
replace_once(
    '        canvas.pack(fill="x", pady=(0, 5))\n',
    '''        canvas.pack(fill="x", pady=(0, 5))
        self._register_profile_drop_target(canvas, prof)
        if HAS_DND:
            canvas.create_text(
                10, 172, anchor="sw",
                text="DROP AN IMAGE HERE TO ASSIGN IT TO THIS PROFILE",
                fill=THEME["info"], font=("Arial", 8, "bold")
            )
''',
    "profile preview canvas"
)

# Use the TkinterDnD root when the optional package is installed.
replace_once(
    "   app_window = tk.Tk()\n",
    "   app_window = TkinterDnD.Tk() if HAS_DND else tk.Tk()\n",
    "main application window"
)

backup = target.with_name(
    target.name + ".backup_" + datetime.now().strftime("%Y%m%d_%H%M%S")
)
shutil.copy2(target, backup)
target.write_text(source, encoding="utf-8")

try:
    py_compile.compile(str(target), doraise=True)
except Exception as exc:
    shutil.copy2(backup, target)
    sys.exit(f"Syntax check failed; original restored: {exc}")

print("DRAG-AND-DROP PATCH SUCCESSFUL")
print("Backup:", backup)
print("Python syntax: PASS")
print("Drag-and-drop available:", HAS_DND)
