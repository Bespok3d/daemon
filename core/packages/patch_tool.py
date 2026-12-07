# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""How one plugin fragment goes on a file, or comes back off it.

The daemon used to hand each fragment to the machine's `patch` program, and the CI runner, a Mac
and the printer each carry a different one that places a hunk differently, or none at all. It now
applies them itself with the shared strict applier, which writes the bytes GNU `patch -f -F0`
writes, so a plugin's patched file stays the file it always was on every machine. Each hunk's
context is still evened out first (see `hunk_context`), because that evened diff is what the
program was handed. An empty fragment changes nothing, as it always did.
"""

from pathlib import Path

from bespok3d_patch import StrictOutcome, apply_strict

from .hunk_context import context_evened

# Fragments are read byte for byte, whatever encoding the file they patch uses.
FRAGMENT_ENCODING = ("utf-8", "surrogateescape")


def fragment_outcome(working_text: str, patch_file: Path, reverse: bool) -> StrictOutcome:
    """Put one fragment on the text (or take it off, reversed), with no fuzz and no guessing: every
    context line has to match, near a file's start or end the evened context (see `hunk_context`).
    A fragment that cannot be read leaves the text untouched and says why."""
    try:
        fragment_text = patch_file.read_bytes().decode(*FRAGMENT_ENCODING)
    except OSError as unreadable:
        return StrictOutcome(working_text, malformed=f"the fragment cannot be read: {unreadable}")
    if not fragment_text:
        return StrictOutcome(working_text)
    return apply_strict(working_text, context_evened(fragment_text), reverse)
