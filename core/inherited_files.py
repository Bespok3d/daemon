# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Closes the files the daemon's parent handed down to it by accident.

An SSH login starts the daemon at enrollment and at the recovery after a firmware update. A
printer's SSH server can carry the files of the program that started it, and passes them to
whatever a login starts, such as a printer screen's Moonraker connection. Kept open, that
connection outlives a screen restart, and Moonraker queues a status message for it every second
with no end until it runs out of memory. Python marks every file it opens itself close-on-exec, so
a file past the standard streams that a new program would still receive came from the parent.
"""

import errno
import os

LAST_STANDARD_STREAM = 2
LINUX_OPEN_FILES_LISTING = "/proc/self/fd"
# A Mac running the dev daemon has no /proc; its /dev/fd lists the process's own open files.
OPEN_FILES_LISTING = (
    LINUX_OPEN_FILES_LISTING if os.path.isdir(LINUX_OPEN_FILES_LISTING) else "/dev/fd"
)


def inherited_file_numbers(open_file_numbers: list[int]) -> list[int]:
    """The open files, past stdin, stdout and stderr, that a started program would receive."""
    return [
        file_number
        for file_number in open_file_numbers
        if file_number > LAST_STANDARD_STREAM and _passes_to_children(file_number)
    ]


def close_inherited_files(listing: str = OPEN_FILES_LISTING) -> None:
    """Closes every file the parent handed down, keeping the standard streams for the log."""
    open_file_numbers = [int(name) for name in os.listdir(listing)]
    for file_number in inherited_file_numbers(open_file_numbers):
        os.close(file_number)


def _passes_to_children(file_number: int) -> bool:
    try:
        return os.get_inheritable(file_number)
    except OSError as failure:
        # The listing's own directory handle is named in it, and closed once the listing returns.
        if failure.errno == errno.EBADF:
            return False
        raise
