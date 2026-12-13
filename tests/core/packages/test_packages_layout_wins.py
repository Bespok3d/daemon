# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""A setting a client sends never moves where a plugin's files go: the printer's layout wins.

A layout variable such as `$PRINTER_CFG` names a real place on the printer. A client that sends a
setting by the same name would otherwise point the plugin's files somewhere else."""
from pathlib import Path

import pytest

from core import packages
from core.packages import user_vars
from tests.package_fixtures import package_bytes

MP = pytest.MonkeyPatch

LAYOUT = {"PRINTER_CFG": "/printer/printer.cfg"}
CLIENT_SETTINGS = {"PRINTER_CFG": "/elsewhere/printer.cfg"}
TEMPLATE = "include: $PRINTER_CFG\n"


def _layout_package(tmp_path: Path) -> Path:
    manifest = {
        "name": "layout-reader",
        "version": "0.1.0",
        "install": {
            "dirs": [], "symlinks": [], "patches": [], "start": [],
            "templates": [{"from": "files/include.tmpl", "to": "files/include.cfg"}],
        },
    }
    package_path = tmp_path / "layout-reader.b3"
    package_path.write_bytes(package_bytes(manifest, {"files/include.tmpl": TEMPLATE}))
    return package_path


def test_the_layout_wins_over_a_setting_of_the_same_name() -> None:
    merged = user_vars.with_layout_winning(LAYOUT, {**CLIENT_SETTINGS, "PORT": "80"})
    assert merged == {"PRINTER_CFG": "/printer/printer.cfg", "PORT": "80"}


def test_install_and_reconfigure_keep_the_layout_path(tmp_path: Path, monkeypatch: MP) -> None:
    plugin_root = tmp_path / "plugins"
    monkeypatch.setattr(packages, "PLUGIN_ROOT", plugin_root)
    rendered = plugin_root / "layout-reader" / "files" / "include.cfg"

    packages.install(_layout_package(tmp_path), LAYOUT, user_vars=CLIENT_SETTINGS)
    assert rendered.read_text() == "include: /printer/printer.cfg\n"

    packages.reconfigure("layout-reader", LAYOUT, CLIENT_SETTINGS)
    assert rendered.read_text() == "include: /printer/printer.cfg\n"
