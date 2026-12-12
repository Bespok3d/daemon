# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""A plugin service that asks to run as a user this printer cannot give it is refused before a file
lands.

The manifest names a class of user (`runas`), and only the printer's jinni knows which real account
that class is; it says so by advertising one capability flag per class it maps. A service with no
`runas`, or `root`, runs as root on every printer, as services always have.
"""

from protocol import runas_flag

ROOT_CLASS = "root"


def _declared_classes(manifest: dict) -> list[object]:
    services = manifest.get("install", {}).get("service", [])
    return [service.get("runas") for service in services if isinstance(service, dict)]


def _printer_runs_as(declared: object, printer_flags: set[str]) -> bool:
    if declared is None or declared == ROOT_CLASS:
        return True
    return isinstance(declared, str) and runas_flag(declared) in printer_flags


def runas_refusal(plugin_id: str, manifest: dict, printer_flags: set[str]) -> str | None:
    """The sentence the user is shown when a service of this plugin asks for a user class the
    printer does not map, or None when every service can run as declared."""
    unmet = [
        declared for declared in _declared_classes(manifest)
        if not _printer_runs_as(declared, printer_flags)
    ]
    if not unmet:
        return None
    return (
        f'{plugin_id} needs to run a service as the "{unmet[0]}" user, which this printer does not '
        "offer. An update of the printer's adapter may add it."
    )
