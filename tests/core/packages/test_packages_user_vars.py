# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""User-variable handling has a canonical home in core.packages.user_vars (validation, the $VAR
expander, persistence to user_vars.json, the per-plugin venv var); the required-setting check is in
core.packages.required_settings. It stays reachable from the core.packages namespace as
packages.validate_user_vars (the api consumes it through the facade)."""
from pathlib import Path

import pytest

from core import packages
from core.packages import required_settings, user_vars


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


NUMBERS_AS_THE_APP_WRITES_THEM = [
    (2.0, "2"), (0.5, "0.5"), (1e21, "1e+21"), (1e20, "100000000000000000000"), (1e-7, "1e-7"),
    (1e-6, "0.000001"), (1.2345678901234568e20, "123456789012345680000"), (-0.0, "0"),
    (-1.5e-10, "-1.5e-10"), (float("inf"), "Infinity"), (float("-inf"), "-Infinity"),
    (float("nan"), "NaN"), (5, "5"),
]


@pytest.mark.parametrize(("number", "text"), NUMBERS_AS_THE_APP_WRITES_THEM)
def test_a_number_is_written_the_way_the_app_writes_it(number: float, text: str) -> None:
    """The app's form starts a number at JavaScript's String(number); the printer must write the
    same text, or a plugin gets one config line from the app and another from the printer."""
    assert user_vars.setting_as_text(number) == text


def test_a_whole_number_a_client_sends_keeps_every_digit() -> None:
    """A long id sent as a JSON number is exact in Python, so it never passes through a double."""
    assert user_vars.setting_as_text(123456789012345678) == "123456789012345678"


def test_a_number_default_fills_in_as_the_app_writes_it() -> None:
    manifest = {"name": "fan", "config": [{"key": "FAN_SPEED", "type": "number", "default": 2.0}]}

    assert user_vars.with_declared_defaults(manifest, {}) == {"FAN_SPEED": "2"}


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
    assert required_settings.missing_required_vars(manifest, settings) == []


def test_a_required_setting_cleared_by_the_client_is_still_missing() -> None:
    """A sent empty value wins over the default, so a cleared required setting is refused."""
    manifest = {"name": "idle-timeout",
                "requires": {"variables": [{"name": "IDLE_TIMEOUT_SECONDS", "required": True}]},
                "config": [{"key": "IDLE_TIMEOUT_SECONDS", "type": "number", "default": "7200"}]}

    settings = user_vars.with_declared_defaults(manifest, {"IDLE_TIMEOUT_SECONDS": ""})

    assert required_settings.missing_required_vars(manifest, settings) == ["IDLE_TIMEOUT_SECONDS"]


def test_a_required_setting_with_no_default_is_still_missing() -> None:
    manifest = {"name": "moonraker-notify",
                "requires": {"variables": [{"name": "APPRISE_URL", "required": True}]},
                "config": [{"key": "APPRISE_URL", "type": "url"}]}

    settings = user_vars.with_declared_defaults(manifest, {})

    assert required_settings.missing_required_vars(manifest, settings) == ["APPRISE_URL"]


def test_a_setting_with_no_default_starts_empty_as_on_the_app_form() -> None:
    """The app sends an empty value for a field nobody filled; the printer must do the same for an
    op with no form, or the config file keeps the literal `$NAME` text."""
    manifest = {"name": "panda-pwr",
                "requires": {"variables": [{"name": "PANDA_PWR_TOKEN"}]},
                "config": [{"key": "PANDA_PWR_HOST", "type": "text"}]}

    assert user_vars.with_declared_defaults(manifest, {}) == {
        "PANDA_PWR_TOKEN": "", "PANDA_PWR_HOST": "",
    }


def test_a_config_field_without_a_key_is_ignored() -> None:
    manifest = {"name": "odd", "config": [{"name": "MODE", "default": "auto"}]}

    assert user_vars.with_declared_defaults(manifest, {}) == {}
