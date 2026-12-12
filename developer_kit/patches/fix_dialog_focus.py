from pathlib import Path
from datetime import datetime
import shutil
import re
import py_compile
import sys

target = Path("nte_graphics_injector.py")

if not target.is_file():
    sys.exit("Injector script not found.")

source = target.read_text(encoding="utf-8")

# Match every Tkinter open-file dialog, regardless of indentation
pattern = re.compile(
    r'(?m)^([ \t]*)path = filedialog\.askopenfilename\('
)

matches = list(pattern.finditer(source))

if not matches:
    sys.exit("No matching file-picker calls found.")

patched = 0

for match in reversed(matches):
    indent = match.group(1)
    start = match.start()
    opening = match.end()

    # Find the end of this call, respecting nested parentheses and strings.
    depth = 1
    quote = None
    escaped = False
    end = opening

    while end < len(source) and depth:
        char = source[end]

        if quote:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote:
                quote = None
        elif char in ("'", '"'):
            quote = char
        elif char == "(":
            depth += 1
        elif char == ")":
            depth -= 1

        end += 1

    if depth:
        sys.exit("Could not safely identify a dialog call.")

    call = source[opening:end - 1]

    if "parent=self.root" in call:
        continue

    # Add the parent argument without changing existing arguments.
    new_call = (
        source[start:opening]
        + "\n"
        + indent + "    parent=self.root,"
        + call
        + ")"
    )

    focus = (
        indent + "self.root.lift()\n"
        + indent + "self.root.update_idletasks()\n"
    )

    source = source[:start] + focus + new_call + source[end:]
    patched += 1

if not patched:
    sys.exit("No dialogs needed patching.")

backup = target.with_name(
    target.name + ".backup_" +
    datetime.now().strftime("%Y%m%d_%H%M%S")
)

shutil.copy2(target, backup)
target.write_text(source, encoding="utf-8")

try:
    py_compile.compile(str(target), doraise=True)
except Exception as exc:
    shutil.copy2(backup, target)
    sys.exit(f"Syntax check failed; original restored: {exc}")

print("DIALOG FOCUS PATCH SUCCESSFUL")
print("Dialogs patched:", patched)
print("Backup:", backup)
print("Python syntax: PASS")
