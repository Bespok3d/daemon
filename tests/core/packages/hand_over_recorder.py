# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Records every file handed to the made-up runtime user or given back to root.

The test machine has no `lava`, so its ids come from a fake user database, and only root can give
a file to another user, so the hand-overs are recorded rather than done.
"""

import os
import types
from pathlib import Path

import pytest

RUNTIME_USER = "lava"
RUNTIME_UID = 4242
RUNTIME_GID = 4243


def record_hand_overs(monkeypatch: pytest.MonkeyPatch, given_to_runtime_user: list[str],
                      taken_back_for_root: list[str]) -> None:
    users = {RUNTIME_USER: types.SimpleNamespace(pw_uid=RUNTIME_UID, pw_gid=RUNTIME_GID)}
    groups = {RUNTIME_USER: types.SimpleNamespace(gr_gid=RUNTIME_GID)}
    monkeypatch.setattr("pwd.getpwnam", users.__getitem__)
    monkeypatch.setattr("grp.getgrnam", groups.__getitem__)

    def record_chown(path: str | Path, uid: int, gid: int, **_where: object) -> None:
        if (uid, gid) == (RUNTIME_UID, RUNTIME_GID):
            given_to_runtime_user.append(str(path))
        if (uid, gid) == (os.geteuid(), os.getegid()):
            taken_back_for_root.append(str(path))

    monkeypatch.setattr(os, "chown", record_chown)


def record_seals(monkeypatch: pytest.MonkeyPatch, sealed: set[int]) -> None:
    """Each entry given back to root, by inode: the test user already owns every file, so only the
    record shows whether the boot script and its folders were sealed at all."""
    real_fchown = os.fchown

    def record_fchown(open_fd: int, uid: int, gid: int) -> None:
        if (uid, gid) == (os.geteuid(), os.getegid()):
            sealed.add(os.fstat(open_fd).st_ino)
        real_fchown(open_fd, uid, gid)

    monkeypatch.setattr(os, "fchown", record_fchown)
