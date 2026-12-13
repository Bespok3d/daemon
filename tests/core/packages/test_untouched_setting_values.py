# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""A switch or a dropdown nobody set gets the value the app's form starts it at (the rule itself
is bespok3d-contract's, tested there): a switch its off value, a dropdown its first option. Any
declared default, and anything the client sent, wins over it. A required one is then never refused
as missing."""
from core.packages import required_settings, user_vars


def test_a_declared_default_wins_over_the_untouched_value() -> None:
    manifest = {"name": "spoolman", "config": [
        {"key": "MODE", "type": "select", "options": ["auto", "manual"], "default": "manual"},
        {"key": "REPUSH", "type": "toggle", "default": True},
    ]}

    assert user_vars.with_declared_defaults(manifest, {}) == {"MODE": "manual", "REPUSH": "true"}


def test_a_variable_default_wins_over_the_untouched_value() -> None:
    manifest = {"name": "spoolman",
                "requires": {"variables": [{"name": "MODE", "default": "manual"}]},
                "config": [{"key": "MODE", "type": "select", "options": ["auto", "manual"]}]}

    assert user_vars.with_declared_defaults(manifest, {}) == {"MODE": "manual"}


def test_a_null_variable_default_leaves_the_untouched_value() -> None:
    manifest = {"name": "spoolman",
                "requires": {"variables": [{"name": "MODE", "default": None, "required": True}]},
                "config": [{"key": "MODE", "type": "select", "options": ["auto", "manual"],
                            "required": True}]}

    settings = user_vars.with_declared_defaults(manifest, {})

    assert settings == {"MODE": "auto"}
    assert required_settings.missing_required_vars(manifest, settings) == []


def test_a_null_variable_default_alone_still_reads_as_empty() -> None:
    manifest = {"name": "spoolman", "requires": {"variables": [{"name": "HOST", "default": None}]}}

    assert user_vars.with_declared_defaults(manifest, {}) == {"HOST": ""}


def test_a_value_the_client_sent_wins_over_the_untouched_value() -> None:
    manifest = {"name": "spoolman", "config": [
        {"key": "MODE", "type": "select", "options": ["auto", "manual"]},
    ]}

    assert user_vars.with_declared_defaults(manifest, {"MODE": "manual"}) == {"MODE": "manual"}


def test_a_required_switch_or_dropdown_with_no_default_is_never_missing() -> None:
    """The app never shows these fields empty, so an op without the form must not be refused."""
    manifest = {"name": "spoolman", "config": [
        {"key": "MODE", "type": "select", "options": ["auto", "manual"], "required": True},
        {"key": "REPUSH", "type": "toggle", "required": True},
    ]}

    settings = user_vars.with_declared_defaults(manifest, {})

    assert required_settings.missing_required_vars(manifest, settings) == []


def test_a_variable_default_a_config_file_cannot_hold_leaves_the_untouched_value() -> None:
    manifest = {"name": "spoolman",
                "requires": {"variables": [{"name": "MODE", "default": ["manual"]}]},
                "config": [{"key": "MODE", "type": "select", "options": ["auto", "manual"]}]}

    assert user_vars.with_declared_defaults(manifest, {}) == {"MODE": "auto"}
