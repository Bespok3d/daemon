# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The baseline probe answers the same on every machine, because it asks no `patch` program.

The probe proves a file is (or is not) these diffs' original by running them over a copy of it. It
used to hand that to the machine's `patch`, and the printer's BusyBox patch refused the flags GNU
patch needs, so a printer holding the true original was told there was no original to adopt.
"""
from pathlib import Path

import pytest

from core.packages import baseline

STOCK = "alpha\nbeta\ngamma\ndelta\nepsilon\n"
PATCHED = "alpha\nbeta2\ngamma\ndelta\nepsilon\n"
BETA_FRAGMENT = (
    "--- a/mod.py\n+++ b/mod.py\n@@ -1,5 +1,5 @@\n"
    " alpha\n-beta\n+beta2\n gamma\n delta\n epsilon\n"
)
SHIFTED_CONTEXT = "alpha\nbeta\nGAMMA\ndelta\nepsilon\n"


@pytest.fixture(autouse=True)
def no_patch_program(monkeypatch: pytest.MonkeyPatch) -> None:
    """A machine with no `patch` at all: the probe must not need one."""
    monkeypatch.setenv("PATH", "")


def _fragment(tmp_path: Path) -> list[Path]:
    fragment_path = tmp_path / "01-beta.patch"
    fragment_path.write_text(BETA_FRAGMENT)
    return [fragment_path]


def test_the_probe_reads_a_stock_file_as_stock_with_no_patch_program(tmp_path: Path) -> None:
    assert baseline.is_stock(STOCK, _fragment(tmp_path)) is True


def test_the_probe_recovers_the_original_from_a_patched_file_with_no_patch_program(
    tmp_path: Path,
) -> None:
    assert baseline.without_patches(PATCHED, _fragment(tmp_path)) == STOCK


def test_the_probe_forbids_fuzz(tmp_path: Path) -> None:
    """A hunk placed by ignoring one of its context lines is exactly the unproven original that must
    never be adopted."""
    assert baseline.is_stock(SHIFTED_CONTEXT, _fragment(tmp_path)) is False
