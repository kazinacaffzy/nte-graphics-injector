
#!/usr/bin/env python3
"""Preserve Engine.ini line endings and make Lumen merging section-aware."""

import ast
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
from datetime import datetime
from pathlib import Path

SOURCE = Path("nte_graphics_injector.py")
MARKER = "; Injected by Caffzy Graphics Prog Inject"
END = "; END CAFFZY LUMEN OVERRIDES"
SNAPSHOT_PREFIX = "; CAFFZY-BASELINE:"

def abort(message):
    raise SystemExit("PATCH ABORTED: " + message)

NEW_FUNCTION = textwrap.dedent(r'''
def merge_lumen_config(existing_text, payload):
    """Reversibly replace Lumen CVars in matching sections only."""
    import base64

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
            raise ValueError("Malformed or duplicate Lumen markers. No file was changed.")

        start, finish = starts[0], ends[0]
        metadata = [
            line.strip()[len(snapshot_prefix):]
            for line in lines[start + 1:finish]
            if line.strip().startswith(snapshot_prefix)
        ]
        if not metadata:
            raise ValueError(
                "Existing Lumen block has no reversible snapshot. "
                "No file was changed."
            )

        try:
            baseline = base64.b64decode(
                "".join(metadata), validate=True
            ).decode("utf-8")
        except Exception as exc:
            raise ValueError(
                "Saved original Engine.ini snapshot is invalid. No file was changed."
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
        raise ValueError("New Lumen payload has invalid markers.")

    # Build a set of keys for each INI section represented by the payload.
    keys_by_section = {}
    section = ""
    for line in payload_lines:
        stripped = line.strip()
        if not stripped or stripped.startswith((";", "#")):
            continue
        if stripped.startswith("[") and stripped.endswith("]"):
            section = stripped
            keys_by_section.setdefault(section, set())
            continue
        if "=" in stripped:
            key = stripped.split("=", 1)[0].strip()
            keys_by_section.setdefault(section, set()).add(key)

    # Remove only matching keys inside the same section.
    filtered_lines = []
    section = ""
    for line in baseline.splitlines(keepends=True):
        stripped = line.strip()

        if stripped.startswith("[") and stripped.endswith("]"):
            section = stripped
            filtered_lines.append(line)
            continue

        if not stripped or stripped.startswith((";", "#")) or "=" not in stripped:
            filtered_lines.append(line)
            continue

        key = stripped.split("=", 1)[0].strip()
        if key not in keys_by_section.get(section, set()):
            filtered_lines.append(line)

    filtered = "".join(filtered_lines)
    newline = "\r\n" if "\r\n" in baseline else "\n"

    # Keep the exact original UTF-8 text in comments for exact restoration.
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
        if isinstance(node, ast.FunctionDef) and node.name == name
    ]
    if len(matches) != 1:
        abort(f"Expected one module-level {name}; found {len(matches)}")
    node = matches[0]
    source_lines = source.splitlines(keepends=True)
    start = sum(len(line) for line in source_lines[:node.lineno - 1])
    end = sum(len(line) for line in source_lines[:node.end_lineno])
    return start, end


def test_candidate(candidate):
    start, end = function_span(candidate, "merge_lumen_config")
    namespace = {"MARKER": MARKER}
    exec(compile(candidate[start:end], "<merge-test>", "exec"), namespace)
    merge = namespace["merge_lumen_config"]

    payload = (
        MARKER + " (test)\n"
        "[/Script/Engine.RendererSettings]\n"
        "r.DynamicGlobalIlluminationMethod=1\n"
        "\n"
        "[SystemSettings]\n"
        "r.Lumen.Reflections.Allow=0\n"
        "r.Lumen.DiffuseIndirect.Allow=1\n"
        "; END CAFFZY LUMEN OVERRIDES\n"
    )

    for newline in ("\n", "\r\n"):
        original = newline.join([
            "Header text",
            "[SystemSettings]",
            "r.Lumen.Reflections.Allow=1",
            "r.Lumen.DiffuseIndirect.Allow=0",
            "r.Unrelated.Setting=77",
            "[OtherSection]",
            "r.Lumen.Reflections.Allow=9",
            "[/Script/Engine.RendererSettings]",
            "r.DynamicGlobalIlluminationMethod=2",
            "r.Other.RendererSetting=5",
            "",
        ])

        injected = merge(original, payload)
        reinjected = merge(injected, payload)
        restored = merge(injected, "")

        assert injected == reinjected, "Injection is not idempotent"
        assert restored == original, "Original text was not restored exactly"
        assert injected.count(MARKER) == 1
        assert injected.count(END) == 1
        assert "r.Lumen.Reflections.Allow=1" not in injected
        assert "r.Lumen.DiffuseIndirect.Allow=0" not in injected
        assert "r.DynamicGlobalIlluminationMethod=2" not in injected
        assert "r.Lumen.Reflections.Allow=9" in injected
        assert "r.Unrelated.Setting=77" in injected
        assert "r.Other.RendererSetting=5" in injected

    try:
        merge(original + END + "\n", payload)
    except ValueError:
        pass
    else:
        abort("Orphan end marker was not rejected")

    print("PASS: LF and CRLF exact restoration")
    print("PASS: injection idempotence")
    print("PASS: section-aware conflict removal")
    print("PASS: identical keys in other sections preserved")
    print("PASS: unrelated settings preserved")
    print("PASS: malformed markers rejected")


def main():
    if not SOURCE.is_file():
        abort("Run this from ~/nte-graphics-injector")

    original = SOURCE.read_text(encoding="utf-8")
    start, end = function_span(original, "merge_lumen_config")
    patched = original[:start] + NEW_FUNCTION + "\n\n" + original[end:]

    # The two live Engine.ini reads must preserve newline characters.
    old_read = 'with open(target, encoding="utf-8", errors="replace") as source_file:'
    new_read = 'with open(target, encoding="utf-8", newline="") as source_file:'
    read_count = patched.count(old_read)
    if read_count != 2:
        abort(f"Expected two Engine.ini reads to update; found {read_count}")
    patched = patched.replace(old_read, new_read)

    test_candidate(patched)

    with tempfile.TemporaryDirectory(prefix="nte_newline_patch_") as tmp:
        candidate = Path(tmp) / SOURCE.name
        candidate.write_text(patched, encoding="utf-8")
        result = subprocess.run(
            [sys.executable, "-m", "py_compile", str(candidate)],
            capture_output=True,
            text=True,
        )
        if result.returncode:
            abort("Candidate failed compilation:\n" + result.stderr)

    backup = SOURCE.with_name(
        SOURCE.name + ".pre_newline_fix_" +
        datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    )
    shutil.copy2(SOURCE, backup)

    temp_source = SOURCE.with_name(SOURCE.name + ".newline_tmp")
    try:
        temp_source.write_text(patched, encoding="utf-8")
        os.chmod(temp_source, SOURCE.stat().st_mode & 0o777)
        os.replace(temp_source, SOURCE)
    except Exception as exc:
        temp_source.unlink(missing_ok=True)
        abort(f"Could not replace application: {exc}. Backup: {backup}")

    result = subprocess.run(
        [sys.executable, "-m", "py_compile", str(SOURCE)],
        capture_output=True,
        text=True,
    )
    if result.returncode:
        shutil.copy2(backup, SOURCE)
        abort("Installed compile failed; original restored:\n" + result.stderr)

    print("\nPATCH APPLIED.")
    print("Source backup:", backup)
    print("Application syntax: PASS")
    print("Game configuration files: NOT TOUCHED")


if __name__ == "__main__":
    main()
