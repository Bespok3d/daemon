# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The folder a package is unpacked and checked in before it takes the installed version's place,
and the slots that keep the installed version until the new one has fully worked.

A package is unpacked beside the plugin root, never over the installed version. Every refusal and
every failure before the swap then drops only that staged copy, so the installed version, its
settings and its stock originals stay exactly as they were. The swap itself is two renames on the
same disk: the installed folder moves aside into its replaced slot, the staged one takes its name.

The replaced slot holds the installed version until the update has fully succeeded. A failed update
puts it back (`rollback.py`): the new version moves into the rolled-back slot, the replaced one
takes its name again. A slot that is still there when the daemon starts is an update the power cut
off, and the startup puts it right (`cut_off_updates.py`).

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
ROLLED_BACK_DIR = "rolled-back"
CUT_OFF_SLOTS = (REPLACED_DIR, ROLLED_BACK_DIR)


def staging_root(plugin_root: Path) -> Path:
    return plugin_root.parent / f".{plugin_root.name}-staging"


def _slot(plugin_dir: Path, slot_kind: str) -> Path:
    """Beside the staged folders, not among them, so no plugin name can be another slot."""
    return staging_root(plugin_dir.parent) / slot_kind / plugin_dir.name


def _remove_entry(entry: Path) -> None:
    if entry.is_dir() and not entry.is_symlink():
        shutil.rmtree(entry)
        return
    entry.unlink(missing_ok=True)


def fresh_staged_dir(plugin_root: Path, plugin_dir: Path) -> Path:
    """An empty staging folder for this plugin, refused while an earlier update of it is not put
    right: its installed version still sits in a slot, and a new staging would lose it."""
    root = staging_root(plugin_root)
    root.mkdir(parents=True, exist_ok=True)
    # Explicit: mkdir's mode is masked by the umask, and the staged tree must stay root's alone.
    root.chmod(STAGING_DIR_MODE)
    refuse_while_cut_off(plugin_dir)
    staged_dir = root / STAGED_DIR / plugin_dir.name
    _remove_entry(staged_dir)
    staged_dir.mkdir(parents=True)
    return staged_dir


def refuse_while_cut_off(plugin_dir: Path) -> None:
    """Refused while an update of this plugin is not finished: the startup put-right would bring
    its replaced version back over whatever an install, removal or new setting did meanwhile."""
    if any(_entry_exists(_slot(plugin_dir, slot_kind)) for slot_kind in CUT_OFF_SLOTS):
        raise ValueError(f"an earlier update of {plugin_dir.name} is not finished: it is put "
                         "right when the daemon starts again")


def _entry_exists(entry: Path) -> bool:
    return entry.exists() or entry.is_symlink()


def cut_off_plugin_names(plugin_root: Path) -> list[str]:
    """The plugins whose update is not finished: the ones holding a replaced or rolled-back slot."""
    root = staging_root(plugin_root)
    names = (entry.name for slot_kind in CUT_OFF_SLOTS if (root / slot_kind).is_dir()
             for entry in (root / slot_kind).iterdir())
    return sorted(set(names))


@contextmanager
def dropped_on_refusal(staged_dir: Path) -> Iterator[None]:
    """Anything raised while the package is only staged drops the staged copy and nothing else."""
    try:
        yield
    except BaseException:
        shutil.rmtree(staged_dir, ignore_errors=True)
        raise


def swap_in(staged_dir: Path, plugin_dir: Path) -> None:
    """Put the checked package in the installed version's place, keeping the installed version in
    its replaced slot until `keep_new_version` or `put_back_replaced` settles the update."""
    replaced = _slot(plugin_dir, REPLACED_DIR)
    replaced.parent.mkdir(parents=True, exist_ok=True)
    plugin_dir.parent.mkdir(parents=True, exist_ok=True)
    try:
        if plugin_dir.exists():
            plugin_dir.rename(replaced)
        staged_dir.rename(plugin_dir)
    except OSError as refused:
        _put_back(replaced, plugin_dir)
        reason = f"the new version could not take the installed one's place: {refused}"
        raise ValueError(reason) from refused


def _put_back(replaced: Path, plugin_dir: Path) -> None:
    """The staged copy is the caller's to drop: every caller swaps inside `dropped_on_refusal`."""
    if replaced.exists():
        replaced.rename(plugin_dir)


def holds_replaced_version(plugin_dir: Path) -> bool:
    return _slot(plugin_dir, REPLACED_DIR).is_dir()


def keep_new_version(plugin_dir: Path) -> None:
    """The update fully worked: the replaced version goes. It is first renamed into the staged slot,
    which a later staging of this plugin empties, so a removal the power cuts off part way never
    leaves a replaced slot that reads as an update to undo."""
    replaced = _slot(plugin_dir, REPLACED_DIR)
    if not replaced.is_dir():
        return
    leftover = _slot(plugin_dir, STAGED_DIR)
    _remove_entry(leftover)
    leftover.parent.mkdir(parents=True, exist_ok=True)
    replaced.rename(leftover)
    shutil.rmtree(leftover, ignore_errors=True)


def put_back_replaced(plugin_dir: Path) -> None:
    """The replaced version takes its name again; the new version waits in the rolled-back slot
    until the replaced one is working, so a cut that stops the put-back part way loses neither."""
    rolled_back = _slot(plugin_dir, ROLLED_BACK_DIR)
    if _entry_exists(plugin_dir):
        _remove_entry(rolled_back)
        rolled_back.parent.mkdir(parents=True, exist_ok=True)
        plugin_dir.rename(rolled_back)
    _slot(plugin_dir, REPLACED_DIR).rename(plugin_dir)


def drop_rolled_back(plugin_dir: Path) -> None:
    shutil.rmtree(_slot(plugin_dir, ROLLED_BACK_DIR), ignore_errors=True)
