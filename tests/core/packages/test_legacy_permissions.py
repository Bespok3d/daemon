# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""An older-format install section is held to the permission list too: each link, directory and
command needs the permission of the one fixed place or command shape it points at, and an entry no
permission covers refuses the plugin, at install and in a batch. Recovery never asks."""

import json
from pathlib import Path

import pytest

from core import packages
from core.packages.batch_refusals import refused_packages
from core.packages.errors import PlacementError
from core.packages.legacy_permissions import legacy_permissions
from core.packages.permission_refusal import permission_refusal
from core.packages.recovery import reapply
from core.packages.recovery.reapply import ServiceLedger
from tests.package_fixtures import package_bytes

PLAIN_REFUSAL = "does more on the printer than it asks permission for"
PLUGIN_ID = "cam"
OWN_DIR = "$BESPOK3D/usr/local/plugins/cam"
AUTOSTART_SCRIPT = "$BESPOK3D/etc/init.d/autostart/s65cam"
RUNTIME_USER = "lava"


def _link(target: str, source: str = "files/thing") -> dict:
    return {"from": source, "to": target}


def _manifest(install: dict, stop: list[str] | None = None) -> dict:
    return {"name": PLUGIN_ID, "version": "0.1.0", "install": install, "stop": stop or []}


def _needs(install: dict, stop: list[str] | None = None) -> set[str] | None:
    return legacy_permissions(PLUGIN_ID, _manifest(install, stop), RUNTIME_USER)


def test_a_link_into_klippers_config_needs_klipper_config() -> None:
    assert _needs({"symlinks": [_link("$BESPOK3D_KLIPPER/cam.cfg")]}) == {"klipper-config"}


def test_a_boot_script_link_needs_managed_service() -> None:
    assert _needs({"symlinks": [_link(AUTOSTART_SCRIPT)]}) == {"managed-service"}


def test_a_udev_rule_link_needs_udev_rule() -> None:
    assert _needs({"symlinks": [_link("/etc/udev/rules.d/99-cam.rules")]}) == {"udev-rule"}


def test_the_web_interface_link_named_after_the_plugin_needs_web_asset() -> None:
    assert _needs({"symlinks": [_link(f"/home/lava/{PLUGIN_ID}")]}) == {"web-asset"}


def test_the_web_interface_link_follows_the_user_the_jinni_names() -> None:
    manifest = _manifest({"symlinks": [_link(f"/home/lava/{PLUGIN_ID}")]})

    assert legacy_permissions(PLUGIN_ID, manifest, "pi") is None
    assert legacy_permissions(PLUGIN_ID, manifest, "") is None


def test_the_web_interface_link_through_the_layout_user_needs_web_asset() -> None:
    assert _needs({"symlinks": [_link(f"/home/$RUNTIME_USER/{PLUGIN_ID}")]}) == {"web-asset"}


@pytest.mark.parametrize("target", ["/home/$RUNTIME_USER/other", "/home/$RUNTIME_USER/cam/x"])
def test_another_folder_through_the_layout_user_is_not_covered(target: str) -> None:
    assert _needs({"symlinks": [_link(target)]}) is None


@pytest.mark.parametrize("script", ["s10bespok3d-daemon", "s05cam", "S65cam"])
def test_a_boot_script_outside_the_service_tier_is_not_covered(script: str) -> None:
    assert _needs({"symlinks": [_link(f"$BESPOK3D/etc/init.d/autostart/{script}")]}) is None


@pytest.mark.parametrize("setting", [
    {"name": "BESPOK3D_KLIPPER", "default": "/etc"},
    {"name": "BESPOK3D_KLIPPER/x"},
    {"key": "BESPOK3D", "default": "/"},
])
def test_a_setting_named_after_a_layout_path_leaves_the_entries_unreadable(setting: dict) -> None:
    holder = "config" if "key" in setting else "requires"
    declared = [setting] if holder == "config" else {"variables": [setting]}
    manifest = {**_manifest({"symlinks": [_link("$BESPOK3D_KLIPPER/cam.cfg")]}), holder: declared}

    assert legacy_permissions(PLUGIN_ID, manifest, RUNTIME_USER) is None


@pytest.mark.parametrize("default", ["8080; reboot", "$(reboot)", "a|b"])
def test_a_setting_default_carrying_shell_text_leaves_the_commands_unreadable(
    default: str,
) -> None:
    install = {"start": [f"sh {OWN_DIR}/files/s90cam start $CAM_PORT"]}
    manifest = {
        **_manifest(install), "config": [{"key": "CAM_PORT", "default": default}],
    }

    assert legacy_permissions(PLUGIN_ID, manifest, RUNTIME_USER) is None


def test_a_default_a_config_file_cannot_hold_is_never_written_so_it_is_not_read() -> None:
    install = {"start": [f"sh {OWN_DIR}/files/s90cam start $CAM_PORT"]}
    manifest = {
        **_manifest(install), "config": [{"key": "CAM_PORT", "default": ["8080; reboot"]}],
    }

    assert legacy_permissions(PLUGIN_ID, manifest, RUNTIME_USER) == {"managed-service"}


@pytest.mark.parametrize("field", [
    {"key": "CAM_PORT", "type": "toggle", "offValue": "8080; reboot"},
    {"key": "CAM_PORT", "type": "select", "options": ["$(reboot)", "8080"]},
])
def test_a_switch_or_dropdown_starting_on_shell_text_leaves_the_commands_unreadable(
    field: dict,
) -> None:
    install = {"start": [f"sh {OWN_DIR}/files/s90cam start $CAM_PORT"]}
    manifest = {**_manifest(install), "config": [field]}

    assert legacy_permissions(PLUGIN_ID, manifest, RUNTIME_USER) is None


def test_a_switch_or_dropdown_starting_on_plain_text_keeps_the_commands_readable() -> None:
    install = {"start": [f"sh {OWN_DIR}/files/s90cam start $CAM_PORT $CAM_ON"]}
    manifest = {**_manifest(install), "config": [
        {"key": "CAM_PORT", "type": "select", "options": ["8080", "8081"]},
        {"key": "CAM_ON", "type": "toggle"},
    ]}

    assert legacy_permissions(PLUGIN_ID, manifest, RUNTIME_USER) == {"managed-service"}


def test_settings_do_not_matter_to_a_plugin_with_no_older_format_entry() -> None:
    manifest = {
        **_manifest({"place": [{"from": "files/cam.cfg", "to": "klipper-config"}]}),
        "config": [{"key": "MQTT_TOPIC", "default": "printer/#"}],
        "requires": {"variables": [{"name": "BESPOK3D_CAM"}]},
    }

    assert legacy_permissions(PLUGIN_ID, manifest, RUNTIME_USER) == set()


def test_safe_setting_defaults_keep_the_entries_readable() -> None:
    install = {"start": [f"sh {OWN_DIR}/files/s90cam start $CAM_PORT"]}
    manifest = {
        **_manifest(install),
        "config": [{"key": "CAM_PORT", "default": 8080}, "stray"],
        "requires": {"variables": [{"name": "CAM_HOST", "default": "cam.local"}]},
    }

    assert legacy_permissions(PLUGIN_ID, manifest, RUNTIME_USER) == {"managed-service"}


@pytest.mark.parametrize("target", ["/home/lava/other", "/home/lava/cam/x", "/home/lava/.ssh"])
def test_any_other_link_under_the_home_folder_is_not_covered(target: str) -> None:
    assert _needs({"symlinks": [_link(target)]}) is None


def test_bin_and_html_links_inside_the_plugins_own_folder_need_nothing() -> None:
    links = [_link(f"{OWN_DIR}/bin", "files/bin"), _link(f"{OWN_DIR}/html", "files/html")]

    assert _needs({"symlinks": links}) == set()


@pytest.mark.parametrize("target", [
    OWN_DIR, "$BESPOK3D_PLUGINS/cam", f"{OWN_DIR}/../other", "$BESPOK3D/usr/local/plugins/other/x",
])
def test_a_link_onto_the_plugin_folder_itself_or_out_of_it_is_not_covered(target: str) -> None:
    assert _needs({"symlinks": [_link(target)]}) is None


@pytest.mark.parametrize("source", ["/etc/shadow", "files/../../etc/shadow", "$HOME/x"])
def test_a_link_from_outside_the_package_is_not_covered(source: str) -> None:
    assert _needs({"symlinks": [_link("$BESPOK3D_KLIPPER/cam.cfg", source)]}) is None


def test_starting_and_stopping_its_own_service_needs_managed_service() -> None:
    install = {
        "symlinks": [_link(AUTOSTART_SCRIPT)],
        "start": [f"sh {OWN_DIR}/files/etc/init.d/s90cam start $CAM_PORT"],
    }

    assert _needs(install, stop=[f"{AUTOSTART_SCRIPT} stop"]) == {"managed-service"}


def test_a_boot_script_the_plugin_did_not_link_is_not_its_own_service() -> None:
    assert _needs({"start": [f"{AUTOSTART_SCRIPT} restart"]}) is None


@pytest.mark.parametrize("command", [
    "/etc/init.d/S61moonraker restart", "$BESPOK3D/etc/init.d/lmdctl restart",
])
def test_restarting_a_printer_service_needs_restart(command: str) -> None:
    assert _needs({}, stop=[command]) == {"restart"}


@pytest.mark.parametrize("command", [
    "rm -rf /", "echo hi", "/etc/init.d/S61moonraker restart; rm -rf /",
    f"sh {OWN_DIR}/files/s90cam start; reboot",
])
def test_any_other_command_is_not_covered(command: str) -> None:
    assert _needs({"start": [command]}) is None


def test_a_patch_is_never_covered() -> None:
    patch = {"file": "$KLIPPER/klippy/toolhead.py", "patch": "p.patch"}

    assert _needs({"patches": [patch]}) is None


def test_a_directory_counts_only_inside_the_plugins_own_folder() -> None:
    assert _needs({"dirs": [f"{OWN_DIR}/cache"]}) == set()
    assert _needs({"dirs": ["$BESPOK3D_KLIPPER/sub"]}) is None


def test_a_template_counts_only_between_the_packages_own_files() -> None:
    assert _needs({"templates": [{"from": "files/a.tmpl", "to": "a.conf"}]}) == set()
    assert _needs({"templates": [{"from": "files/a.tmpl", "to": "/etc/passwd"}]}) is None


def test_a_plugin_missing_an_older_format_permission_is_refused_in_plain_words() -> None:
    install = {"symlinks": [_link("/etc/udev/rules.d/99-cam.rules")]}
    manifest = {**_manifest(install), "permissions": []}

    assert PLAIN_REFUSAL in (permission_refusal(PLUGIN_ID, manifest) or "")


def test_a_plugin_listing_its_older_format_permissions_is_accepted() -> None:
    install = {"symlinks": [_link("/etc/udev/rules.d/99-cam.rules")]}
    manifest = {**_manifest(install), "permissions": ["udev-rule"]}

    assert permission_refusal(PLUGIN_ID, manifest) is None


def test_an_entry_no_permission_covers_is_refused_whatever_the_list_holds() -> None:
    manifest = {**_manifest({"start": ["echo hi"]}), "permissions": ["managed-service", "restart"]}

    assert PLAIN_REFUSAL in (permission_refusal(PLUGIN_ID, manifest) or "")


def test_install_refuses_an_uncovered_older_format_entry_with_nothing_kept(
    tmp_path: Path, plugin_root: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(packages, "PLUGIN_ROOT", plugin_root)
    package_path = tmp_path / "cam.b3"
    install = {"symlinks": [_link("/home/lava/.profile")]}
    manifest = {**_manifest(install), "permissions": ["web-asset"]}
    package_path.write_bytes(package_bytes(manifest, {"files/thing": "payload\n"}))

    with pytest.raises(PlacementError, match=PLAIN_REFUSAL):
        packages.install(package_path, {"BESPOK3D": str(tmp_path / "b3d")})

    assert not (plugin_root / PLUGIN_ID).exists()


def test_a_batch_refuses_an_unlisted_older_format_permission(plugin_root: Path) -> None:
    manifest = {**_manifest({"symlinks": [_link("$BESPOK3D_KLIPPER/cam.cfg")]}), "permissions": []}

    refused = refused_packages(plugin_root, [(Path("cam.b3"), manifest)], {}, printer_flags=set())

    assert PLAIN_REFUSAL in refused[PLUGIN_ID]


def test_recovery_re_applies_an_older_format_plugin_no_permission_covers(tmp_path: Path) -> None:
    manifest = {**_manifest({"start": ["echo hi"]}), "permissions": []}
    plugin_dir = tmp_path / PLUGIN_ID
    plugin_dir.mkdir()
    (plugin_dir / "manifest.json").write_text(json.dumps(manifest))

    result, _deferred = reapply.recover_one(plugin_dir, manifest, ServiceLedger(set(), set()), {})

    assert result["ok"] is True
