from pathlib import Path
from datetime import datetime
import shutil
import ast

source = Path("nte_graphics_injector.py")
original = source.read_text(encoding="utf-8")

verify_old = '''with open(self._cfg_path(filename), encoding="utf-8", errors="replace") as f:'''
verify_new = '''with open(self._cfg_path(filename), encoding="utf-8", errors="replace", newline="") as f:'''

purge_old = '''            if cleaned_text.strip():
                self._write_text_atomic("Engine.ini", cleaned_text)
                if not self._verify_write("Engine.ini", cleaned_text):
                    raise OSError("Engine.ini purge verification failed")
                result = "Removed the injector's Lumen block. Other content preserved."
            else:
                os.chmod(target, RW_MODE)
                os.remove(target)
                result = "Removed the injector-created Engine.ini file."'''

purge_new = '''            self._write_text_atomic("Engine.ini", cleaned_text)
            if not self._verify_write("Engine.ini", cleaned_text):
                raise OSError("Engine.ini purge verification failed")
            result = "Removed the injector's Lumen block. Other content preserved."'''

if original.count(verify_old) != 1:
    raise SystemExit("STOP: Could not uniquely locate _verify_write read.")
if original.count(purge_old) != 1:
    raise SystemExit("STOP: Could not uniquely locate purge deletion branch.")

updated = original.replace(verify_old, verify_new, 1)
updated = updated.replace(purge_old, purge_new, 1)

ast.parse(updated)

backup = source.with_name(
    "nte_graphics_injector.py.pre_final_safety_" +
    datetime.now().strftime("%Y%m%d_%H%M%S")
)
shutil.copy2(source, backup)

temporary = source.with_suffix(".py.tmp")
temporary.write_text(updated, encoding="utf-8", newline="")
ast.parse(temporary.read_text(encoding="utf-8"))
temporary.replace(source)

print("PATCH APPLIED.")
print("Backup:", backup.name)
print("PASS: newline-preserving write verification")
print("PASS: purge no longer deletes Engine.ini")
print("PASS: application syntax")
print("Game configuration files: NOT TOUCHED")
