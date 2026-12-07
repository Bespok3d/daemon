# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The SysV answers to the services verbs, for a jinni that predates them.

Every printer such a jinni runs on boots with SysV, and these are the answers the klipper jinni's
own services facet gives: the same names, paths and words the daemon used before it asked. Kept
apart from `services.py` so the day no old jinni is left, this module goes and nothing else moves.
"""

BOOT_SCRIPT_DIR = "etc/init.d"
REGISTRATION_DESTINATION = "$BESPOK3D/etc/init.d/autostart/{script}"

# S99bespok3d runs the registration directory sorted ascending: the lower prefix starts first.
TIER_PREFIXES = {"kernel-module": "s05", "service": "s65"}


def service_status(name: str, tier: str) -> dict[str, str]:
    script = f"{TIER_PREFIXES[tier]}{name}"
    return {
        "script": script,
        "source": f"{BOOT_SCRIPT_DIR}/{script}",
        "destination": REGISTRATION_DESTINATION.format(script=script),
    }


def service_register(name: str, tier: str) -> dict[str, str]:
    placement = service_status(name, tier)
    return {"from": placement["source"], "to": placement["destination"]}


def service_deregister(name: str, tier: str) -> dict[str, str]:
    return {
        "stop": service_control(name, tier, "stop"),
        "registration": service_status(name, tier)["destination"],
    }


def service_control(name: str, tier: str, action: str) -> str:
    return f"{service_status(name, tier)['destination']} {action}"
