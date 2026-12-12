# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""A plugin must list every class it places or instruments and every verb family it uses, because
the list is what the user agrees to. An install or a batch refuses one that does more, before a
file lands; the refusal says so in plain words, never as a list of file kinds. Recovery after a
firmware update never asks: a plugin already on the printer is not switched off by it."""

import json
from pathlib import Path

import pytest

from core import packages
from core.packages.batch_refusals import refused_packages
from core.packages.errors import PlacementError
from core.packages.permission_refusal import permission_refusal, required_permissions
from core.packages.recovery import reapply
from core.packages.recovery.reapply import ServiceLedger
from tests.package_fixtures import package_bytes, placing_package

PLAIN_REFUSAL = "does more on the printer than it asks permission for"


def _manifest(install: dict, permissions: object) -> dict:
    return {"name": "curl-a", "version": "0.1.0", "permissions": permissions, "install": install}


def _curl_place(permissions: object) -> dict:
    return _manifest({"place": [{"class": "system-bin", "src": "files/bin/curl"}]}, permissions)


def test_a_placed_class_missing_from_the_list_is_refused_in_plain_words() -> None:
    refusal = permission_refusal("curl-a", _curl_place([])) or ""

    assert PLAIN_REFUSAL in refusal
    assert "system-bin" not in refusal


def test_a_plugin_listing_every_class_it_places_is_accepted() -> None:
    assert permission_refusal("curl-a", _curl_place(["system-bin"])) is None


def test_an_instrumented_class_needs_its_permission() -> None:
    instrument = [{"class": "klipper-extra", "target": "toolhead.py", "patch": "files/p.patch"}]

    assert required_permissions(_manifest({"instrument": instrument}, [])) == {"klipper-extra"}


def test_a_class_named_only_on_a_variant_needs_its_permission() -> None:
    variant_place = {
        "name": "curl", "variants": [{"when": {"arch": "riscv64"}, "class": "system-lib"}],
    }

    assert required_permissions(_manifest({"place": [variant_place]}, [])) == {"system-lib"}


def test_a_service_needs_the_managed_service_permission() -> None:
    manifest = _manifest({"service": [{"name": "curl-a", "exec": "files/bin/curl"}]}, [])

    assert required_permissions(manifest) == {"managed-service"}


def test_a_restart_needs_the_restart_permission() -> None:
    assert required_permissions(_manifest({"restart": ["klipper"]}, [])) == {"restart"}


def test_permissions_given_as_text_grant_nothing() -> None:
    assert PLAIN_REFUSAL in (permission_refusal("curl-a", _curl_place("system-bin")) or "")


def test_a_plugin_that_touches_nothing_needs_no_permission() -> None:
    assert permission_refusal("curl-a", _manifest({}, [])) is None


def test_install_refuses_an_unlisted_class_with_nothing_kept(
    tmp_path: Path, plugin_root: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(packages, "PLUGIN_ROOT", plugin_root)

    with pytest.raises(PlacementError, match=PLAIN_REFUSAL):
        packages.install(
            placing_package(tmp_path, _curl_place([])), {"BESPOK3D": str(tmp_path / "b3d")},
        )

    assert not (plugin_root / "curl-a").exists()


def test_a_package_with_a_climbing_name_is_refused_for_its_name_first(
    tmp_path: Path, plugin_root: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(packages, "PLUGIN_ROOT", plugin_root)
    climbing = {**_curl_place([]), "name": "../curl-a"}
    package_path = tmp_path / "climbing.b3"
    package_path.write_bytes(package_bytes(climbing, {"files/bin/curl": "payload\n"}))

    with pytest.raises(packages.IntegrityError):
        packages.install(package_path, {"BESPOK3D": str(tmp_path / "b3d")})


def test_a_batch_refuses_an_unlisted_class(plugin_root: Path) -> None:
    picked = [(Path("curl-a.b3"), _curl_place([]))]

    refused = refused_packages(plugin_root, picked, {}, printer_flags=set())

    assert PLAIN_REFUSAL in refused["curl-a"]


def test_recovery_re_applies_an_installed_plugin_that_lists_no_permission(tmp_path: Path) -> None:
    manifest = _manifest({"restart": ["klipper"]}, [])
    plugin_dir = tmp_path / "curl-a"
    plugin_dir.mkdir()
    (plugin_dir / "manifest.json").write_text(json.dumps(manifest))

    result, _deferred = reapply.recover_one(plugin_dir, manifest, ServiceLedger(set(), set()), {})

    assert result["ok"] is True
