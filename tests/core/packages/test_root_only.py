# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""A boot script and the folders above it come out root's alone, and a path that leaves the plugin
or a folder swapped for a link is refused instead of followed."""

import os
from pathlib import Path

import pytest

from core.packages.root_only import (
    NOT_A_PLAIN_PATH,
    boot_script_chain,
    seal_boot_script,
    write_root_only,
)

SCRIPT = "etc/init.d/s65worker"
RUNTIME_WRITABLE = 0o022


def _chain(plugin_dir: Path) -> list[Path]:
    return [plugin_dir / step for step in boot_script_chain(SCRIPT)]


def _assert_root_only(paths: list[Path]) -> None:
    for on_the_way in paths:
        status = on_the_way.lstat()
        assert (status.st_uid, status.st_mode & RUNTIME_WRITABLE) == (os.geteuid(), 0), on_the_way


def test_the_chain_is_the_plugin_folder_each_folder_and_the_script() -> None:
    assert boot_script_chain(SCRIPT) == [".", "etc", "etc/init.d", SCRIPT]


def test_writing_over_a_writable_script_and_folders_leaves_them_root_only(tmp_path: Path) -> None:
    write_root_only(tmp_path, SCRIPT, "old\n")
    for left_writable in _chain(tmp_path):
        left_writable.chmod(0o777)

    write_root_only(tmp_path, SCRIPT, "#!/bin/sh\n")

    assert (tmp_path / SCRIPT).read_text() == "#!/bin/sh\n"
    _assert_root_only(_chain(tmp_path))


def test_sealing_an_existing_script_takes_back_what_an_older_daemon_left_writable(
    tmp_path: Path,
) -> None:
    write_root_only(tmp_path, SCRIPT, "#!/bin/sh\n")
    for left_writable in _chain(tmp_path):
        left_writable.chmod(0o777)

    seal_boot_script(tmp_path, SCRIPT)

    _assert_root_only(_chain(tmp_path))


def test_sealing_a_script_whose_folder_is_not_there_yet_leaves_it_to_the_install(
    tmp_path: Path,
) -> None:
    seal_boot_script(tmp_path, SCRIPT)

    assert not (tmp_path / "etc").exists()


def test_a_folder_swapped_for_a_link_is_refused(tmp_path: Path) -> None:
    elsewhere = tmp_path / "elsewhere"
    (elsewhere / "init.d").mkdir(parents=True)
    plugin_dir = tmp_path / "plugin"
    plugin_dir.mkdir()
    (plugin_dir / "etc").symlink_to(elsewhere)

    with pytest.raises(OSError):
        write_root_only(plugin_dir, SCRIPT, "#!/bin/sh\n")

    assert not (elsewhere / "init.d" / "s65worker").exists()


@pytest.mark.parametrize("source", ["../s65worker", "/etc/init.d/s65worker", ""])
def test_a_path_that_is_not_plainly_inside_the_plugin_is_refused(
    tmp_path: Path, source: str,
) -> None:
    with pytest.raises(ValueError, match=NOT_A_PLAIN_PATH):
        write_root_only(tmp_path, source, "#!/bin/sh\n")
