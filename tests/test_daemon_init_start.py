# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""What the init script does on every start, before the daemon runs.

The daemon runs from var/lib/daemon, never the legacy folder; a daemon left over from an earlier
start must not hold the port; and each start begins a fresh log, keeping the attempt before beside
it.
"""
import re
from pathlib import Path

from tests.init_script import INIT_SCRIPT, run_script_function

DAEMON_DIR_LINE = "DAEMON_DIR=/userdata/bespok3d/var/lib/daemon"
LEGACY_DAEMON_DIR = "var/lib/demon"
START_BRANCH = re.compile(r"^  start\)\n(?P<body>.*?)^    ;;", re.MULTILINE | re.DOTALL)
FREE_PORT_CALL = re.compile(r"^\s+free_port$", re.MULTILINE)
ROTATE_LOG_CALL = re.compile(r"^\s+rotate_log$", re.MULTILINE)
DAEMON_LAUNCH = re.compile(r"^\s+nohup ", re.MULTILINE)


def start_branch() -> str:
    found = START_BRANCH.search(INIT_SCRIPT.read_text())
    assert found is not None, "the script must have a start) branch"
    return found["body"]


def line_offset(call: re.Pattern[str], body: str) -> int:
    found = call.search(body)
    assert found is not None, f"the start branch must run {call.pattern}"
    return found.start()


def rotate_through_the_script(daemon_log: Path) -> None:
    run_script_function('LOG_FILE="$1"; rotate_log', str(daemon_log))


def test_it_runs_the_daemon_from_var_lib_daemon_never_the_legacy_folder() -> None:
    script = INIT_SCRIPT.read_text()

    assert DAEMON_DIR_LINE in script
    assert LEGACY_DAEMON_DIR not in script


def test_start_frees_the_port_and_rotates_the_log_before_it_launches_the_daemon() -> None:
    body = start_branch()
    launch = line_offset(DAEMON_LAUNCH, body)

    assert line_offset(FREE_PORT_CALL, body) < launch, "an orphaned daemon must not block the bind"
    assert line_offset(ROTATE_LOG_CALL, body) < launch, "each start must begin a fresh log"


def test_every_start_keeps_only_the_previous_attempt_log_beside_the_new_one(tmp_path: Path) -> None:
    daemon_log = tmp_path / "daemon.log"
    daemon_log.write_text("first attempt\n")
    rotate_through_the_script(daemon_log)
    daemon_log.write_text("second attempt\n")

    rotate_through_the_script(daemon_log)

    assert (tmp_path / "daemon.log.prev").read_text() == "second attempt\n"
    assert sorted(entry.name for entry in tmp_path.iterdir()) == ["daemon.log.prev"]


def test_the_pidfile_write_never_follows_a_link_planted_at_its_name(tmp_path: Path) -> None:
    system_file = tmp_path / "shadow"
    system_file.write_text("root:secret\n")
    pidfile = tmp_path / "bespok3d-daemon.pid"
    pidfile.symlink_to(system_file)

    run_script_function('PID_FILE="$1"; write_pidfile 4242', str(pidfile))

    assert system_file.read_text() == "root:secret\n"
    assert not pidfile.is_symlink()
    assert pidfile.read_text() == "4242\n"
