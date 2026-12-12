# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""A made-up installed plugin whose listed files were changed on the printer, shared by the restore
tests so the refusals and the failures put back the same files."""
from pathlib import Path

from core.packages import restore
from tests.package_fixtures import file_entry, zip_bytes

BINARY = "files/daemon.bin"
SETTINGS = "files/settings.cfg"
RENDERED = "files/rendered.cfg"
SIGNED_BINARY = b"the signed binary"
SIGNED_SETTINGS = b"port = 7912\n"
CHANGED_BINARY = b"a binary someone changed"
CHANGED_SETTINGS = b"port = 1\n"
USER_RENDERED = b"port = 7912 as the user set it\n"


INSTALLED_MANIFEST = {
    "name": "spoolman", "version": "1.0",
    "install": {"templates": [{"from": "files/rendered.cfg.tmpl", "to": RENDERED}]},
    "files": [
        file_entry(BINARY, SIGNED_BINARY),
        file_entry(SETTINGS, SIGNED_SETTINGS),
        file_entry(RENDERED, b"the placeholder the template renders over"),
    ],
}


def installed(plugin_root: Path) -> Path:
    """The plugin with its three listed files changed on the printer since install."""
    plugin_dir = plugin_root / "spoolman"
    (plugin_dir / "files").mkdir(parents=True)
    (plugin_dir / BINARY).write_bytes(CHANGED_BINARY)
    (plugin_dir / SETTINGS).write_bytes(CHANGED_SETTINGS)
    (plugin_dir / RENDERED).write_bytes(USER_RENDERED)
    return plugin_dir


def zip_of(tmp_path: Path, members: dict[str, bytes]) -> Path:
    archive_path = tmp_path / "restore.zip"
    archive_path.write_bytes(zip_bytes(members))
    return archive_path


def restore_from(plugin_dir: Path, archive_path: Path) -> list[str]:
    with archive_path.open("rb") as restore_archive:
        return restore.restore_files(plugin_dir, INSTALLED_MANIFEST, restore_archive, {})
