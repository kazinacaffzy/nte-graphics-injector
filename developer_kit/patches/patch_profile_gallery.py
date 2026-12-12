import ast
import shutil
from pathlib import Path
from datetime import datetime
import textwrap

target = Path("nte_graphics_injector.py")
source = target.read_text(encoding="utf-8")
tree = ast.parse(source)

# Find the class containing the Operating Profile methods.
owner = None
for node in ast.walk(tree):
    if isinstance(node, ast.ClassDef):
        names = {
            n.name for n in node.body
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
        }
        if "_populate_profile_details" in names and "_store_profile_screenshot" in names:
            owner = node
            break

if owner is None:
    raise SystemExit("Could not find the class containing the profile methods.")

def method_source(name, body):
    return textwrap.dedent(body).strip("\n") + "\n"

replacements = {
"_profile_gallery_paths": '''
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
            text=f"Screenshot not found:\\n{os.path.basename(path)}",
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
''',

"_store_profile_screenshot": '''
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
''',

"_populate_profile_details": '''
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
''',

"_pick_profile_screenshot": '''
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
''',

"_remove_profile_screenshot": '''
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
'''
}

# Build line replacements from the original AST.
lines = source.splitlines(keepends=True)
edits = []

for name, body in replacements.items():
    if name == "_profile_gallery_paths":
        continue

    nodes = [
        n for n in owner.body
        if isinstance(n, ast.FunctionDef) and n.name == name
    ]

    if name in ("_remove_profile_screenshot", "_pick_profile_screenshot"):
        if not nodes:
            raise SystemExit(f"Could not find {name} method.")
    elif len(nodes) != 1:
        raise SystemExit(
            f"Expected one {name} method, found {len(nodes)}."
        )

    new_text = method_source(name, body)
    for node in nodes:
        start = node.lineno - 1
        end = node.end_lineno
        indent = " " * node.col_offset
        indented = "".join(
            indent + line if line.strip() else line
            for line in new_text.splitlines(keepends=True)
        )
        edits.append((start, end, indented))

# Add the gallery helper methods before _store_profile_screenshot.
helper_text = replacements["_profile_gallery_paths"]
helper_node = next(
    n for n in owner.body
    if isinstance(n, ast.FunctionDef) and n.name == "_store_profile_screenshot"
)
helper_start = helper_node.lineno - 1
helper_indent = " " * helper_node.col_offset
helper_text = "\n\n".join(
    textwrap.dedent(part).strip("\n")
    for part in helper_text.split("\n\n\n")
) + "\n\n"
helper_indented = "".join(
    helper_indent + line if line.strip() else line
    for line in helper_text.splitlines(keepends=True)
)
edits.append((helper_start, helper_start, helper_indented))

# Apply edits bottom-up so original line positions remain valid.
for start, end, replacement in sorted(edits, key=lambda item: item[0], reverse=True):
    lines[start:end] = [replacement]

updated = "".join(lines)
ast.parse(updated)

backup = target.with_name(
    target.name + ".backup_gallery_" + datetime.now().strftime("%Y%m%d_%H%M%S")
)
shutil.copy2(target, backup)
target.write_text(updated, encoding="utf-8")

print("Gallery patch applied.")
print(f"Backup: {backup}")
print("Old single-image paths are migrated automatically when profiles load.")
