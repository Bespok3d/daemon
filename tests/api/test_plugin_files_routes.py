# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The hashes of an installed plugin's kept files at the HTTP boundary the app calls."""
import hashlib
from pathlib import Path

import pytest

from tests.api.fake_spoolman_files import hashes_of, installed
from tests.core.packages.fake_changed_plugin import CHANGED_SETTINGS, SETTINGS

pytestmark = pytest.mark.usefixtures("daemon_acl", "served_from_the_test_plugin_root")


async def test_the_hashes_of_the_kept_files_are_answered(plugin_root: Path) -> None:
    installed(plugin_root)

    response = await hashes_of("spoolman")

    assert response.status_code == 200
    assert response.json() == {"files": {SETTINGS: hashlib.sha256(CHANGED_SETTINGS).hexdigest()}}


async def test_a_plugin_that_is_not_there_has_no_hashes() -> None:
    response = await hashes_of("spoolman")

    assert (response.status_code, response.json()) == (404, {"detail": "spoolman"})
