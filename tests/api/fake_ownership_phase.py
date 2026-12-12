# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The permission fix's answer, done or failed: on the printer it needs root, so a test stands in
for it."""
from pathlib import Path

from core.results import item, phase


def ownership_fixed(plugin_dir: Path, _manifest: dict, _vars: dict[str, str]) -> dict:
    return _ownership_phase(plugin_dir, done=True)


def ownership_not_fixed(plugin_dir: Path, _manifest: dict, _vars: dict[str, str]) -> dict:
    return _ownership_phase(plugin_dir, done=False)


def _ownership_phase(plugin_dir: Path, *, done: bool) -> dict:
    chown = item(f"chown -R lava {plugin_dir.name}", ok=done)
    return phase("ownership", "Permissions", [chown])
