# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Deactivate and teardown: take Bespok3d off the printer, reversibly or completely.

deactivate_all stops every plugin and removes the include hooks but KEEPS the plugin files, writing
a marker so the next boot does not re-enable them (a reversible off-switch). teardown goes further:
it uninstalls every plugin and prunes the bespok3d config directory (keeping any user .cfg files,
or removing it whole when the user chose to remove settings and data),
the SSH caller then deletes the workspace. Both refuse mid-print and derive the plugin root from
vars['BESPOK3D']. Editing the printer's own config and pruning its include dirs is device-realm
mutation, so the daemon asks the jinni to do it (ADR-0037); the daemon owns only the $BESPOK3D tree
(the plugin dirs and the deactivated marker).
"""

import logging
from pathlib import Path

from .. import jinni_client
from ..safety import OperationContext, OperationKind
from .deactivation import neutralize_plugin
from .manifest import manifest_at
from .pair_guard import guard_jinni_can_remove_data
from .print_guard import guard_no_print
from .recovery import restart_services
from .settle_originals import COPIES_REMOVED_UNCHECKED, settle_or_drop_kept_originals
from .uninstaller import remove_all_plugins

GLOBAL_DEACTIVATED_MARKER = "etc/deactivated"
_log = logging.getLogger(__name__)


def _deactivate_plugin_dir(plugin_dir: Path, vars: dict[str, str]) -> None:
    if not plugin_dir.is_dir() or not (plugin_dir / "manifest.json").exists():
        return
    # Copies that cannot be checked are dropped, so switching off never writes an old firmware's
    # file back; recovery captures fresh ones when the plugins are switched on again.
    check_error = settle_or_drop_kept_originals(plugin_dir, manifest_at(plugin_dir), vars)
    if check_error is not None:
        _log.warning("%s: %s: %s", plugin_dir.name, COPIES_REMOVED_UNCHECKED, check_error)
    neutralize_plugin(plugin_dir, vars)


def _deactivate_plugins_in(plugin_root: Path, vars: dict[str, str]) -> None:
    if not plugin_root.exists():
        return
    for plugin_dir in plugin_root.iterdir():
        _deactivate_plugin_dir(plugin_dir, vars)


def _write_deactivated_marker(data_root: Path) -> None:
    marker = data_root / GLOBAL_DEACTIVATED_MARKER
    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.touch()


def deactivate_all(vars: dict[str, str]) -> None:
    """Stop all plugins and remove config hooks; leave plugin files intact."""
    guard_no_print()
    data_root = Path(vars["BESPOK3D"])
    _deactivate_plugins_in(data_root / "usr/local/plugins", vars)
    jinni_client.remove_bespok3d_includes()
    _write_deactivated_marker(data_root)


def teardown(vars: dict[str, str], remove_data: bool = False) -> None:
    """Uninstall all plugins and remove config hooks; SSH caller removes the workspace. Remove every
    plugin's effect and files first, drop the include hooks, THEN restart the core services once, so
    a full teardown bounces Klipper/Moonraker a single time into the final clean state rather than
    once per plugin (the restart storm). With `remove_data` the bespok3d config dir goes whole at
    the end, settings and plugin data included, once nothing loads from it any more."""
    # Guard at the top: remove_all_plugins removes unconditionally, with no per-plugin guard.
    guard_no_print()
    if remove_data:
        guard_jinni_can_remove_data()
    data_root = Path(vars["BESPOK3D"])
    plugin_root = data_root / "usr/local/plugins"
    restart_commands = remove_all_plugins(plugin_root, vars)
    jinni_client.remove_bespok3d_includes()
    if restart_commands:
        context = OperationContext(OperationKind.TEARDOWN)
        restart_services(plugin_root, restart_commands, vars, context)
    jinni_client.prune_bespok3d_config_dir()
    if remove_data:
        jinni_client.remove_bespok3d_config_dir()
