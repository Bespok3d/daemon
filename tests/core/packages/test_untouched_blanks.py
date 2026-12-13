# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""A setting saved empty because it came that way takes the default a later version declares for it,
while a value the user chose, an emptied value or default included, stays (untouched_blanks.py)."""

from pathlib import Path

from core.packages import batch_one, installer, reconfigurer, user_vars
from core.packages.untouched_blanks import NOTHING_SAVED, PluginSettings, settings_to_apply
from tests.package_fixtures import package_bytes

INSTALL_STUB: dict[str, list[object]] = {
    "dirs": [], "symlinks": [], "patches": [], "start": [], "templates": [],
}


def _host_manifest(version: str, host_field: dict) -> dict:
    return {"name": "panda-pwr", "version": version, "install": INSTALL_STUB,
            "config": [{"key": "PANDA_PWR_HOST", "type": "text", **host_field}]}


def _package(folder: Path, manifest: dict) -> Path:
    folder.mkdir()
    package_path = folder / "panda-pwr.b3"
    package_path.write_bytes(package_bytes(manifest, {"files/panda.cfg": "panda\n"}))
    return package_path


def _installed(tmp_path: Path, installed_field: dict, saved_host: str) -> Path:
    plugin_root = tmp_path / "plugins"
    plugin_root.mkdir()
    installed = _package(tmp_path / "installed", _host_manifest("0.1.0", installed_field))
    installer.run_install(plugin_root, installed, {}, {"PANDA_PWR_HOST": saved_host})
    return plugin_root


def _saved_host_after_updating(tmp_path: Path, plugin_root: Path, sent_host: str) -> str:
    newer = _package(tmp_path / "newer", _host_manifest("0.2.0", {"default": "panda.local"}))

    installer.run_install(plugin_root, newer, {}, {"PANDA_PWR_HOST": sent_host})

    return user_vars.load_user_vars(plugin_root / "panda-pwr")["PANDA_PWR_HOST"]


def _saved_host_after_update(tmp_path: Path, installed_field: dict, saved_host: str) -> str:
    plugin_root = _installed(tmp_path, installed_field, saved_host)
    return _saved_host_after_updating(tmp_path, plugin_root, saved_host)


def test_an_empty_setting_nobody_chose_takes_the_default_a_newer_version_declares(
    tmp_path: Path,
) -> None:
    assert _saved_host_after_update(tmp_path, {}, "") == "panda.local"


def test_a_default_the_user_emptied_stays_empty_after_an_update(tmp_path: Path) -> None:
    assert _saved_host_after_update(tmp_path, {"default": "old.local"}, "") == ""


def test_a_value_the_user_typed_stays_after_an_update(tmp_path: Path) -> None:
    assert _saved_host_after_update(tmp_path, {}, "10.0.0.7") == "10.0.0.7"


def test_an_update_in_a_batch_gives_an_empty_setting_nobody_chose_the_new_default(
    tmp_path: Path,
) -> None:
    plugin_root = tmp_path / "plugins"
    plugin_root.mkdir()
    installed = _package(tmp_path / "installed", _host_manifest("0.1.0", {}))
    installer.run_install(plugin_root, installed, {}, {"PANDA_PWR_HOST": ""})
    newer = _package(tmp_path / "newer", _host_manifest("0.2.0", {"default": "panda.local"}))

    result, _deferred = batch_one.apply_one(
        plugin_root, {}, newer, {"PANDA_PWR_HOST": ""}, lambda _phase: None,
    )

    assert result["ok"] is True
    assert user_vars.load_user_vars(plugin_root / "panda-pwr") == {"PANDA_PWR_HOST": "panda.local"}


def test_a_value_the_user_cleared_stays_empty_after_an_update(tmp_path: Path) -> None:
    plugin_root = _installed(tmp_path, {}, "10.0.0.7")
    reconfigurer.run_reconfigure(plugin_root, "panda-pwr", {}, {"PANDA_PWR_HOST": ""})

    assert _saved_host_after_updating(tmp_path, plugin_root, "") == ""


def test_a_reconfigure_that_leaves_a_blank_as_it_came_still_lets_the_default_in(
    tmp_path: Path,
) -> None:
    plugin_root = _installed(tmp_path, {}, "")
    reconfigurer.run_reconfigure(plugin_root, "panda-pwr", {}, {"PANDA_PWR_HOST": ""})

    assert _saved_host_after_updating(tmp_path, plugin_root, "") == "panda.local"


def test_settings_saved_before_the_record_let_a_blank_the_installed_version_starts_with_go(
    tmp_path: Path,
) -> None:
    plugin_root = _installed(tmp_path, {}, "")
    (plugin_root / "panda-pwr" / "untouched_blanks.json").unlink()

    assert _saved_host_after_updating(tmp_path, plugin_root, "") == "panda.local"


def test_a_default_emptied_by_the_user_stays_through_a_version_without_a_default() -> None:
    emptied = PluginSettings({"PANDA_PWR_HOST": ""}, frozenset())
    without_default = settings_to_apply(emptied, _host_manifest("0.2.0", {}),
                                        {"PANDA_PWR_HOST": ""})

    newest = settings_to_apply(without_default, _host_manifest("0.3.0", {"default": "a.local"}),
                               {"PANDA_PWR_HOST": ""})

    assert newest.values == {"PANDA_PWR_HOST": ""}


def test_a_first_install_keeps_an_empty_value_the_form_showed_at_a_default() -> None:
    manifest = _host_manifest("0.1.0", {"default": "panda.local"})

    applied = settings_to_apply(NOTHING_SAVED, manifest, {"PANDA_PWR_HOST": ""})

    assert applied == PluginSettings({"PANDA_PWR_HOST": ""}, frozenset())


def test_a_first_install_records_a_blank_the_form_showed_empty() -> None:
    applied = settings_to_apply(NOTHING_SAVED, _host_manifest("0.1.0", {}), {"PANDA_PWR_HOST": ""})

    assert applied.untouched_blanks == {"PANDA_PWR_HOST"}


def test_a_setting_nobody_sent_and_that_starts_empty_is_recorded_as_nobodys_choice() -> None:
    applied = settings_to_apply(NOTHING_SAVED, _host_manifest("0.1.0", {}), {})

    assert applied == PluginSettings({"PANDA_PWR_HOST": ""}, frozenset({"PANDA_PWR_HOST"}))


def test_an_empty_variable_nobody_chose_takes_the_newer_default() -> None:
    saved = PluginSettings({"SPOOLMAN_LOGGING": ""}, frozenset({"SPOOLMAN_LOGGING"}))
    newer = {"name": "spoolman",
             "requires": {"variables": [{"name": "SPOOLMAN_LOGGING", "default": "info"}]}}

    applied = settings_to_apply(saved, newer, {"SPOOLMAN_LOGGING": ""})

    assert applied == PluginSettings({"SPOOLMAN_LOGGING": "info"}, frozenset())
