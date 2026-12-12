# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Write a generated init.d script into a plugin's tree, shared by the managed-service and
kernel-module loaders.

Both concerns ask the jinni to render a boot script (a service init script, a module loader) and
drop it where the jinni says that tier's boot scripts live, before the daemon registers it for
boot. The gating on
the printer's capability flag and the script CONTENT belong to each caller; this owns only the write
mechanic (containment, parent dir, write, executable mode) and the per-script phase item, so the two
callers do not carry a second copy of it.

The script name is manifest input: a service or kernel module names itself and the daemon renders
that name into a boot script the printer runs as root at every boot. Containment is the same rule
the package members answer to, so it is the same function. The script is written root's alone
(`root_only.py`): the printer runs it as root, and the plugin runs as the runtime user.
"""

from collections.abc import Callable
from pathlib import Path

from ..autostart import kmodule_placement, service_placement
from ..results import item
from .members import stays_contained, stays_inside_its_parent_dir
from .root_only import write_root_only

ESCAPING_SCRIPT_NAME = "not a script name inside the plugin's own init.d dir"
ESCAPING_SCRIPT_SOURCE = "not a path to that script inside the plugin's own dir"


def write_init_script(
    plugin_dir: Path, placement: dict[str, str], render: Callable[[], str]
) -> dict:
    """Render the script and write it executable where the jinni places that tier's boot scripts,
    reporting the outcome as one phase item. `render` is a thunk so a render error is reported,
    never raised."""
    script_name = placement["script"]
    if not stays_inside_its_parent_dir(script_name):
        return item(f"{script_name}: {ESCAPING_SCRIPT_NAME}", ok=False)
    source = placement["source"]
    if not _is_the_scripts_own_path(plugin_dir, source, script_name):
        return item(f"{script_name}: {ESCAPING_SCRIPT_SOURCE}", ok=False)
    try:
        write_root_only(plugin_dir, source, render())
    except Exception as exc:
        return item(f"{script_name}: {exc}", ok=False)
    return item(script_name, ok=True)


def boot_script_sources(plugin_dir: Path, raw_install: dict) -> set[str]:
    """Where, inside the plugin, each boot script its install declares is written."""
    return {placement["source"] for placement in boot_script_placements(plugin_dir, raw_install)}


def boot_script_placements(plugin_dir: Path, raw_install: dict) -> list[dict[str, str]]:
    """Where each boot script its install declares is written and registered for boot. A place the
    write would refuse holds no boot script, so it is left out."""
    placements = [
        *(service_placement(service) for service in raw_install.get("service", [])),
        *(kmodule_placement(kmodule) for kmodule in raw_install.get("kmodule", [])),
    ]
    return [
        placement for placement in placements
        if _is_the_scripts_own_path(plugin_dir, placement["source"], placement["script"])
    ]


def _is_the_scripts_own_path(plugin_dir: Path, source: str, script_name: str) -> bool:
    """The jinni's answer is trusted no more than the manifest: the path it names has to stay in the
    plugin and end in the script it named, or the boot script would land somewhere else."""
    return Path(source).name == script_name and stays_contained(plugin_dir, source)
