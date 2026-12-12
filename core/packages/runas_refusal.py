# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""A plugin service that asks to run as a user this printer cannot give it is refused before a file
lands.

The manifest names a class of user (`runas`), and only the printer's jinni knows which real account
that class is; it says so by advertising one capability flag per class it maps. A service with no
`runas`, or `root`, runs as root on every printer, as services always have.
"""

from bespok3d_contract import coded_refusal

from protocol import runas_flag

_ROOT_CLASS = "root"


def _declared_classes(manifest: dict) -> list[object]:
    services = manifest.get("install", {}).get("service", [])
    return [service.get("runas") for service in services if isinstance(service, dict)]


def runs_as_root(declared: object) -> bool:
    return declared is None or declared == _ROOT_CLASS


def printer_runs_as(declared: object, printer_flags: set[str]) -> bool:
    """Whether the printer can run a service as the declared class: root always, any other class
    only when the jinni advertises that it maps it."""
    if runs_as_root(declared):
        return True
    return isinstance(declared, str) and runas_flag(declared) in printer_flags


def runas_refusal(plugin_id: str, manifest: dict, printer_flags: set[str]) -> str | None:
    """The coded refusal the user is shown when a service of this plugin asks for a user class
    the printer does not map, or None when every service can run as declared."""
    unmet = sorted({
        str(declared) for declared in _declared_classes(manifest)
        if not printer_runs_as(declared, printer_flags)
    })
    if not unmet:
        return None
    sentence = _unmet_users_sentence(plugin_id, unmet)
    return coded_refusal("runas_unmapped", {"plugin": plugin_id, "users": unmet}, sentence)


def _unmet_users_sentence(plugin_id: str, unmet: list[str]) -> str:
    if len(unmet) == 1:
        return (
            f'{plugin_id} needs to run a service as the "{unmet[0]}" user, which this printer does '
            "not offer. An update of the printer's adapter may add it."
        )
    named = ", ".join(f'"{runas_class}"' for runas_class in unmet[:-1])
    return (
        f'{plugin_id} needs to run services as the {named} and "{unmet[-1]}" users, which this '
        "printer does not offer. An update of the printer's adapter may add them."
    )
