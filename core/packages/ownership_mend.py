# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Put every installed plugin's owners right when the daemon starts.

A plugin an older daemon installed may still let the runtime user change files root runs or reads.
Waiting for its next update would leave that open, so each start mends every plugin at once.
"""

from pathlib import Path

from .manifest import installed_manifest_dirs, readable_manifest
from .ownership import fix_ownership


def mend_installed_ownership(
    plugin_root: Path, vars: dict[str, str],
) -> dict[str, dict]:
    """The ownership phase of each installed plugin, by plugin id. One whose manifest cannot be
    read is left as it is: what it runs is not known."""
    readable = [(plugin_dir, readable_manifest(plugin_dir))
                for plugin_dir in installed_manifest_dirs(plugin_root)]
    return {plugin_dir.name: fix_ownership(plugin_dir, manifest, vars)
            for plugin_dir, manifest in readable if manifest is not None}
