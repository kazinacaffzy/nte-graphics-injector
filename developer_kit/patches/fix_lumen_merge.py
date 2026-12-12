
#!/usr/bin/env python3
"""Make Lumen injection reversible and test it before patching the app."""

import ast
import base64
import os
import re
import shutil
import subprocess
import sys
import textwrap
from datetime import datetime
from pathlib import Path

SOURCE = Path("nte_graphics_injector.py")
MARKER = "; Injected by Caffzy Graphics Prog Inject"
END = "; END CAFFZY LUMEN OVERRIDES"
SNAPSHOT_PREFIX = "; CAFFZY-BASELINE:"

def abort(message):
    raise SystemExit("ABORTED: " + message)

NEW_FUNCTION = textwrap.dedent(r'''
def merge_lumen_config(existing_text, payload):
    """Reversibly replace managed Lumen CVars and restore exact original text."""
    import base64
    import re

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
            raise ValueError(
                "Malformed or duplicate Lumen markers. No file was changed."
            )

        start, finish = starts[0], ends[0]
        metadata = [
            line.strip()[len(snapshot_prefix):]
            for line in lines[start + 1:finish]
            if line.strip().startswith(snapshot_prefix)
        ]

        if not metadata:
            raise ValueError(
                "Existing Lumen block has no reversible original snapshot. "
                "No file was changed."
            )

        try:
            encoded = "".join(metadata)
            baseline = base64.b64decode(encoded, validate=True).decode("utf-8")
        except Exception as exc:
            raise ValueError(
                "The saved original Engine.ini snapshot is invalid. "
                "No file was changed."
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
        raise ValueError("The new Lumen payload has invalid markers.")

    # Identify every CVar supplied by the payload.
    keys = set()
    for line in payload_lines:
        stripped = line.strip()
        if not stripped or stripped.startswith((";", "#")) or "=" not in stripped:
            continue
        key = stripped.split("=", 1)[0].strip()
        if key:
            keys.add(key)

    # Remove old definitions of those CVars from the active baseline.
    # The complete original is retained in the encoded snapshot above.
    filtered_lines = []
    for line in baseline.splitlines(keepends=True):
        stripped = line.strip()
        if not stripped or stripped.startswith((";", "#")) or "=" not in stripped:
            filtered_lines.append(line)
            continue

        key = stripped.split("=", 1)[0].strip()
        if key not in keys:
            filtered_lines.append(line)

    filtered = "".join(filtered_lines)
    newline = "\r\n" if "\r\n" in baseline else "\n"

    # Embed the exact original text as harmless INI comments.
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
''').lstrip()


def function_span(source, name):
    tree = ast.parse(source)
    matches = [
        node for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name == name
    ]
    if len(matches) != 1:
        abort(f"Expected one module-level {name}; found {len(matches)}")

    node = matches[0]
    lines = source.splitlines(keepends=True)
    start = sum(len(line) for line in lines[:node.lineno - 1])
    end = sum(len(line) for line in lines[:node.end_lineno])
    return start, end


def test_function(source):
    start, end = function_span(source, "merge_lumen_config")
    namespace = {"MARKER": MARKER}
    exec(compile(source[start:end], "<merge-test>", "exec"), namespace)
    merge = namespace["merge_lumen_config"]

    original = (
        "Header text\r\n"
        "[SystemSettings]\r\n"
        "r.Lumen.Reflections.Allow=1\r\n"
        "r.Lumen.DiffuseIndirect.Allow=0\r\n"
        "r.Other.Setting=77\r\n"
        "\r\n"
    )

    payload = (
        MARKER + " (Lumen-Only Mode)\n"
        "[SystemSettings]\n"
        "r.Lumen.Reflections.Allow=0\n"
        "r.Lumen.DiffuseIndirect.Allow=1\n"
        "r.New.Test=5\n"
        + END + "\n"
    )

    injected = merge(original, payload)
    reinjected = merge(injected, payload)
    restored = merge(injected, "")

    assert injected == reinjected, "Injection is not idempotent"
    assert restored == original, "Purge did not restore exact original text"
    assert injected.count(MARKER) == 1, "Duplicate start marker"
    assert injected.count(END) == 1, "Duplicate end marker"
    assert "r.Lumen.Reflections.Allow=1" not in injected
    assert "r.Lumen.Reflections.Allow=0" in injected
    assert "r.Other.Setting=77" in injected

    try:
        merge(original + END + "\n", payload)
    except ValueError:
        pass
    else:
        abort("Orphan end marker was not rejected")

    try:
        merge(original + MARKER + "\n", payload)
    except ValueError:
        pass
    else:
        abort("Malformed start marker was not rejected")

    print("PASS: injection idempotence")
    print("PASS: exact original-text restoration")
    print("PASS: conflicting Lumen CVars replaced")
    print("PASS: unrelated settings preserved")
    print("PASS: malformed markers rejected")


def main():
    if not SOURCE.is_file():
        abort("Run from ~/nte-graphics-injector")

    original = SOURCE.read_text(encoding="utf-8")

    if MARKER not in original or END not in original:
        abort("Expected Lumen markers not found")

    start, end = function_span(original, "merge_lumen_config")
    patched = original[:start] + NEW_FUNCTION + "\n\n" + original[end:]

    # Test the candidate function before saving anything.
    test_function(patched)

    with tempfile_path() as candidate:
        candidate.write_text(patched, encoding="utf-8")
        check = subprocess.run(
            [sys.executable, "-m", "py_compile", str(candidate)],
            capture_output=True,
            text=True,
        )
        if check.returncode:
            abort("Patched application failed compilation:\n" + check.stderr)

    # Confirm that the replacement is still a module-level function.
    ast.parse(patched)

    backup = SOURCE.with_name(
        SOURCE.name + ".pre_reversible_merge_" +
        datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    )
    shutil.copy2(SOURCE, backup)

    temp = SOURCE.with_name(SOURCE.name + ".merge_tmp")
    try:
        temp.write_text(patched, encoding="utf-8")
        os.chmod(temp, SOURCE.stat().st_mode & 0o777)
        os.replace(temp, SOURCE)
    except Exception:
        temp.unlink(missing_ok=True)
        abort("Could not replace application. Backup: " + str(backup))

    final_check = subprocess.run(
        [sys.executable, "-m", "py_compile", str(SOURCE)],
        capture_output=True,
        text=True,
    )
    if final_check.returncode:
        shutil.copy2(backup, SOURCE)
        abort("Final compile failed; original source restored:\n" + final_check.stderr)

    print("\nPATCH APPLIED.")
    print("Backup:", backup)
    print("Application syntax: PASS")
    print("Game configuration files: NOT TOUCHED")


class tempfile_path:
    """Small temporary-file context manager."""
    def __enter__(self):
        import tempfile
        self.directory = tempfile.TemporaryDirectory(prefix="nte_merge_test_")
        self.path = Path(self.directory.name) / "candidate.py"
        return self.path

    def __exit__(self, *args):
        self.directory.cleanup()


if __name__ == "__main__":
    main()
