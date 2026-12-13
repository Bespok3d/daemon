# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The record, beside the saved settings, of the ones saved empty because nobody chose a value.

The saved settings alone cannot say who wrote an empty value: the app's form and the daemon both
write one for a setting left as it came, and a user who clears a field writes the same text. Only
the blank nobody chose gives way when a newer version of the plugin brings a default for it, so
which blanks those are is written down at the moment it is still known (untouched_blanks).
"""

import json
from pathlib import Path
from typing import cast

UNTOUCHED_BLANKS_FILE = "untouched_blanks.json"


def load_untouched_blanks(plugin_dir: Path) -> frozenset[str] | None:
    """The settings saved empty that nobody chose, or None for settings saved before the record."""
    path = plugin_dir / UNTOUCHED_BLANKS_FILE
    if not path.exists():
        return None
    return frozenset(cast(list[str], json.loads(path.read_text())))


def persist_untouched_blanks(plugin_dir: Path, setting_names: frozenset[str]) -> None:
    (plugin_dir / UNTOUCHED_BLANKS_FILE).write_text(json.dumps(sorted(setting_names)))
