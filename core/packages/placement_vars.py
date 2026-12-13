# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The variables a plugin's files are placed with."""

from .user_vars import with_layout_winning, with_plugin_venv


def placement_vars(layout: dict[str, str], settings: dict[str, str],
                   plugin_id: str) -> dict[str, str]:
    """The printer's layout over the plugin's own settings, plus the path of its Python venv."""
    return with_plugin_venv(with_layout_winning(layout, settings), plugin_id)
