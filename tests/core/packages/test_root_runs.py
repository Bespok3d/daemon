# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Root runs a plugin's files through a root service, a kernel module, an older `start` or `stop`
command, a link into an init.d folder or a system folder, or a program on its command path; a
plugin with none of them runs nothing as root.

Before, a link into a system folder other than init.d (a udev rule, a program on root's path), a
link a setting, a layout folder or `..` aimed there, a link at a folder above a system folder, a
link left by an earlier setting, a link at or into a Bespok3d folder root runs or reads (its `etc`,
`bin` and Python folders, the daemon's code, any plugin's folder) or the Bespok3d folder itself,
and a `system-bin` program set in a variant were missed, so the runtime user kept files root reads
or runs. A web interface module is served to the browser, so root runs none of it."""

import json
from pathlib import Path

import pytest

from core.packages.root_runs import root_runs_installed_plugin, root_runs_plugin_files

KLIPPER_SERVICE = {"name": "worker", "command": "/usr/bin/worker", "runas": "klipper"}
KLIPPER_ONLY = {"service": [KLIPPER_SERVICE]}
U1_LAYOUT = {
    "BESPOK3D": "/userdata/bespok3d",
    "BESPOK3D_PLUGINS": "/userdata/bespok3d/usr/local/plugins",
    "BESPOK3D_KLIPPER": "/oem/printer_data/config/bespok3d/klipper",
    "PRINTER_CFG": "/oem/printer_data/config/printer.cfg",
    "PYTHON_SITE_PACKAGES": "/usr/lib/python3.11/site-packages",
}


def _linking_to(target: str) -> dict:
    return {"install": {**KLIPPER_ONLY, "symlinks": [{"from": "files/x", "to": target}]}}


@pytest.mark.parametrize("manifest", [
    {"install": {"service": [{"name": "worker", "command": "/usr/bin/worker"}]}},
    {"install": {"service": [KLIPPER_SERVICE, {**KLIPPER_SERVICE, "name": "x", "runas": "root"}]}},
    {"install": {"kmodule": [{"name": "tun", "module": "tun"}]}},
    {"install": {"start": ["sh $BESPOK3D_PLUGINS/camera/files/s65camera restart"]}},
    {"install": KLIPPER_ONLY, "stop": ["sh $BESPOK3D_PLUGINS/camera/files/stop.sh"]},
    {"install": {"symlinks": [{"from": "files/s65", "to": "$BESPOK3D/etc/init.d/autostart/s65"}]}},
    {"install": {"symlinks": [{"from": "files/boot", "to": "$BESPOK3D/etc/init.d"}]}},
    {"install": {**KLIPPER_ONLY, "place": [{"class": "system-bin", "src": "files/bin/curl"}]}},
    {"install": {**KLIPPER_ONLY, "place": [{"class": "web-location", "src": "files/feed.conf"}]}},
    {"install": {**KLIPPER_ONLY, "place": [{"class": "kernel-module", "src": "files/tun.ko"}]}},
    _linking_to("/etc/udev/rules.d/99-cam.rules"),
    _linking_to("/usr/bin/tool"),
    _linking_to("//etc/./profile.d/x.sh"),
    _linking_to("/home/lava/../../etc/udev/rules.d/99-cam.rules"),
    _linking_to("$BESPOK3D/../../etc/profile.d/x.sh"),
    _linking_to("$PYTHON_SITE_PACKAGES/worker"),
    _linking_to("/var"),
    _linking_to("/"),
    _linking_to("rules.d/99-cam.rules"),
    _linking_to("$NOT_A_LAYOUT_FOLDER/x"),
    _linking_to("$BESPOK3D/etc"),
    _linking_to("$BESPOK3D"),
    _linking_to("$BESPOK3D/usr/../etc"),
    _linking_to("$BESPOK3D/etc/nginx/locations/feed.conf"),
    _linking_to("$BESPOK3D/bin/tool"),
    _linking_to("$BESPOK3D/venv/lib/python3.11/site-packages/worker.py"),
    _linking_to("$BESPOK3D/var/lib/daemon/core/main.py"),
    _linking_to("$BESPOK3D/var/lib"),
    _linking_to("$BESPOK3D/auth/acl.json"),
    _linking_to("$BESPOK3D/run/worker.pid"),
    _linking_to("$BESPOK3D/var/db/x"),
    _linking_to("$BESPOK3D/var/active-watch/x"),
    _linking_to("$BESPOK3D/usr/local/plugins/printer-guard/start.sh"),
    _linking_to("$BESPOK3D_PLUGINS/x/manifest.json"),
    _linking_to("$BESPOK3D/usr/local"),
    _linking_to("/var/db/dhcpcd/../../../venv/x.pth"),
    _linking_to("/home/lava/../lava/fluidd"),
    _linking_to("$BESPOK3D_KLIPPER/x/../a.cfg"),
    {"install": {**KLIPPER_ONLY, "place": [{"name": "tool", "class": "bin", "variants": [
        {"when": {"arch": "aarch64"}, "src": "files/tool", "class": "system-bin"}]}]}},
])
def test_root_runs_the_files_of_a_plugin_that_has_it_run_anything(manifest: dict) -> None:
    assert root_runs_plugin_files(manifest, U1_LAYOUT, set())


def test_root_runs_the_files_of_a_plugin_a_setting_links_into_a_system_folder() -> None:
    manifest = _linking_to("$RULES_FOLDER/99-cam.rules")

    assert root_runs_plugin_files(manifest, {"RULES_FOLDER": "../../etc/udev/rules.d"}, set())
    assert root_runs_plugin_files(manifest, {"RULES_FOLDER": "/etc/udev/rules.d"}, set())
    assert not root_runs_plugin_files(manifest, {"RULES_FOLDER": "/home/lava/rules"}, set())


@pytest.mark.parametrize("runas", ["klipper", "default"])
def test_a_klipper_user_service_is_root_s_only_where_the_klipper_user_is_root(runas: str) -> None:
    manifest = {"install": {"service": [{**KLIPPER_SERVICE, "runas": runas}]}}

    assert not root_runs_plugin_files(manifest, {**U1_LAYOUT, "RUNTIME_USER": "lava"}, set())
    assert root_runs_plugin_files(manifest, {**U1_LAYOUT, "RUNTIME_USER": "root"}, set())


def test_a_setting_cannot_make_the_klipper_user_root() -> None:
    manifest = {"install": KLIPPER_ONLY}
    layout = {**U1_LAYOUT, "RUNTIME_USER": "root"}

    assert root_runs_plugin_files(manifest, layout, set(), {"RUNTIME_USER": "lava"})


def test_a_setting_named_like_the_bespok3d_folder_does_not_hide_a_system_folder() -> None:
    manifest = _linking_to("/usr/bin/tool")

    assert root_runs_plugin_files(manifest, U1_LAYOUT, set(), {"BESPOK3D": "/"})
    assert root_runs_plugin_files(manifest, U1_LAYOUT, set(), {"BESPOK3D": ""})


def test_a_bespok3d_folder_inside_a_system_folder_keeps_its_links_root_s() -> None:
    layout_in_usr = {"BESPOK3D": "/usr/data/x/../bespok3d"}

    assert root_runs_plugin_files(_linking_to("/usr/data/bespok3d/plugins/x"), layout_in_usr, set())
    assert root_runs_plugin_files(_linking_to("/usr/data/bespok3d/etc"), layout_in_usr, set())


@pytest.mark.parametrize("manifest", [
    {},
    {"install": KLIPPER_ONLY, "stop": []},
    _linking_to("$BESPOK3D_KLIPPER/a.cfg"),
    _linking_to("$PRINTER_CFG"),
    _linking_to("$BESPOK3D/var/lib/worker/state.db"),
    _linking_to("$BESPOK3D/usr/local/share/x"),
    _linking_to("$BESPOK3D/usr/local/plugins-cache/x"),
    {"install": {"place": [{"class": "klipper-config", "src": "files/a.cfg"}], "start": []}},
    _linking_to("/home/lava/fluidd"),
    _linking_to("/etcetera/x"),
    {"install": {**KLIPPER_ONLY, "place": [{"class": "ui-module", "src": "files/ui/x.mjs"}]}},
])
def test_root_runs_nothing_of_a_plugin_that_has_it_run_nothing(manifest: dict) -> None:
    assert not root_runs_plugin_files(manifest, U1_LAYOUT, set())


def _record_links(plugin_dir: Path, links: list[str]) -> None:
    steps = [{"action": "unlink", "path": link} for link in links]
    (plugin_dir / "wiring.json").write_text(json.dumps({"reversions": steps}))


def test_a_link_wired_into_a_system_folder_before_a_reconfigure_still_counts(
    tmp_path: Path,
) -> None:
    _record_links(tmp_path, ["/etc/udev/rules.d/99-cam.rules"])

    root_runs, _ = root_runs_installed_plugin(tmp_path, {"install": KLIPPER_ONLY}, U1_LAYOUT, set())

    assert root_runs


def test_a_link_wired_at_the_bespok3d_etc_folder_still_counts(tmp_path: Path) -> None:
    _record_links(tmp_path, ["/userdata/bespok3d/etc"])

    root_runs, _ = root_runs_installed_plugin(tmp_path, {"install": KLIPPER_ONLY}, U1_LAYOUT, set())

    assert root_runs


def test_a_link_wired_through_a_printer_link_with_a_step_up_still_counts(tmp_path: Path) -> None:
    _record_links(tmp_path, ["/var/db/dhcpcd/../../../venv/x.pth"])

    root_runs, _ = root_runs_installed_plugin(tmp_path, {"install": KLIPPER_ONLY}, U1_LAYOUT, set())

    assert root_runs


def test_the_plugins_own_boot_registration_does_not_count(tmp_path: Path) -> None:
    _record_links(tmp_path, ["/etc/init.d/S99worker", "/home/lava/fluidd"])
    registrations = {"/etc/init.d/./S99worker"}

    root_runs, _ = root_runs_installed_plugin(
        tmp_path, {"install": KLIPPER_ONLY}, U1_LAYOUT, registrations)

    assert not root_runs


def test_a_link_wired_over_a_file_in_another_plugins_folder_still_counts(tmp_path: Path) -> None:
    _record_links(tmp_path, ["/userdata/bespok3d/usr/local/plugins/printer-guard/start.sh"])

    root_runs, _ = root_runs_installed_plugin(tmp_path, {"install": KLIPPER_ONLY}, U1_LAYOUT, set())

    assert root_runs


def test_unreadable_saved_settings_keep_the_plugin_for_root(tmp_path: Path) -> None:
    (tmp_path / "user_vars.json").write_text("{not json")

    root_runs, reported = root_runs_installed_plugin(
        tmp_path, {"install": KLIPPER_ONLY}, U1_LAYOUT, set())

    assert root_runs
    assert [entry["ok"] for entry in reported] == [False]
