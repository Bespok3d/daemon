# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""An installed plugin with one listed file changed on the printer, and the two plugin-file routes
called the way the app calls them, shared by the hashes and the restore route tests."""
import hashlib
import json
from pathlib import Path

import httpx

from api import app
from tests.core.packages.fake_changed_plugin import CHANGED_SETTINGS, SETTINGS, SIGNED_SETTINGS
from tests.fake_owner import ISSUED_TOKEN
from tests.package_fixtures import zip_bytes

SIGNED_SETTINGS_ZIP = zip_bytes({SETTINGS: SIGNED_SETTINGS})


def installed(plugin_root: Path) -> Path:
    plugin_dir = plugin_root / "spoolman"
    (plugin_dir / "files").mkdir(parents=True)
    (plugin_dir / SETTINGS).write_bytes(CHANGED_SETTINGS)
    signed_entry = {"path": SETTINGS, "sha256": hashlib.sha256(SIGNED_SETTINGS).hexdigest()}
    manifest = {"name": "spoolman", "version": "1.0", "files": [signed_entry]}
    (plugin_dir / "manifest.json").write_text(json.dumps(manifest))
    return plugin_dir


def settings_left_changed(plugin_dir: Path) -> bool:
    """Nothing was written: the settings file still holds the change made on the printer."""
    return (plugin_dir / SETTINGS).read_bytes() == CHANGED_SETTINGS


def _client() -> httpx.AsyncClient:
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test",
        headers={"Authorization": f"Bearer {ISSUED_TOKEN}"},
    )


async def hashes_of(plugin_id: str) -> httpx.Response:
    async with _client() as client:
        return await client.get(f"/plugins/{plugin_id}/file-hashes")


async def restore_from(plugin_id: str, restore_zip: bytes) -> httpx.Response:
    async with _client() as client:
        upload = {"file": ("restore.zip", restore_zip, "application/zip")}
        return await client.post(f"/plugins/{plugin_id}/restore-files", files=upload)
