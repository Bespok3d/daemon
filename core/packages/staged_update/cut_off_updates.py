# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Put right, when the daemon starts, every update a crash or a power cut stopped part way.

Such an update still holds the installed version in its replaced slot, or the new version in its
rolled-back slot. The update never finished, so the installed version is put back and re-applied,
and its services start again at once rather than at that plugin's next install.

It runs at startup and nowhere else: no other operation runs yet, so nothing is mid-swap in a slot
this reads as cut off.
"""

from pathlib import Path

from ...safety import OperationContext, OperationKind
from ..print_guard import guard_no_print
from ..recovery import restart_services
from .rollback import roll_back_contained
from .staging import cut_off_plugin_names


def put_right_cut_off_updates(plugin_root: Path, vars: dict[str, str]) -> list[dict]:
    """One put-back phase per cut-off update, then the services row, or nothing when none was."""
    plugin_names = cut_off_plugin_names(plugin_root)
    if not plugin_names:
        return []
    guard_no_print()
    put_back = [roll_back_contained(plugin_root / plugin_name, vars)
                for plugin_name in plugin_names]
    phases = [rolled_back for rolled_back, _deferred in put_back]
    deferred = list(dict.fromkeys(cmd for _phase, cmds in put_back for cmd in cmds))
    if not deferred:
        return phases
    return [*phases, restart_services(plugin_root, deferred, vars,
                                      OperationContext(kind=OperationKind.RECOVER))]

