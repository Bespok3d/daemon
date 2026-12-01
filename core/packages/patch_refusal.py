# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""What a refused plugin fragment tells its author: which hunks did not fit, shown as written, and
the lines the file really holds where the diff expected to land."""

import re
from pathlib import Path

from bespok3d_patch import StrictOutcome

HUNK_START = re.compile(r"^@@", re.MULTILINE)


def actual_context(target: Path, patch_file: Path, crlf_was_stripped: bool = False) -> str:
    try:
        fragment_text = patch_file.read_text(errors="replace")
        lines = target.read_text(errors="replace").splitlines()
    except OSError:
        return ""
    match = re.search(r"@@ -(\d+)", fragment_text)
    if not match:
        return ""
    start_line = int(match.group(1))
    window_start = max(0, start_line - 6)
    window_end = min(len(lines), start_line + 20)
    numbered = "\n".join(
        f"{window_start + line_offset + 1:4d}  {lines[window_start + line_offset]}"
        for line_offset in range(window_end - window_start)
    )
    note = " [CRLF stripped before patch]" if crlf_was_stripped else ""
    return f"--- actual file (lines {window_start + 1}-{window_end}){note} ---\n{numbered}"


def _rejected_hunks(patch_file: Path, failed_hunks: tuple[int, ...]) -> str:
    """The hunks that did not fit, numbered as the diff orders them, so the author sees what to
    re-author."""
    hunks = HUNK_START.split(patch_file.read_text(errors="replace"))[1:]
    rejected = "".join(f"@@{hunks[number - 1]}" for number in failed_hunks)
    return f"--- rejected hunks ---\n{rejected}"


def refusal(patch_file: Path, outcome: StrictOutcome) -> str:
    if outcome.malformed is not None:
        return f"the patch cannot be applied: {outcome.malformed}"
    hunk_numbers = ", ".join(f"#{number}" for number in outcome.failed_hunks)
    return f"hunk {hunk_numbers} FAILED\n{_rejected_hunks(patch_file, outcome.failed_hunks)}"
