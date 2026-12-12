# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The last word on each update in a batch, once the batch's single restart has judged it: a plugin
still installed and working drops the version it replaced, and one the safety net switched off
gets that version back, so a failed update never leaves the user with neither version running.
"""

from pathlib import Path

from ..batch_progress import BatchProgress
from .staging import cut_off_plugin_names
from .update_outcome import kept_or_undone

_NOT_KEPT = "the update could not be finished, so the installed version was put back"


def settled_updates(
    plugin_root: Path, results: list[dict], base_vars: dict[str, str], progress: BatchProgress,
) -> tuple[list[dict], list[str]]:
    """Every row as it ends, and the restart commands of the versions put back. Only a plugin that
    still holds a replaced version is touched, so a row naming no installed plugin never is."""
    holding = set(cut_off_plugin_names(plugin_root))
    settled = [_kept_or_put_back(plugin_root, row, base_vars) if row["plugin_id"] in holding
               else (row, []) for row in results]
    for put_back_row in [row for row, _restarts in settled
                         if row["plugin_id"] in holding and not row["ok"]]:
        progress.outcome(put_back_row)
    return ([row for row, _restarts in settled],
            [command for _row, restarts in settled for command in restarts])


def _kept_or_put_back(
    plugin_root: Path, row: dict, base_vars: dict[str, str],
) -> tuple[dict, list[str]]:
    put_back, restarts = kept_or_undone(plugin_root / row["plugin_id"], True, row["ok"], base_vars)
    if not put_back:
        return row, []
    reason = row.get("reason") or _NOT_KEPT
    return {**row, "ok": False, "reason": reason, "log": [*row["log"], *put_back]}, restarts
