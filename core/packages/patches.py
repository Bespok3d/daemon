# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Patches: apply a plugin's unified diffs to stock source, with CRLF handling, legible failure
diagnostics, and a baseline of every original so teardown can restore it.

The stock file is FETCHED from the device through the jinni (reading a device file is the jinni's,
ADR-0037) and captured as the baseline in `patches_orig/`. Before any fragment touches it, that
baseline is self-healed back to stock when it is the already-patched output of these diffs (a
re-provision can leave the live file patched with no baseline held), so the plugin never traps
itself re-patching an already-patched file (see baseline.derive_stock). Every fragment targeting
that file is applied IN ORDER to one working copy of the baseline (pure daemon CPU), so a later
fragment builds on an earlier one (klipper-motion patches toolhead.py four times); the cumulative
result is WRITTEN back through the jinni once. Undoing it is `patch_reversion`'s.
"""

import shutil
from pathlib import Path

from .. import jinni_client
from ..results import MAX_OUTPUT_BYTES, item, phase
from . import baseline
from .patch_refusal import actual_context, refusal
from .patch_tool import FRAGMENT_ENCODING, fragment_outcome
from .user_vars import expand


def _normalize_line_endings(path: Path) -> bool:
    content = path.read_bytes()
    if b'\r' not in content:
        return False
    path.write_bytes(content.replace(b'\r\n', b'\n').replace(b'\r', b'\n'))
    return True


def _apply_fragment(
    work_path: Path, patch_file: Path, target_name: str, crlf_stripped: bool
) -> dict:
    """Apply one diff fragment to the working copy IN PLACE, so the next fragment for the same file
    builds on it. The item is named for the fragment and its refusal for the file, so a conflict
    points at the exact diff to re-author and the file the user has to be told about.

    Applied by the same function that PROVED the fragment fits (`fragment_outcome`), because a probe
    and an apply that disagree hand the user a refusal nobody can act on. A hunk that fails leaves
    the others applied, as `patch -f` did; the half-edited copy never reaches the device (see
    `_write_back`)."""
    working_text = work_path.read_bytes().decode(*FRAGMENT_ENCODING)
    outcome = fragment_outcome(working_text, patch_file, reverse=False)
    work_path.write_bytes(outcome.text.encode(*FRAGMENT_ENCODING))
    fragment_name = f"patch {patch_file.name}"
    if outcome.applied:
        return item(fragment_name, ok=True, output="")
    file_refusal = f"{target_name}: {refusal(patch_file, outcome)}"
    raw = f"{file_refusal}\n{actual_context(work_path, patch_file, crlf_stripped)}"
    output = raw[:MAX_OUTPUT_BYTES] + ("…" if len(raw) > MAX_OUTPUT_BYTES else "")
    return item(fragment_name, ok=False, output=output.strip())


def _write_back(target: Path, work_path: Path, pristine_path: Path, plugin_dir: Path, applied: bool) -> dict | None:  # noqa: E501
    """Write the cumulative patched content back to the device through the jinni once, only when
    EVERY fragment applied. One rejected fragment means the work copy is half edited, and a half
    edited Klipper file can stop the printer booting, so nothing reaches the device: the phase
    already fails on the rejected fragment and the caller rolls the install back from the untouched
    live file. Returns a failed item if the jinni write failed, so the install settles it."""
    if not applied:
        return None
    write = {"path": str(target), "content": work_path.read_text(errors="replace"),
             "restore_from": str(pristine_path)}
    written = jinni_client.write_files(str(plugin_dir), [write])
    if written[0].ok:
        return None
    return item(f"write {target.name}", ok=False, output=written[0].output)


def _patch_target(target: str, fragments: list[dict], plugin_dir: Path, vars: dict[str, str], orig_dir: Path) -> list[dict]:  # noqa: E501
    """Apply every fragment for ONE target file cumulatively, then write the result back once. The
    pristine baseline is fetched once and kept only for restore; the fragments build on a working
    copy of it, never re-applying against the original."""
    target_path = Path(target)
    pristine_path = baseline.kept_original(orig_dir, target_path)
    fragment_paths = [plugin_dir / fragment["patch"] for fragment in fragments]
    fetch_failure = baseline.establish(target_path, pristine_path, fragment_paths)
    if fetch_failure is not None:
        return [item(f"patch {Path(fragment['patch']).name}", ok=False, output=fetch_failure)
                for fragment in fragments]
    work_path = pristine_path.parent / (pristine_path.name + baseline.WORK_COPY_SUFFIX)
    shutil.copy2(pristine_path, work_path)
    crlf_stripped = _normalize_line_endings(work_path)
    items = [
        _apply_fragment(work_path, plugin_dir / fragment["patch"], target_path.name, crlf_stripped)
        for fragment in fragments
    ]
    write_failure = _write_back(target_path, work_path, pristine_path, plugin_dir,
                                all(fragment_item["ok"] for fragment_item in items))
    work_path.unlink(missing_ok=True)
    return [*items, write_failure] if write_failure else items


def _group_by_target(patches: list[dict], vars: dict[str, str]) -> dict[str, list[dict]]:
    """Fragments grouped by resolved target file, first-appearance order kept. Several fragments for
    one file apply cumulatively (see _patch_target)."""
    groups: dict[str, list[dict]] = {}
    for patch_def in patches:
        groups.setdefault(expand(patch_def["file"], vars), []).append(patch_def)
    return groups


def apply_patches(patches: list[dict], plugin_dir: Path, vars: dict[str, str]) -> dict:
    orig_dir = baseline.stock_copies(plugin_dir)
    orig_dir.mkdir(parents=True, exist_ok=True)
    items: list[dict] = []
    for target, fragments in _group_by_target(patches, vars).items():
        items.extend(_patch_target(target, fragments, plugin_dir, vars, orig_dir))
    return phase("patches", "Patches", items)
