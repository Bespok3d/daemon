# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Putting a checked package in the installed version's place, and taking off the printer what the
installed version placed there and the new one no longer does.

The new version's install phases place everything it lists. What only the old version listed is
nobody's to remove unless it goes here: a service the new version dropped would keep running from
a folder that is gone, and a link or an autostart link the new version dropped would point at a file
that is gone.
"""

import logging
from pathlib import Path

from ... import jinni_client
from ...results import item, phase
from ...safety import OperationContext, OperationKind
from ..archive import StagedPackage
from ..carry import carry_installed_state, left_behind
from ..placement import points_into, unwire_links
from ..recovery import restart_services
from ..start_commands import run_plugin_start_commands
from ..template_copies import template_sources
from ..wiring_record import forget_recorded_paths
from .retirement import Retirement, planned_retirement
from .staging import swap_in

_log = logging.getLogger(__name__)


def put_in_place(
    staged: StagedPackage, base_vars: dict[str, str], new_vars: dict[str, str],
) -> dict:
    """Stop what the new version dropped while its files are still there, swap the new version in,
    then unwire the links it dropped. Everything that can fail runs before the stops; a stop or a
    swap that still fails raises with the installed version back in its place and started again.
    From the swap on, a failure is the new version's install phase to report."""
    retirement = planned_retirement(staged.plugin_dir, staged.manifest, base_vars, new_vars)
    _carry_what_appeared_since_staging(staged)
    try:
        _stop_dropped_services(retirement.stops)
        swap_in(staged.staged_dir, staged.plugin_dir)
    except Exception:
        _start_installed_version_again(staged.plugin_dir, retirement, base_vars)
        raise
    return _retire_links(staged.plugin_dir, retirement.destinations)


def _stop_dropped_services(stops: list[str]) -> None:
    if stops:
        jinni_client.run_actions(stops)


def _start_installed_version_again(
    plugin_dir: Path, retirement: Retirement, base_vars: dict[str, str],
) -> None:
    """Start the whole installed version, not only what was stopped: its own `stop` commands pair
    with no single start. A start that fails too is logged, so the caller still sees why the
    update failed."""
    if not retirement.stops:
        return
    try:
        jinni_client.run_actions(retirement.module_loads)
        _phase, deferred = run_plugin_start_commands(retirement.starts, {})
        restart_services(plugin_dir.parent, deferred, base_vars,
                         OperationContext(OperationKind.INSTALL, plugin_dir.name))
    except Exception:
        _log.exception("the installed version of %s could not be started again", plugin_dir.name)


def _carry_what_appeared_since_staging(staged: StagedPackage) -> None:
    """The installed version's services keep running while the package is checked, so a file one
    of them made or replaced since the staged copy was filled is carried again just before the
    swap."""
    if staged.plugin_dir.is_dir():
        not_carried = left_behind(staged.plugin_dir, staged.manifest) | staged.shipped
        carry_installed_state(staged.plugin_dir, staged.staged_dir, not_carried,
                              template_sources(staged.manifest, staged.shipped))


def _retire_links(plugin_dir: Path, destinations: set[str]) -> dict:
    label = "links the new version no longer places"
    try:
        unwired = unwire_links(plugin_dir, destinations)
        forget_recorded_paths(plugin_dir, set(unwired))
    except Exception as refused:  # noqa: BLE001 - the new version is in place: reported, not raised
        return phase("retire", "Dropped links", [item(label, ok=False, output=str(refused))])
    still_wired = sorted(link for link in destinations if points_into(Path(link), plugin_dir))
    return phase("retire", "Dropped links",
                 [item(label, ok=not still_wired, output=", ".join(still_wired))])
