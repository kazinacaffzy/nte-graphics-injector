
#!/usr/bin/env python3
"""Conservative Lumen-only patcher for Caffzy Graphics Prog Inject."""

from pathlib import Path
from datetime import datetime
import os
import re
import shutil
import subprocess
import sys
import tempfile

SOURCE = Path("nte_graphics_injector.py")
BACKUP_SUFFIX = datetime.now().strftime("%Y%m%d_%H%M%S_%f")

def abort(message):
    raise SystemExit("PATCH ABORTED: " + message)

def replace_method(source, name, replacement):
    signature = f"    def {name}("
    start = source.find(signature)
    if start < 0:
        abort(f"Could not find method {name}")

    next_method = re.search(
        r"^    def [A-Za-z_]\w*\(",
        source[start + len(signature):],
        re.MULTILINE,
    )
    end = (
        start + len(signature) + next_method.start()
        if next_method else len(source)
    )
    return source[:start] + replacement.rstrip() + "\n\n" + source[end:]

def replace_module_function(source, name, replacement):
    signature = f"def {name}("
    start = source.find(signature)
    if start < 0:
        abort(f"Could not find module function {name}")

    next_function = re.search(
        r"^(?:def [A-Za-z_]\w*\(|if __name__\s*==)",
        source[start + len(signature):],
        re.MULTILINE,
    )
    end = (
        start + len(signature) + next_function.start()
        if next_function else len(source)
    )
    return source[:start] + replacement.rstrip() + "\n\n" + source[end:]

def replace_once(source, old, new, label):
    count = source.count(old)
    if count != 1:
        abort(f"Expected exactly one occurrence of {label}; found {count}")
    return source.replace(old, new, 1)

def main():
    if not SOURCE.is_file():
        abort(f"{SOURCE} not found. Run this from ~/nte-graphics-injector")

    original = SOURCE.read_text(encoding="utf-8")

    required = [
        'CONFIG_FILES = ("Engine.ini",)',
        'PROTECTED_FILES = ("gameusersettings.ini", "scalability.ini")',
        'def merge_lumen_config(existing_text, payload):',
        'def build_lumen_only_payload(values=None, profile_name=""):',
        'def execute_live_injection(self):',
        'def _purge_scalability(self):',
        'def backup_original_configs(self):',
    ]
    for item in required:
        if item not in original:
            abort("Source does not match expected version: " + item)

    patched = original

    patched = replace_method(patched, "backup_original_configs", '''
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
''')

    patched = replace_method(patched, "execute_dry_run", '''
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
            f"Target config folder exists: {path_ok}\\n{config_dir}\\n\\n"
            f"Profile: {self.selected_profile.get()}\\n"
            f"Engine.ini exists: {exists}\\n"
            f"Lumen payload: {count_cvars(payload)} cvars, "
            f"{len(payload.splitlines())} lines\\n"
            "Scalability.ini and GameUserSettings.ini: PROTECTED\\n"
            f"Game process: {game_note}\\n\\n"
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
''')

    patched = replace_method(patched, "execute_live_injection", '''
    def execute_live_injection(self):
        config_dir = self._config_dir()
        if not os.path.isdir(config_dir):
            self.status_label.config(text="DEPLOYMENT FAILURE: Target path invalid", fg="red")
            self.write_log_message(f"CRITICAL: Path validation failed -> {config_dir}")
            self._dialog_error(
                "IO Routing Fault",
                f"Config path invalid:\\n{config_dir}\\n\\n"
                "Launch the game once, close it, then reopen this app."
            )
            return False

        if not self._confirm_game_closed("injection"):
            self.status_label.config(text="Injection cancelled - close NTE first", fg=THEME["warn"])
            return False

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
                    with open(target, encoding="utf-8", errors="replace") as source_file:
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
                f"Preset: {preset}\\n\\n"
                f"Engine.ini: {count_cvars(payload)} Lumen cvars, "
                f"{size} bytes ({lock_note})\\n"
                "Scalability.ini / GameUserSettings.ini: untouched\\n"
                "No display or colour settings were applied.\\n\\n"
                "Launch the game to test."
            )
            return True

        except Exception as err:
            self.status_label.config(text="System Fault during write operations", fg="red")
            self.write_log_message(f"CRITICAL INJECTION EXCEPTION: {err}")
            self._dialog_error("Execution Fault", str(err))
            return False
''')

    patched = replace_method(patched, "execute_factory_purge", '''
    def execute_factory_purge(self):
        """Compatibility entry point; removes only this injector's Lumen block."""
        return self._purge_scalability()
''')

    patched = replace_method(patched, "_purge_scalability", '''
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

            with open(target, encoding="utf-8", errors="replace") as source_file:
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

            if cleaned_text.strip():
                self._write_text_atomic("Engine.ini", cleaned_text)
                if not self._verify_write("Engine.ini", cleaned_text):
                    raise OSError("Engine.ini purge verification failed")
                result = "Removed the injector's Lumen block. Other content preserved."
            else:
                os.chmod(target, RW_MODE)
                os.remove(target)
                result = "Removed the injector-created Engine.ini file."

            self.status_label.config(text="LUMEN PURGE COMPLETE", fg=THEME["warn"])
            self.write_log_message("PURGE VERIFIED: only the marked Lumen block was removed")
            self._dialog_info("Lumen Purge Complete", result)
            return True

        except Exception as err:
            self.status_label.config(text="Purge Operation Failed", fg="red")
            self.write_log_message(f"PURGE ERROR: {err}")
            self._dialog_error("Purge Fault", str(err))
            return False
''')

    patched = replace_module_function(patched, "merge_lumen_config", '''
def merge_lumen_config(existing_text, payload):
    """Remove prior managed blocks and append one new block, preserving other lines."""
    begin = MARKER
    end = "; END CAFFZY LUMEN OVERRIDES"
    lines = existing_text.splitlines(keepends=True)
    kept = []
    i = 0

    while i < len(lines):
        content = lines[i].rstrip("\\r\\n")
        if content.lstrip().startswith(begin):
            end_index = None
            for j in range(i + 1, len(lines)):
                if lines[j].rstrip("\\r\\n").strip() == end:
                    end_index = j
                    break
            if end_index is None:
                raise ValueError(
                    "A Lumen start marker has no matching end marker. "
                    "No file was changed."
                )
            i = end_index + 1
            continue

        if content.strip() == end:
            raise ValueError(
                "A Lumen end marker exists without a start marker. "
                "No file was changed."
            )

        kept.append(lines[i])
        i += 1

    preserved = "".join(kept)
    managed = payload.strip("\\r\\n")
    if not managed:
        return preserved

    newline = "\\r\\n" if "\\r\\n" in existing_text else "\\n"
    managed = managed.replace("\\r\\n", "\\n").replace("\\n", newline)

    if preserved:
        if not preserved.endswith(("\\n", "\\r")):
            preserved += newline
        if not preserved.endswith(newline + newline):
            preserved += newline

    return preserved + managed + newline
''')

    # Correct stale top-level and GUI descriptions.
    replacements = [
        (
            "# Scalability.ini is the ONLY file this tool writes, backs up or restores.",
            "# Engine.ini is the only file this tool writes, backs up or restores."
        ),
        (
            "# Engine.ini and GameUserSettings.ini are encoded and rewritten by the game",
            "# Scalability.ini and GameUserSettings.ini are protected and never written"
        ),
        (
            '"FILE-ONLY MODE: no DLL hooks, no WINEDLLOVERRIDES, no debuggers. Only Scalability.ini is ever written."',
            '"FILE-ONLY MODE: no DLL hooks, no WINEDLLOVERRIDES, no debuggers. Only Engine.ini is ever written."'
        ),
        (
            '"PROTECTED: Engine.ini and GameUserSettings.ini are game-managed (encoded) and never written, chmod\'d, backed up over or purged."',
            '"PROTECTED: Scalability.ini and GameUserSettings.ini are never written, chmod\'d, backed up over or purged."'
        ),
        (
            "IMPORTANT: Close NTE before injecting. Only Scalability.ini is written (same values at every tier, clamped for 8 GB VRAM). Engine.ini and GameUserSettings.ini are game-managed and never touched, so your in-game brightness & saturation stay exactly as set.",
            "IMPORTANT: Close NTE before injecting. Only the Lumen settings block in Engine.ini is changed. Scalability.ini and GameUserSettings.ini are never touched."
        ),
        (
            "Lock Scalability.ini read-only after injecting",
            "Lock Engine.ini read-only after injecting"
        ),
        (
            "Scalability.ini is read when the game starts",
            "Engine.ini is read when the game starts"
        ),
    ]

    for old, new in replacements:
        if old in patched:
            patched = patched.replace(old, new)
        else:
            print("NOTE: Optional description not found:", old[:75])

    if patched == original:
        abort("No changes were produced")

    # Compile the patched source before touching the real file.
    with tempfile.TemporaryDirectory(prefix="nte_lumen_patch_") as tmpdir:
        candidate = Path(tmpdir) / SOURCE.name
        candidate.write_text(patched, encoding="utf-8")
        check = subprocess.run(
            [sys.executable, "-m", "py_compile", str(candidate)],
            capture_output=True,
            text=True,
        )
        if check.returncode:
            abort("Patched source failed py_compile:\n" + check.stderr)

    # Additional static safety checks.
    if 'CONFIG_FILES = ("Engine.ini",)' not in patched:
        abort("CONFIG_FILES changed unexpectedly")
    if 'PROTECTED_FILES = ("gameusersettings.ini", "scalability.ini")' not in patched:
        abort("Protected-file list changed unexpectedly")
    purge_start = patched.index("    def _purge_scalability(self):")
    purge_end = patched.find("\n    def ", purge_start + 10)
    purge_code = patched[purge_start:purge_end if purge_end >= 0 else len(patched)]
    if "_restore_atomic(" in purge_code or ".original" in purge_code:
        abort("Purge still contains an archival restore path")
    if "merge_lumen_config(existing_text, payload)" not in patched:
        abort("Injection merge path check failed")

    backup = SOURCE.with_name(SOURCE.name + ".pre_lumen_patch_" + BACKUP_SUFFIX)
    shutil.copy2(SOURCE, backup)

    # Atomic replacement of the application source.
    temp_source = SOURCE.with_name(SOURCE.name + ".patch_tmp")
    try:
        temp_source.write_text(patched, encoding="utf-8")
        os.chmod(temp_source, SOURCE.stat().st_mode & 0o777)
        os.replace(temp_source, SOURCE)
    except Exception:
        try:
            temp_source.unlink()
        except OSError:
            pass
        abort("Could not atomically replace source; original backup is " + str(backup))

    # Verify the installed file once more.
    verify = subprocess.run(
        [sys.executable, "-m", "py_compile", str(SOURCE)],
        capture_output=True,
        text=True,
    )
    if verify.returncode:
        shutil.copy2(backup, SOURCE)
        abort("Installed file failed compilation; original source restored.\n" + verify.stderr)

    print("PATCH APPLIED AND PYTHON SYNTAX VERIFIED.")
    print("Application backup:", backup)
    print("Patched application:", SOURCE.resolve())
    print("No game configuration files were changed.")
    print("Do not use INJECT or PURGE until the remaining runtime checks are reviewed.")

if __name__ == "__main__":
    main()
