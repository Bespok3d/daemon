# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Putting a checked package in the installed version's place, and taking off the printer what the
installed version placed there and the new one no longer does.

The new version's install phases place everything it lists. What only the old version listed is
nobody's to remove unless it goes here: a service the new version dropped would keep running from
a folder that is gone, and a link or an autostart link the new version dropped would point at a file
that is gone.
"""

from dataclasses import dataclass
from pathlib import Path

from .. import jinni_client
from ..intent import normalize_install
from ..results import item, phase
from .archive import StagedPackage
from .carry import carry_installed_state, left_behind
from .manifest import readable_manifest
from .placement import points_into, unwire_links
from .staging import swap_in
from .user_vars import expand, load_user_vars, with_plugin_venv
from .wiring_record import forget_recorded_paths, recorded_links


@dataclass(frozen=True)
class Retirement:
    """What the installed version placed that the new version does not."""

    stops: list[str]
    destinations: set[str]


NOTHING_TO_RETIRE = Retirement(stops=[], destinations=set())


def put_in_place(
    staged: StagedPackage, base_vars: dict[str, str], new_vars: dict[str, str],
) -> dict:
    """Stop what the new version dropped while its files are still there, swap the new version in,
    then unwire the links it dropped. Everything that can fail runs before the stops; a swap that
    still fails raises with the installed version back in its place, and what it stopped comes
    back up at the next boot, its autostart links untouched. From the swap on, a failure is the new
    version's install phase to report."""
    retirement = planned_retirement(staged.plugin_dir, staged.manifest, base_vars, new_vars)
    _carry_what_appeared_since_staging(staged)
    if retirement.stops:
        jinni_client.run_actions(retirement.stops)
    swap_in(staged.staged_dir, staged.plugin_dir)
    return _retire_links(staged.plugin_dir, retirement.destinations)


def _carry_what_appeared_since_staging(staged: StagedPackage) -> None:
    """The installed version's services keep running while the package is checked, so a file one
    of them made since the staged copy was filled is carried again just before the swap."""
    if staged.plugin_dir.is_dir():
        left_out = left_behind(staged.plugin_dir, staged.manifest)
        carry_installed_state(staged.plugin_dir, staged.staged_dir, left_out)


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


def planned_retirement(
    plugin_dir: Path, new_manifest: dict, base_vars: dict[str, str], new_vars: dict[str, str],
) -> Retirement:
    """An installed manifest that cannot be read, or whose install no longer resolves, names
    nothing to stop; the links the jinni recorded are then all there is to go by, and the new
    version's install phases wire again the ones it lists."""
    if not plugin_dir.is_dir():
        return NOTHING_TO_RETIRE
    old_manifest = readable_manifest(plugin_dir)
    if old_manifest is None:
        return Retirement(stops=[], destinations=recorded_links(plugin_dir))
    old_vars = with_plugin_venv({**base_vars, **load_user_vars(plugin_dir)}, plugin_dir.name)
    try:
        old_ops = _install_ops(old_manifest)
        new_ops = _install_ops(new_manifest)
    except ValueError:
        return Retirement(stops=[], destinations=recorded_links(plugin_dir))
    old_links = {_link_destination(link, old_vars) for link in old_ops["symlinks"]}
    new_links = {_link_destination(link, new_vars) for link in new_ops["symlinks"]}
    old_stops = _expanded(old_ops["stops"] + old_manifest.get("stop", []), old_vars)
    new_stops = _expanded(new_ops["stops"] + new_manifest.get("stop", []), new_vars)
    return Retirement(
        stops=[stop for stop in old_stops if stop not in new_stops],
        destinations=(old_links | recorded_links(plugin_dir)) - new_links,
    )


def _install_ops(manifest: dict) -> dict:
    return normalize_install(manifest.get("install", {}), jinni_client.variant_facts())


def _link_destination(link: dict, vars: dict[str, str]) -> str:
    return str(Path(expand(link["to"], vars)))


def _expanded(commands: list[str], vars: dict[str, str]) -> list[str]:
    return [expand(command, vars) for command in commands]
