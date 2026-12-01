# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The daemon puts plugin patches on and takes them off itself, never through a `patch` program.

The CI runner, a Mac and the printer each carry a different `patch` that places a hunk differently,
or none at all, so the same package installed on one and was refused on another. The base layer
taking a panel over from a plugin makes the daemon both prove and apply fragments, so it is the
install that would reach for the program if anything still did.
"""
import os
import shlex
import subprocess
from collections.abc import Callable, Sequence
from pathlib import Path

import pytest

from tests.core.packages.fake_panel_printer import (
    BASE_LAYER,
    COLS_FRAGMENT,
    PANEL_TWEAKS,
    ROWS_FRAGMENT,
    STOCK_PANEL,
    TWEAKED_PANEL,
    install_panel_patcher,
    keep_stock_copy,
    patch_the_jinni_in,
    run_install,
    serve_panel,
)

PATCH_PROGRAM = "patch"
TRAP_SCRIPT = "#!/bin/sh\ntouch '{mark}'\nexit 1\n"
BASE_LAYER_TWEAK = "cols: 3"


@pytest.fixture(autouse=True)
def jinni(monkeypatch: pytest.MonkeyPatch) -> None:
    patch_the_jinni_in(monkeypatch)


class _RecordingRun:
    """`subprocess.run` that remembers every program it started, by the words it was given: a list
    as it is, a shell string split the way a shell would split it."""

    def __init__(self, really_run: Callable[..., object]) -> None:
        self.really_run = really_run
        self.started: list[list[str]] = []

    def __call__(self, command: str | Sequence[object], *args: object, **kwargs: object) -> object:
        self.started.append(_words_of(command))
        return self.really_run(command, *args, **kwargs)


def _words_of(command: str | Sequence[object]) -> list[str]:
    if isinstance(command, str):
        return shlex.split(command)
    return [str(word) for word in command]


def _record_every_program_run(monkeypatch: pytest.MonkeyPatch) -> list[list[str]]:
    recorder = _RecordingRun(subprocess.run)
    monkeypatch.setattr(subprocess, "run", recorder)
    return recorder.started


def _patch_runs(started: list[list[str]]) -> list[list[str]]:
    """Any started command that names the patch program anywhere: `sh -c "patch ..."` too."""
    return [words for words in started if PATCH_PROGRAM in {Path(word).name for word in words}]


def _install_the_base_layer_over_a_plugin(printer_root: Path) -> tuple[list[dict], Path]:
    """The install's phases, and the live panel it patched."""
    live_panel = serve_panel(printer_root, TWEAKED_PANEL)
    patcher = install_panel_patcher(printer_root, PANEL_TWEAKS, kept_copy=None,
                                    fragment_text=ROWS_FRAGMENT, target=str(live_panel))
    keep_stock_copy(patcher, str(live_panel), STOCK_PANEL)
    base_layer = install_panel_patcher(printer_root, BASE_LAYER, kept_copy=None,
                                       fragment_text=COLS_FRAGMENT, target=str(live_panel))
    return run_install(printer_root, base_layer), live_panel


def test_an_install_that_proves_and_applies_never_runs_patch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    started = _record_every_program_run(monkeypatch)

    phases, live_panel = _install_the_base_layer_over_a_plugin(tmp_path / "printer")

    assert all(finished["ok"] for finished in phases)
    assert BASE_LAYER_TWEAK in live_panel.read_text(), "the fragments were never put on"
    assert _patch_runs(started) == []


def test_an_install_never_reaches_a_patch_program_on_the_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Whatever way a program could be started, a `patch` first on the PATH would be the one found,
    and this one leaves a mark and fails."""
    trap_dir = tmp_path / "trap-bin"
    trap_dir.mkdir()
    trap = trap_dir / PATCH_PROGRAM
    trap.write_text(TRAP_SCRIPT.format(mark=tmp_path / "patch-was-run"))
    trap.chmod(0o755)
    monkeypatch.setenv("PATH", f"{trap_dir}{os.pathsep}{os.environ['PATH']}")

    phases, live_panel = _install_the_base_layer_over_a_plugin(tmp_path / "printer")

    assert all(finished["ok"] for finished in phases)
    assert BASE_LAYER_TWEAK in live_panel.read_text(), "the fragments were never put on"
    assert not (tmp_path / "patch-was-run").exists()
