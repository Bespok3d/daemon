# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Putting back an installed plugin's changed files from a zip of just those files, at the HTTP
boundary the app calls."""
import io
import zipfile
from pathlib import Path

import pytest

from core.packages.integrity import CHECKSUM_MISMATCH, UNDECLARED_MEMBER
from tests.api.fake_spoolman_files import (
    SIGNED_SETTINGS_ZIP,
    installed,
    restore_from,
    settings_left_changed,
)
from tests.core.packages.fake_changed_plugin import SETTINGS, SIGNED_SETTINGS
from tests.fakes import FakeKlipperJinni
from tests.package_fixtures import zip_bytes

pytestmark = pytest.mark.usefixtures("daemon_acl", "restores_served_from_the_test_plugin_root")

_LOCAL_HEADER_SIZE = 30
# BFINAL set with the reserved block type, a deflate stream zlib refuses to decode.
_RESERVED_DEFLATE_BLOCK = 0xFF


def _signed_settings_with_a_damaged_stream() -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as restore_zip:
        restore_zip.writestr(SETTINGS, SIGNED_SETTINGS)
    damaged = bytearray(buffer.getvalue())
    damaged[_LOCAL_HEADER_SIZE + len(SETTINGS)] = _RESERVED_DEFLATE_BLOCK
    return bytes(damaged)


async def test_the_signed_file_is_put_back(plugin_root: Path) -> None:
    plugin_dir = installed(plugin_root)

    response = await restore_from("spoolman", SIGNED_SETTINGS_ZIP)

    assert (response.status_code, response.json()) == (200, {"restored": [SETTINGS]})
    assert (plugin_dir / SETTINGS).read_bytes() == SIGNED_SETTINGS


@pytest.mark.parametrize(
    ("restore_members", "reason", "refused_path"),
    [
        ({SETTINGS: b"not the signed bytes"}, CHECKSUM_MISMATCH, SETTINGS),
        ({SETTINGS: SIGNED_SETTINGS, "files/extra.sh": b"echo"}, UNDECLARED_MEMBER,
         "files/extra.sh"),
    ],
)
async def test_an_unsigned_zip_is_refused_with_the_integrity_refusal(
    plugin_root: Path, restore_members: dict[str, bytes], reason: str, refused_path: str,
) -> None:
    plugin_dir = installed(plugin_root)

    response = await restore_from("spoolman", zip_bytes(restore_members))

    assert response.status_code == 409
    assert response.json()["detail"] == {
        "error": "integrity", "plugin_id": "spoolman", "reason": reason, "paths": [refused_path],
    }
    assert settings_left_changed(plugin_dir)


async def test_a_running_print_refuses_the_restore(
    plugin_root: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(FakeKlipperJinni, "print_active", lambda _jinni: (True, "printing"))
    plugin_dir = installed(plugin_root)

    response = await restore_from("spoolman", SIGNED_SETTINGS_ZIP)

    assert response.status_code == 409
    assert response.json()["error"] == "blocked"
    assert settings_left_changed(plugin_dir)


async def test_an_upload_that_is_not_a_zip_is_a_bad_request(plugin_root: Path) -> None:
    installed(plugin_root)

    response = await restore_from("spoolman", b"not a zip")

    assert response.status_code == 400
    assert "did not unpack" in response.json()["detail"]


async def test_a_member_whose_stream_is_damaged_is_a_bad_request(plugin_root: Path) -> None:
    plugin_dir = installed(plugin_root)

    response = await restore_from("spoolman", _signed_settings_with_a_damaged_stream())

    assert response.status_code == 400
    assert "did not unpack" in response.json()["detail"]
    assert settings_left_changed(plugin_dir)
