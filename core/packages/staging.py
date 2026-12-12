# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The folder a package is unpacked and checked in before it takes the installed version's place.

A package is unpacked beside the plugin root, never over the installed version. Every refusal and
every failure before the swap then drops only that staged copy, so the installed version, its
settings and its stock originals stay exactly as they were. The swap itself is two renames on the
same disk: the installed folder moves aside, the staged one takes its name.

The staging folder sits next to the plugin root and not inside it, so nothing that lists the
installed plugins ever sees a half checked package.
"""

import shutil
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

STAGING_DIR_MODE = 0o700
STAGED_DIR = "staged"
REPLACED_DIR = "replaced"


def staging_root(plugin_root: Path) -> Path:
    return plugin_root.parent / f".{plugin_root.name}-staging"


def _replaced_dir(staged_dir: Path) -> Path:
    """Beside the staged folders, not among them, so no plugin name can be the replaced folder."""
    return staged_dir.parent.parent / REPLACED_DIR / staged_dir.name


def _remove_entry(entry: Path) -> None:
    if entry.is_dir() and not entry.is_symlink():
        shutil.rmtree(entry)
        return
    entry.unlink(missing_ok=True)


def fresh_staged_dir(plugin_root: Path, plugin_dir: Path) -> Path:
    """An empty staging folder for this plugin, after putting back an installed version a swap was
    cut off in the middle of (the power went between its two renames)."""
    root = staging_root(plugin_root)
    root.mkdir(parents=True, exist_ok=True)
    # Explicit: mkdir's mode is masked by the umask, and the staged tree must stay root's alone.
    root.chmod(STAGING_DIR_MODE)
    staged_dir = root / STAGED_DIR / plugin_dir.name
    replaced = _replaced_dir(staged_dir)
    if replaced.is_dir() and not plugin_dir.exists():
        replaced.rename(plugin_dir)
    _remove_entry(replaced)
    _remove_entry(staged_dir)
    staged_dir.mkdir(parents=True)
    return staged_dir


@contextmanager
def dropped_on_refusal(staged_dir: Path) -> Iterator[None]:
    """Anything raised while the package is only staged drops the staged copy and nothing else."""
    try:
        yield
    except BaseException:
        shutil.rmtree(staged_dir, ignore_errors=True)
        raise


def swap_in(staged_dir: Path, plugin_dir: Path) -> None:
    """Put the checked package in the installed version's place."""
    replaced = _replaced_dir(staged_dir)
    replaced.parent.mkdir(parents=True, exist_ok=True)
    plugin_dir.parent.mkdir(parents=True, exist_ok=True)
    if plugin_dir.exists():
        plugin_dir.rename(replaced)
    try:
        staged_dir.rename(plugin_dir)
    except OSError as refused:
        _put_back(replaced, plugin_dir, staged_dir)
        reason = f"the new version could not take the installed one's place: {refused}"
        raise ValueError(reason) from refused
    # The replaced copy is only what the new version left behind: nothing reads it again, and a
    # removal that fails part way must not turn an update that worked into a failed one.
    shutil.rmtree(replaced, ignore_errors=True)


def _put_back(replaced: Path, plugin_dir: Path, staged_dir: Path) -> None:
    if replaced.exists():
        replaced.rename(plugin_dir)
    shutil.rmtree(staged_dir, ignore_errors=True)
