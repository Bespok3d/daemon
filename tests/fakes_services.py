# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The services facet of the fake jinni: SysV answers, the same ones the klipper jinni gives.

The daemon never imports the jinni runtime, so the core tests answer the four service verbs with
the daemon's own SysV answers, the ones it stands in with for an old jinni. Kept in its own module
because it is the one part of the fake that a systemd tier would replace wholesale, exactly as the
real jinni composes its facets.
"""
from core.jinni_client import services_sysv


class FakeSysVServices:
    def service_status(self, name: str, tier: str) -> dict[str, str]:
        return services_sysv.service_status(name, tier)

    def service_register(self, name: str, tier: str) -> dict[str, str]:
        return services_sysv.service_register(name, tier)

    def service_deregister(self, name: str, tier: str) -> dict[str, str]:
        return services_sysv.service_deregister(name, tier)

    def service_control(self, name: str, tier: str, action: str) -> str:
        return services_sysv.service_control(name, tier, action)
