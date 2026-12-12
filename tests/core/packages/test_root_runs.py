# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Root runs a plugin's files through a root service, a kernel module, an older `start` or `stop`
command, a link into an init.d folder or a program on its command path; a plugin with none of them
runs nothing as root."""

import pytest

from core.packages.root_runs import root_runs_plugin_files

KLIPPER_SERVICE = {"name": "worker", "command": "/usr/bin/worker", "runas": "klipper"}
KLIPPER_ONLY = {"service": [KLIPPER_SERVICE]}


@pytest.mark.parametrize("manifest", [
    {"install": {"service": [{"name": "worker", "command": "/usr/bin/worker"}]}},
    {"install": {"service": [KLIPPER_SERVICE, {**KLIPPER_SERVICE, "name": "x", "runas": "root"}]}},
    {"install": {"kmodule": [{"name": "tun", "module": "tun"}]}},
    {"install": {"start": ["sh $BESPOK3D_PLUGINS/camera/files/s65camera restart"]}},
    {"install": KLIPPER_ONLY, "stop": ["sh $BESPOK3D_PLUGINS/camera/files/stop.sh"]},
    {"install": {"symlinks": [{"from": "files/s65", "to": "$BESPOK3D/etc/init.d/autostart/s65"}]}},
    {"install": {"symlinks": [{"from": "files/boot", "to": "$BESPOK3D/etc/init.d"}]}},
    {"install": {**KLIPPER_ONLY, "place": [{"class": "system-bin", "src": "files/bin/curl"}]}},
])
def test_root_runs_the_files_of_a_plugin_that_has_it_run_anything(manifest: dict) -> None:
    assert root_runs_plugin_files(manifest)


@pytest.mark.parametrize("manifest", [
    {},
    {"install": KLIPPER_ONLY, "stop": []},
    {"install": {"symlinks": [{"from": "files/a.cfg", "to": "$BESPOK3D_KLIPPER/a.cfg"}]}},
    {"install": {"symlinks": [{"from": "files/a.cfg", "to": "$BESPOK3D/etc/not-init.d/a"}]}},
    {"install": {"place": [{"class": "klipper-config", "src": "files/a.cfg"}], "start": []}},
])
def test_root_runs_nothing_of_a_plugin_that_has_it_run_nothing(manifest: dict) -> None:
    assert not root_runs_plugin_files(manifest)
