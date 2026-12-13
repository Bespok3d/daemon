# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""User-variable handling has a canonical home in core.packages.user_vars (validation, the $VAR
expander, persistence to user_vars.json, the per-plugin venv var, and required-variable checks) and
stays reachable from the core.packages namespace as packages.validate_user_vars (the api consumes
it through the facade)."""
from pathlib import Path

import pytest

from core import packages
from core.packages import user_vars


def test_symbols_reexported_from_package_namespace() -> None:
    assert packages.validate_user_vars is user_vars.validate_user_vars


def test_validate_user_vars_accepts_valid_and_rejects_metacharacters() -> None:
    user_vars.validate_user_vars({"SERVER": "192.168.1.50:8000", "TAG": "opt_a@v1.0"})
    user_vars.validate_user_vars({"NOTIFY_EVENTS": "complete,error,cancelled"})
    with pytest.raises(ValueError):
        user_vars.validate_user_vars({"KEY": "value; rm -rf /"})


def test_user_vars_as_text_renders_a_number_and_a_toggle() -> None:
    rendered = user_vars.user_vars_as_text(
        {"SYNC_RATE": 5, "DENSITY": 1.24, "REPUSH": True, "CLEAR_ON_RUNOUT": False,
         "SERVER": "printer.local"}
    )
    assert rendered == {"SYNC_RATE": "5", "DENSITY": "1.24", "REPUSH": "true",
                        "CLEAR_ON_RUNOUT": "false", "SERVER": "printer.local"}
    user_vars.validate_user_vars(rendered)


def test_user_vars_as_text_leaves_an_unusable_value_to_the_validator() -> None:
    """Rendering never decides a value is acceptable, so a shape no config file can hold still gets
    refused, by the one check that names the setting the user has to fix."""
    rendered = user_vars.user_vars_as_text({"EVENTS": ["complete", "error"]})
    with pytest.raises(ValueError, match="EVENTS"):
        user_vars.validate_user_vars(rendered)


def test_expand_replaces_longest_key_first() -> None:
    vars = {"BESPOK3D": "/root", "BESPOK3D_KLIPPER": "/root/klipper"}
    assert user_vars.expand("$BESPOK3D_KLIPPER/main.cfg", vars) == "/root/klipper/main.cfg"


def test_persist_and_load_round_trip(tmp_path: Path) -> None:
    user_vars.persist_user_vars(tmp_path, {"SERVER": "10.0.0.1"})
    assert user_vars.load_user_vars(tmp_path) == {"SERVER": "10.0.0.1"}


def test_persist_skips_empty_and_load_defaults_to_empty(tmp_path: Path) -> None:
    user_vars.persist_user_vars(tmp_path, {})
    assert not (tmp_path / "user_vars.json").exists()
    assert user_vars.load_user_vars(tmp_path) == {}


def test_with_plugin_venv_exposes_venv_path() -> None:
    full_vars = user_vars.with_plugin_venv({"BESPOK3D": "/userdata/bespok3d"}, "spoolman")
    assert "PLUGIN_VENV" in full_vars
    assert full_vars["PLUGIN_VENV"].endswith("venv-plugins/spoolman")


def test_missing_required_vars_lists_required_and_absent() -> None:
    manifest = {
        "requires": {
            "variables": [
                {"name": "SERVER", "required": True},
                {"name": "MODE", "required": False},
                {"name": "TOKEN", "required": True},
            ]
        }
    }
    assert user_vars.missing_required_vars(manifest, {"SERVER": "set"}) == ["TOKEN"]


def test_declared_default_fills_a_setting_the_client_never_sent() -> None:
    manifest = {"name": "spoolman", "requires": {"variables": [
        {"name": "SPOOLMAN_LOGGING", "required": False, "default": "info"},
    ]}}

    assert user_vars.with_declared_defaults(manifest, {}) == {"SPOOLMAN_LOGGING": "info"}


def test_a_supplied_value_wins_over_the_declared_default() -> None:
    manifest = {"name": "spoolman", "requires": {"variables": [
        {"name": "SPOOLMAN_LOGGING", "required": False, "default": "info"},
    ]}}

    settings = user_vars.with_declared_defaults(manifest, {"SPOOLMAN_LOGGING": "debug"})

    assert settings == {"SPOOLMAN_LOGGING": "debug"}


def test_a_setting_the_user_cleared_stays_cleared() -> None:
    """Clearing a field is the user saying something, not the user saying nothing, so the manifest's
    default must not creep back in over it."""
    manifest = {"name": "spoolman", "requires": {"variables": [
        {"name": "SPOOLMAN_LOCATION", "required": False, "default": "printer"},
    ]}}

    assert user_vars.with_declared_defaults(manifest, {"SPOOLMAN_LOCATION": ""}) == {
        "SPOOLMAN_LOCATION": "",
    }


def test_a_non_text_default_is_rendered_the_way_a_config_file_holds_it() -> None:
    manifest = {"name": "notify", "requires": {"variables": [
        {"name": "NOTIFY_ENABLED", "required": False, "default": True},
        {"name": "NOTIFY_PORT", "required": False, "default": 8000},
    ]}}

    assert user_vars.with_declared_defaults(manifest, {}) == {
        "NOTIFY_ENABLED": "true", "NOTIFY_PORT": "8000",
    }


def test_a_user_setting_added_by_an_update_gets_its_default() -> None:
    """Saved settings from before an update lack the new setting; its default must still apply."""
    manifest = {"name": "camera-hw-accel", "requires": {"variables": []}, "config": [
        {"key": "WEBRTC_ENABLED", "type": "toggle", "default": "1"},
        {"key": "CAMERA_FREEZE_RECOVERY", "type": "toggle", "default": "1"},
    ]}

    assert user_vars.with_declared_defaults(manifest, {"WEBRTC_ENABLED": "0"}) == {
        "WEBRTC_ENABLED": "0", "CAMERA_FREEZE_RECOVERY": "1",
    }


def test_a_variable_default_wins_over_the_same_user_setting_default() -> None:
    manifest = {"name": "spoolman",
                "requires": {"variables": [{"name": "SPOOLMAN_MODE", "default": "auto"}]},
                "config": [{"key": "SPOOLMAN_MODE", "type": "select", "default": "manual"}]}

    assert user_vars.with_declared_defaults(manifest, {}) == {"SPOOLMAN_MODE": "auto"}


def test_a_required_setting_is_filled_from_its_default() -> None:
    manifest = {"name": "idle-timeout",
                "requires": {"variables": [{"name": "IDLE_TIMEOUT_SECONDS", "required": True}]},
                "config": [{"key": "IDLE_TIMEOUT_SECONDS", "type": "number", "default": "7200"}]}

    settings = user_vars.with_declared_defaults(manifest, {})

    assert settings == {"IDLE_TIMEOUT_SECONDS": "7200"}
    assert user_vars.missing_required_vars(manifest, settings) == []


def test_a_required_setting_cleared_by_the_client_is_still_missing() -> None:
    """A sent empty value wins over the default, so a cleared required setting is refused."""
    manifest = {"name": "idle-timeout",
                "requires": {"variables": [{"name": "IDLE_TIMEOUT_SECONDS", "required": True}]},
                "config": [{"key": "IDLE_TIMEOUT_SECONDS", "type": "number", "default": "7200"}]}

    settings = user_vars.with_declared_defaults(manifest, {"IDLE_TIMEOUT_SECONDS": ""})

    assert user_vars.missing_required_vars(manifest, settings) == ["IDLE_TIMEOUT_SECONDS"]


def test_a_required_setting_with_no_default_is_still_missing() -> None:
    manifest = {"name": "moonraker-notify",
                "requires": {"variables": [{"name": "APPRISE_URL", "required": True}]},
                "config": [{"key": "APPRISE_URL", "type": "url"}]}

    settings = user_vars.with_declared_defaults(manifest, {})

    assert user_vars.missing_required_vars(manifest, settings) == ["APPRISE_URL"]


def test_a_config_field_without_a_key_is_ignored() -> None:
    manifest = {"name": "odd", "config": [{"name": "MODE", "default": "auto"}]}

    assert user_vars.with_declared_defaults(manifest, {}) == {}


def test_refuse_missing_settings_names_the_required_setting_with_no_value() -> None:
    manifest = {"name": "spoolman", "requires": {"variables": [
        {"name": "SPOOLMAN_SERVER", "required": True},
        {"name": "SPOOLMAN_MODE", "required": False, "default": "auto"},
    ]}}

    with pytest.raises(packages.MissingSettingError) as refused:
        user_vars.refuse_missing_settings(manifest, {"SPOOLMAN_MODE": "auto"})

    assert refused.value.missing == ["SPOOLMAN_SERVER"]
    assert refused.value.plugin_id == "spoolman"


def test_refuse_missing_settings_passes_when_every_required_setting_has_a_value() -> None:
    manifest = {"name": "spoolman", "requires": {"variables": [
        {"name": "SPOOLMAN_SERVER", "required": True},
    ]}}

    user_vars.refuse_missing_settings(manifest, {"SPOOLMAN_SERVER": "http://spoolman:8000"})
