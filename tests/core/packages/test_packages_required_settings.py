# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The required-setting check (core.packages.required_settings): a setting the manifest marks
required, in `requires.variables` or in a `config` field, must have a value."""
import pytest

from core import packages
from core.packages import required_settings, user_vars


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
    assert required_settings.missing_required_vars(manifest, {"SERVER": "set"}) == ["TOKEN"]


def test_a_setting_required_only_in_the_settings_list_is_missing_without_a_value() -> None:
    """A manifest may mark a setting required only in its `config` fields, the app's form."""
    manifest = {"name": "panda-pwr", "requires": {"variables": [{"name": "PANDA_PWR_HOST"}]},
                "config": [{"key": "PANDA_PWR_HOST", "type": "text", "required": True}]}

    settings = user_vars.with_declared_defaults(manifest, {})

    assert required_settings.missing_required_vars(manifest, settings) == ["PANDA_PWR_HOST"]


def test_a_required_setting_locked_on_the_form_still_needs_a_value() -> None:
    """`userEditable: false` locks a field after install, not before: the app asks for it at
    install like any required field, so the daemon refuses an install that arrives without it."""
    manifest = {"name": "panda-pwr", "config": [
        {"key": "PANDA_PWR_HOST", "type": "text", "required": True, "userEditable": False},
    ]}

    assert required_settings.missing_required_vars(manifest, {}) == ["PANDA_PWR_HOST"]


def test_a_setting_required_only_in_the_settings_list_is_filled_from_its_default() -> None:
    manifest = {"name": "panda-breath", "config": [
        {"key": "M191_WAIT_LIMIT_MINUTES", "type": "number", "required": True, "default": 30},
    ]}

    settings = user_vars.with_declared_defaults(manifest, {})

    assert required_settings.missing_required_vars(manifest, settings) == []


def test_a_setting_required_in_both_places_is_named_once() -> None:
    manifest = {"name": "spoolman",
                "requires": {"variables": [{"name": "SPOOLMAN_SERVER", "required": True},
                                           {"name": "SPOOLMAN_TOKEN", "required": True}]},
                "config": [{"key": "SPOOLMAN_SERVER", "type": "text", "required": True},
                           {"key": "SPOOLMAN_MODE", "type": "select", "required": True}]}

    assert required_settings.missing_required_vars(manifest, {}) == [
        "SPOOLMAN_SERVER", "SPOOLMAN_TOKEN", "SPOOLMAN_MODE",
    ]


def test_refuse_missing_settings_refuses_a_setting_required_only_in_the_settings_list() -> None:
    manifest = {"name": "panda-pwr", "config": [
        {"key": "PANDA_PWR_HOST", "type": "text", "required": True},
        {"key": "HISTORY_DAYS", "type": "number"},
    ]}

    with pytest.raises(packages.MissingSettingError) as refused:
        required_settings.refuse_missing_settings(manifest, {"HISTORY_DAYS": "7"})

    assert refused.value.missing == ["PANDA_PWR_HOST"]


def test_refuse_missing_settings_names_the_required_setting_with_no_value() -> None:
    manifest = {"name": "spoolman", "requires": {"variables": [
        {"name": "SPOOLMAN_SERVER", "required": True},
        {"name": "SPOOLMAN_MODE", "required": False, "default": "auto"},
    ]}}

    with pytest.raises(packages.MissingSettingError) as refused:
        required_settings.refuse_missing_settings(manifest, {"SPOOLMAN_MODE": "auto"})

    assert refused.value.missing == ["SPOOLMAN_SERVER"]
    assert refused.value.plugin_id == "spoolman"


def test_refuse_missing_settings_passes_when_every_required_setting_has_a_value() -> None:
    manifest = {"name": "spoolman", "requires": {"variables": [
        {"name": "SPOOLMAN_SERVER", "required": True},
    ]}}

    required_settings.refuse_missing_settings(manifest, {"SPOOLMAN_SERVER": "http://spoolman:8000"})


@pytest.mark.parametrize("marker", [True, "true", 1, [], {}])
def test_any_required_marker_the_app_reads_as_yes_asks_for_a_value(marker: object) -> None:
    """The app's install form reads `required` the JavaScript way, so a "true" written as text asks
    for the value there; the printer must refuse it empty too, on either list."""
    variable = {"name": "spoolman", "requires": {"variables": [
        {"name": "SPOOLMAN_SERVER", "required": marker}]}}
    setting_field = {"name": "spoolman", "config": [
        {"key": "SPOOLMAN_SERVER", "type": "text", "required": marker}]}

    assert required_settings.missing_required_vars(variable, {}) == ["SPOOLMAN_SERVER"]
    assert required_settings.missing_required_vars(setting_field, {}) == ["SPOOLMAN_SERVER"]


@pytest.mark.parametrize("marker", [False, None, 0, "", float("nan")])
def test_a_required_marker_the_app_reads_as_no_asks_for_nothing(marker: object) -> None:
    manifest = {"name": "spoolman", "requires": {"variables": [
        {"name": "SPOOLMAN_SERVER", "required": marker}]},
        "config": [{"key": "SPOOLMAN_SERVER", "type": "text", "required": marker}]}

    assert required_settings.missing_required_vars(manifest, {}) == []
