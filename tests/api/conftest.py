# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Fixtures the plugin-file route tests opt into, so the routes read the test's plugin root."""
from pathlib import Path

import pytest

from core import packages
from core.packages import restore
from tests.api.fake_ownership_phase import ownership_fixed


@pytest.fixture
def served_from_the_test_plugin_root(plugin_root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(packages, "PLUGIN_ROOT", plugin_root)


@pytest.fixture
def restores_served_from_the_test_plugin_root(
    plugin_root: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The permission fix, which needs root on the printer, answers as done."""
    monkeypatch.setattr(packages, "PLUGIN_ROOT", plugin_root)
    monkeypatch.setattr(restore, "fix_ownership", ownership_fixed)
