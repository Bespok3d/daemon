# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""What the installed version placed on the printer that the new version no longer does: the
services to stop before the swap, the links to unwire after it, and how to start again the services
it stopped when the swap fails.
"""

from dataclasses import dataclass
from pathlib import Path

from ... import jinni_client
from ...intent import normalize_install
from ..manifest import readable_manifest
from ..placement_vars import placement_vars
from ..user_vars import expand, load_user_vars
from ..wiring_record import recorded_links


@dataclass(frozen=True)
class Retirement:
    """What the installed version placed that the new version does not. `module_loads` and `starts`
    are the installed version's own, expanded: a plugin's `stop` commands pair with no single
    start, so the whole installed version is started again when a stop or the swap fails."""

    stops: list[str]
    destinations: set[str]
    module_loads: list[str]
    starts: list[str]


NOTHING_TO_RETIRE = Retirement(stops=[], destinations=set(), module_loads=[], starts=[])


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
        return _links_only(plugin_dir)
    old_vars = placement_vars(base_vars, load_user_vars(plugin_dir), plugin_dir.name)
    try:
        old_ops = _install_ops(old_manifest)
        new_ops = _install_ops(new_manifest)
    except ValueError:
        return _links_only(plugin_dir)
    old_links = {_link_destination(link, old_vars) for link in old_ops["symlinks"]}
    new_links = {_link_destination(link, new_vars) for link in new_ops["symlinks"]}
    old_stops = _expanded(old_ops["stops"] + old_manifest.get("stop", []), old_vars)
    new_stops = _expanded(new_ops["stops"] + new_manifest.get("stop", []), new_vars)
    return Retirement(
        stops=[stop for stop in old_stops if stop not in new_stops],
        destinations=(old_links | recorded_links(plugin_dir)) - new_links,
        module_loads=_expanded(old_ops["module_loads"], old_vars),
        starts=_expanded(old_ops["start"], old_vars),
    )


def _links_only(plugin_dir: Path) -> Retirement:
    return Retirement(stops=[], destinations=recorded_links(plugin_dir), module_loads=[], starts=[])


def _install_ops(manifest: dict) -> dict:
    return normalize_install(manifest.get("install", {}), jinni_client.variant_facts())


def _link_destination(link: dict, vars: dict[str, str]) -> str:
    return str(Path(expand(link["to"], vars)))


def _expanded(commands: list[str], vars: dict[str, str]) -> list[str]:
    return [expand(command, vars) for command in commands]
