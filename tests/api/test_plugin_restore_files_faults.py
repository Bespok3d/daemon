# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""A fault of the printer's own while putting back a plugin's files answers 422, never the 400
that would send the app looking for a fault in the zip it sent."""
import errno
import tempfile
from pathlib import Path
from typing import NoReturn

import pytest

from core import jinni_client
from core.packages import restore
from tests.api.fake_ownership_phase import ownership_not_fixed
from tests.api.fake_spoolman_files import (
    SIGNED_SETTINGS_ZIP,
    installed,
    restore_from,
    settings_left_changed,
)
from tests.core.packages.fake_changed_plugin import SETTINGS, SIGNED_SETTINGS

pytestmark = pytest.mark.usefixtures("daemon_acl", "restores_served_from_the_test_plugin_root")


def _jinni_not_answering() -> dict[str, str]:
    raise ConnectionRefusedError("the jinni socket is closed")


def _spool_that_fails_to_read(_spooled_upload: object, *_read_size: int) -> NoReturn:
    raise OSError(errno.EIO, "Input/output error")


async def test_a_printer_fault_after_the_write_is_unprocessable_not_a_bad_request(
    plugin_root: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(restore, "fix_ownership", ownership_not_fixed)
    plugin_dir = installed(plugin_root)

    response = await restore_from("spoolman", SIGNED_SETTINGS_ZIP)

    assert response.status_code == 422
    assert response.json()["detail"].startswith("RuntimeError: ")
    assert (plugin_dir / SETTINGS).read_bytes() == SIGNED_SETTINGS


async def test_a_jinni_that_does_not_answer_is_unprocessable_with_nothing_written(
    plugin_root: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(jinni_client, "paths", _jinni_not_answering)
    plugin_dir = installed(plugin_root)

    response = await restore_from("spoolman", SIGNED_SETTINGS_ZIP)

    assert response.status_code == 422
    assert response.json()["detail"].startswith("ConnectionRefusedError: ")
    assert settings_left_changed(plugin_dir)


async def test_an_upload_the_printer_cannot_read_back_is_unprocessable(
    plugin_root: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The upload is spooled by the web server before the route runs, so reading it back is a
    read of the printer's own memory or flash."""
    monkeypatch.setattr(tempfile.SpooledTemporaryFile, "read", _spool_that_fails_to_read)
    plugin_dir = installed(plugin_root)

    response = await restore_from("spoolman", SIGNED_SETTINGS_ZIP)

    assert response.status_code == 422
    assert response.json()["detail"].startswith("OSError: ")
    assert settings_left_changed(plugin_dir)
