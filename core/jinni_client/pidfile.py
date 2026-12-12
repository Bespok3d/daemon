# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The jinni's pidfile, written and read by root.

Neither side may follow a link planted at its name, or root's write lands in a system file. The
write creates the file only where nothing stands, so a link planted after the old file is removed
is refused rather than followed. The read never blocks on a planted pipe, which would hang the
daemon's start; anything but a plain file reads as no pidfile.
"""
import os
import stat
from pathlib import Path

PIDFILE_MODE = 0o644
CREATE_ONLY_NEW = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
READ_WITHOUT_WAITING = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK


def write_pid(pidfile: Path, pid: int) -> None:
    pidfile.unlink(missing_ok=True)
    with os.fdopen(os.open(pidfile, CREATE_ONLY_NEW, PIDFILE_MODE), "w") as pid_text:
        pid_text.write(str(pid))


def read_pid(pidfile: Path) -> int | None:
    try:
        descriptor = os.open(pidfile, READ_WITHOUT_WAITING)
    except OSError:
        return None
    with os.fdopen(descriptor) as pid_text:
        is_plain_file = stat.S_ISREG(os.fstat(descriptor).st_mode)
        recorded = pid_text.read() if is_plain_file else ""
    return _parsed_pid(recorded)


def _parsed_pid(recorded: str) -> int | None:
    try:
        return int(recorded.strip())
    except ValueError:
        return None
