# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Each coded refusal carries its code and parameters next to the English sentence, so the app says
it in the user's language and falls back to the sentence only for a code it lacks."""

from pathlib import Path

import pytest

from core import jinni_client
from core.packages import kmodules
from core.packages.batch_refusals import refused_packages
from core.packages.permission_refusal import permission_refusal
from core.packages.placement_refusals import ui_module_refusal
from core.packages.runas_refusal import runas_refusal
from core.packages.unreadable_install import unreadable_install_refusal
from protocol import runas_flag
from tests.coded_refusals import decoded_refusal
from tests.fakes import FakeKlipperJinni


def _manifest(plugin_id: str, install: dict, permissions: list[str]) -> dict:
    return {"name": plugin_id, "version": "0.1.0", "permissions": permissions, "install": install}


def _ui_module(plugin_id: str, file_name: str) -> dict:
    place = [{"class": "ui-module", "src": f"files/ui/{file_name}"}]
    return _manifest(plugin_id, {"place": place}, ["ui-module"])


def test_an_undeclared_permission_names_the_plugin() -> None:
    place = [{"class": "system-bin", "src": "files/bin/curl"}]
    manifest = _manifest("curl-a", {"place": place}, [])

    refusal = decoded_refusal(permission_refusal("curl-a", manifest))

    assert refusal["code"] == "undeclared_permission"
    assert refusal["params"] == {"plugin": "curl-a"}
    assert refusal["message"].startswith("curl-a does more on the printer than it asks permission")


def test_an_unreadable_install_names_the_plugin() -> None:
    refusal = decoded_refusal(unreadable_install_refusal("curl-a", {"install": "files/x.cfg"}))

    assert refusal["code"] == "unreadable_install"
    assert refusal["params"] == {"plugin": "curl-a"}


def test_a_printer_without_module_hosting_refuses_with_no_parameters() -> None:
    manifest = _ui_module("u1-tools", "u1-tools.mjs")

    refusal = decoded_refusal(ui_module_refusal("u1-tools", manifest, set()))

    assert refusal["code"] == "ui_modules_unsupported"
    assert refusal["params"] == {}


def test_a_misnamed_module_names_the_plugin_and_the_module_it_must_place() -> None:
    manifest = _ui_module("u1-tools", "spoolman.mjs")

    refusal = decoded_refusal(ui_module_refusal("u1-tools", manifest, {"ui-modules"}))

    assert refusal["code"] == "ui_module_misnamed"
    assert refusal["params"] == {"plugin": "u1-tools", "module": "u1-tools.mjs"}


def test_an_unmapped_user_class_names_the_plugin_and_every_class() -> None:
    services = [
        {"name": "one", "command": "/opt/one", "runas": "web"},
        {"name": "two", "command": "/opt/two", "runas": "nobody"},
    ]
    manifest = _manifest("octo", {"service": services}, ["managed-service"])

    flags = {"managed-service", runas_flag("klipper")}

    refusal = decoded_refusal(runas_refusal("octo", manifest, flags))

    assert refusal["code"] == "runas_unmapped"
    assert refusal["params"] == {"plugin": "octo", "users": ["nobody", "web"]}


def test_a_missing_required_service_names_every_service(plugin_root: Path) -> None:
    manifest = {**_manifest("zerotier", {}, []), "require": [{"service": "tun"}]}

    picked = [(Path("zerotier.b3"), manifest)]

    refused = refused_packages(plugin_root, picked, {}, printer_flags=set())

    refusal = decoded_refusal(refused["zerotier"])
    assert refusal["code"] == "requirement"
    assert refusal["params"] == {"services": ["tun"]}


def test_a_printer_without_kernel_modules_names_the_loader_script(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(jinni_client.dispatch, "get_jinni", FakeKlipperJinni)
    tun = {"name": "tun", "module": "tun.ko", "device_nodes": [], "autoload": True}

    result = kmodules.generate_module_loaders([tun], tmp_path / "tun-module", {})

    refusal = decoded_refusal(result["items"][0]["label"])
    assert refusal["code"] == "kernel_modules_unsupported"
    assert refusal["params"] == {"script": "s05tun"}
