# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The daemon asks the jinni where a boot script lives. A jinni from before that question has no
answer, and a new daemon never breaks an old printer: every such printer boots with SysV, so the
daemon falls back to the SysV paths it always used. Any other failure is still raised."""
import pytest

import protocol
from core import intent, jinni_client
from core.jinni_client import services

MP = pytest.MonkeyPatch

SERVICE_INSTALL = {"service": [{"name": "zerotier", "command": "/x", "autostart": True}]}
SYSV_AUTOSTART = "$BESPOK3D/etc/init.d/autostart/s65zerotier"
OLD_JINNI_SOCKET_ERROR = "AttributeError: 'KlipperJinni' object has no attribute 'service_status'"


class _JinniBeforeServices:
    """A jinni released before the services verbs: it has none of them."""


class _SystemdJinni:
    def service_status(self, name: str, tier: str) -> dict[str, str]:
        unit = f"bespok3d-{name}.service"
        return {"script": unit, "source": f"etc/systemd/{unit}",
                "destination": f"/etc/systemd/system/{unit}"}

    def service_register(self, name: str, tier: str) -> dict[str, str]:
        placement = self.service_status(name, tier)
        return {"from": placement["source"], "to": placement["destination"]}

    def service_deregister(self, name: str, tier: str) -> dict[str, str]:
        return {"stop": self.service_control(name, tier, "stop"),
                "registration": self.service_status(name, tier)["destination"]}

    def service_control(self, name: str, tier: str, action: str) -> str:
        return f"systemctl {action} bespok3d-{name}.service"


def _use(jinni: object, monkeypatch: MP) -> None:
    monkeypatch.setattr(jinni_client.dispatch, "get_jinni", lambda: jinni)


class _RefusingRoute:
    """A socket route whose jinni answers every verb with the same error text."""

    def __init__(self, error_text: str) -> None:
        self.error_text = error_text

    def __call__(self, verb: str, args: list[str]) -> None:
        raise protocol.ProtocolError(self.error_text)


def _route_refusing_with(error_text: str, monkeypatch: MP) -> None:
    monkeypatch.setattr(services, "route", _RefusingRoute(error_text))


def test_an_old_jinni_in_process_gets_the_sysv_boot_paths(monkeypatch: MP) -> None:
    _use(_JinniBeforeServices(), monkeypatch)

    ops = intent.normalize_install(SERVICE_INSTALL)

    assert ops["symlinks"] == [{"from": "etc/init.d/s65zerotier", "to": SYSV_AUTOSTART}]
    assert ops["start"] == [f"{SYSV_AUTOSTART} restart"]
    assert ops["stops"] == [f"{SYSV_AUTOSTART} stop"]


def test_an_old_jinni_over_the_socket_gets_the_sysv_boot_paths(monkeypatch: MP) -> None:
    _route_refusing_with(OLD_JINNI_SOCKET_ERROR, monkeypatch)

    placement = jinni_client.service_status("tun", "kernel-module")

    assert placement == {
        "script": "s05tun",
        "source": "etc/init.d/s05tun",
        "destination": "$BESPOK3D/etc/init.d/autostart/s05tun",
    }


def test_a_jinni_that_cannot_answer_is_not_mistaken_for_an_old_one(monkeypatch: MP) -> None:
    _route_refusing_with("no reply from the jinni for 'service_status'", monkeypatch)

    with pytest.raises(protocol.ProtocolError):
        jinni_client.service_status("tun", "kernel-module")


def test_a_broken_services_answer_is_not_mistaken_for_an_old_jinni(monkeypatch: MP) -> None:
    _route_refusing_with("AttributeError: 'NoneType' object has no attribute 'get'", monkeypatch)

    with pytest.raises(protocol.ProtocolError):
        jinni_client.service_register("zerotier", "service")


def test_a_systemd_jinni_gets_its_units_registered_and_driven(monkeypatch: MP) -> None:
    _use(_SystemdJinni(), monkeypatch)

    ops = intent.normalize_install(SERVICE_INSTALL)

    unit = "bespok3d-zerotier.service"
    assert ops["symlinks"] == [
        {"from": f"etc/systemd/{unit}", "to": f"/etc/systemd/system/{unit}"}
    ]
    assert ops["start"] == [f"systemctl restart {unit}"]
    assert ops["stops"] == [f"systemctl stop {unit}"]
