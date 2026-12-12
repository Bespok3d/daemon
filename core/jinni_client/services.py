# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The init-system half of the jinni contract surface (ADR-0037): where the device keeps a plugin's
boot scripts, and the words that drive one.

The daemon names a TIER (`kernel-module` or `service`), which carries its ordering intent and
nothing else; every init-system fact (the script name, the registration path, the start and stop
words) is the jinni's answer. That is what lets a systemd box answer with a unit file and
`systemctl` without a line changing here. Read verbs: the daemon executes what they describe through
the actuation verbs in `actuation.py`.

A jinni older than these verbs does not have them, and a new daemon never breaks an old printer:
every printer such a jinni runs on boots with SysV, so the SysV answers stand in for it.
"""
from collections.abc import Callable
from typing import Any, cast

import protocol

from . import services_sysv
from .dispatch import route


def service_status(name: str, tier: str) -> dict[str, str]:
    """Where the device's init system keeps one plugin boot script: the name it takes, the path it
    is written to inside the plugin, and the path that registers it for boot. The daemon supplies
    only the tier ('kernel-module' or 'service'), which carries its ordering intent and nothing
    about the init system itself."""
    answer = _answered("service_status", [name, tier], services_sysv.service_status)
    return cast(dict[str, str], answer)


def service_register(name: str, tier: str) -> dict[str, str]:
    answer = _answered("service_register", [name, tier], services_sysv.service_register)
    return cast(dict[str, str], answer)


def service_deregister(name: str, tier: str) -> dict[str, str]:
    answer = _answered("service_deregister", [name, tier], services_sysv.service_deregister)
    return cast(dict[str, str], answer)


def service_control(name: str, tier: str, action: str) -> str:
    answer = _answered("service_control", [name, tier, action], services_sysv.service_control)
    return cast(str, answer)


def service_user(service: dict) -> str:
    """The real user the printer runs a plugin service as. Only a jinni that advertises the
    service's runas class installs it, and every such jinni answers this verb."""
    return cast(str, route("service_user", [service]))


def _answered(verb: str, args: list[str], sysv_answer: Callable[..., Any]) -> Any:
    """The jinni's answer, or the SysV one when the jinni predates the services verbs."""
    try:
        return route(verb, args)
    except (AttributeError, protocol.ProtocolError) as refusal:
        if not _predates_the_verb(verb, refusal):
            raise
    return sysv_answer(*args)


def _predates_the_verb(verb: str, refusal: Exception) -> bool:
    """Whether the jinni refused because it has no such method. An old jinni's text is frozen on the
    printers that run it, and it is the only sign there is: in process the call raises
    AttributeError, over the socket the jinni sends that error's text back. Any other failure is a
    real one and is raised."""
    return f"has no attribute '{verb}'" in str(refusal)
