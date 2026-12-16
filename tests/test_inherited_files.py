# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The daemon lets go of the files its parent handed down.

Started from an SSH login, the daemon used to keep the printer screen's Moonraker connection open
until the next reboot. The closing is proved in a child process started the same way: a file passed
down to it, the way an SSH login passes its files, must be closed once the daemon's start-up step
has run, while the child's own files stay open.
"""

import os
import subprocess
import sys
from pathlib import Path

import pytest

import daemon
from core.inherited_files import OPEN_FILES_LISTING, inherited_file_numbers

DAEMON_ROOT = Path(__file__).resolve().parent.parent
CHILD_SCRIPT = """
import os, sys
from core.inherited_files import close_inherited_files
handed_down = int(sys.argv[1])
own_read_end, own_write_end = os.pipe()
close_inherited_files(sys.argv[2])
def is_open(file_number):
    try:
        os.fstat(file_number)
        return True
    except OSError:
        return False
print(is_open(handed_down), is_open(own_read_end), is_open(1))
"""


def test_a_file_handed_down_is_closed_and_the_daemons_own_stay_open() -> None:
    handed_down_read_end, handed_down_write_end = os.pipe()
    child = subprocess.run(
        [sys.executable, "-c", CHILD_SCRIPT, str(handed_down_write_end), OPEN_FILES_LISTING],
        pass_fds=(handed_down_write_end,),
        cwd=DAEMON_ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    os.close(handed_down_read_end)
    os.close(handed_down_write_end)
    assert child.stdout.split() == ["False", "True", "True"]


def test_the_standard_streams_are_never_counted_as_handed_down() -> None:
    assert inherited_file_numbers([0, 1, 2]) == []


def test_a_file_number_no_longer_open_is_skipped() -> None:
    closed_read_end, closed_write_end = os.pipe()
    os.close(closed_read_end)
    os.close(closed_write_end)
    assert inherited_file_numbers([closed_read_end]) == []


def test_the_daemon_lets_go_of_handed_down_files_before_it_serves(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    start_up_steps: list[str] = []
    monkeypatch.setattr(daemon, "close_inherited_files", lambda: start_up_steps.append("close"))
    monkeypatch.setattr(
        daemon.uvicorn, "run", lambda *_args, **_kwargs: start_up_steps.append("serve")
    )
    monkeypatch.setattr(daemon, "_ssl_kwargs", dict)
    daemon.main()
    assert start_up_steps == ["close", "serve"]
