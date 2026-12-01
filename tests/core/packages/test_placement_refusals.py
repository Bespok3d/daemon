# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Two plugins placing the same file would each link over the other's, and removing either would
take the other's file with it, so the second one is refused before a file lands. A web interface
module also needs its permission, a printer that can host it, and the plugin's own name."""

import json
from pathlib import Path

import pytest

from core import packages
from core.packages.batch_refusals import refused_packages
from core.packages.errors import PlacementError
from core.packages.placement_refusals import (
    destination_holders,
    placement_destinations,
    ui_module_refusal,
)
from tests.package_fixtures import package_bytes

UI_HOST_FLAGS = {"ui-modules"}


def _manifest(plugin_id: str, place: list[dict], permissions: list[str] | None = None) -> dict:
    return {
        "name": plugin_id, "version": "0.1.0",
        "permissions": permissions or [], "install": {"place": place},
    }


def _ui_module_manifest(plugin_id: str, file_name: str, permissions: list[str]) -> dict:
    place = [{"class": "ui-module", "src": f"files/ui/{file_name}"}]
    return _manifest(plugin_id, place, permissions)


def _installed(plugin_root: Path, manifest: dict) -> None:
    plugin_dir = plugin_root / manifest["name"]
    plugin_dir.mkdir(parents=True)
    (plugin_dir / "manifest.json").write_text(json.dumps(manifest))


def _package(tmp_path: Path, manifest: dict) -> Path:
    members = {entry["src"]: "payload\n" for entry in manifest["install"]["place"]}
    package_path = tmp_path / f"{manifest['name']}.b3"
    package_path.write_bytes(package_bytes(manifest, members))
    return package_path


def _curl(plugin_id: str) -> dict:
    return _manifest(plugin_id, [{"class": "system-bin", "src": "files/bin/curl"}])


def test_a_module_without_the_ui_module_permission_is_refused() -> None:
    manifest = _ui_module_manifest("u1-tools", "u1-tools.mjs", permissions=[])

    assert "ui-module permission" in (ui_module_refusal("u1-tools", manifest, UI_HOST_FLAGS) or "")


def test_a_module_on_a_printer_that_cannot_host_one_is_refused() -> None:
    manifest = _ui_module_manifest("u1-tools", "u1-tools.mjs", permissions=["ui-module"])

    assert "not supported" in (ui_module_refusal("u1-tools", manifest, set()) or "")


def test_a_module_named_after_another_plugin_is_refused() -> None:
    manifest = _ui_module_manifest("u1-tools", "spoolman.mjs", permissions=["ui-module"])

    assert "u1-tools.mjs" in (ui_module_refusal("u1-tools", manifest, UI_HOST_FLAGS) or "")


def test_a_module_named_after_its_plugin_with_its_permission_is_accepted() -> None:
    manifest = _ui_module_manifest("u1-tools", "u1-tools.mjs", permissions=["ui-module"])

    assert ui_module_refusal("u1-tools", manifest, UI_HOST_FLAGS) is None


def test_a_plugin_placing_no_module_needs_no_permission() -> None:
    assert ui_module_refusal("curl-a", _curl("curl-a"), set()) is None


def test_a_variant_claims_its_destination_even_off_this_printer(plugin_root: Path) -> None:
    _installed(plugin_root, _curl("curl-a"))
    variant_place = {
        "class": "system-bin", "name": "curl",
        "variants": [{"when": {"arch": "riscv64"}, "src": "files/riscv/curl"}],
    }

    holders = destination_holders(plugin_root, "curl-b", _manifest("curl-b", [variant_place]), [])

    assert holders == ["curl-a"]


def test_a_plugin_replacing_its_own_install_holds_nothing_against_itself(plugin_root: Path) -> None:
    _installed(plugin_root, _curl("curl-a"))

    assert destination_holders(plugin_root, "curl-a", _curl("curl-a"), []) == []


def test_install_refuses_a_second_plugin_placing_the_same_file(
    tmp_path: Path, plugin_root: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(packages, "PLUGIN_ROOT", plugin_root)
    _installed(plugin_root, _curl("curl-a"))

    with pytest.raises(packages.ConflictError) as refusal:
        packages.install(_package(tmp_path, _curl("curl-b")), {})

    assert refusal.value.conflicts == ["curl-a"]
    assert not (plugin_root / "curl-b").exists()


def test_install_refuses_a_module_without_its_permission_with_nothing_kept(
    tmp_path: Path, plugin_root: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(packages, "PLUGIN_ROOT", plugin_root)
    manifest = _ui_module_manifest("u1-tools", "u1-tools.mjs", permissions=[])

    with pytest.raises(PlacementError, match="ui-module permission"):
        packages.install(_package(tmp_path, manifest), {})

    assert not (plugin_root / "u1-tools").exists()


def test_a_batch_refuses_the_later_of_two_picks_placing_the_same_file(plugin_root: Path) -> None:
    picked_in_order = [(Path("curl-a.b3"), _curl("curl-a")), (Path("curl-b.b3"), _curl("curl-b"))]

    refused = refused_packages(plugin_root, picked_in_order, {}, printer_flags=set())

    assert list(refused) == ["curl-b"]
    assert "curl-a" in refused["curl-b"]


def test_a_batch_refuses_a_module_the_printer_cannot_host(plugin_root: Path) -> None:
    manifest = _ui_module_manifest("u1-tools", "u1-tools.mjs", permissions=["ui-module"])

    refused = refused_packages(plugin_root, [(Path("u1-tools.b3"), manifest)], {}, set())

    assert "not supported" in refused["u1-tools"]


def test_an_entry_with_no_variant_left_claims_nothing() -> None:
    manifest = _manifest("curl-b", [{"class": "system-bin", "name": "curl", "variants": []}])

    assert placement_destinations(manifest) == set()


def test_a_malformed_place_entry_claims_nothing_and_breaks_no_check(plugin_root: Path) -> None:
    malformed_place = [{"src": "files/bin/curl"}, {"class": "system-bin"}]
    _installed(plugin_root, _manifest("broken", malformed_place))

    assert destination_holders(plugin_root, "curl-b", _curl("curl-b"), []) == []


def test_a_batch_update_that_drops_a_file_frees_it_for_a_later_pick(plugin_root: Path) -> None:
    _installed(plugin_root, _curl("curl-a"))
    curl_a_without_curl = _manifest("curl-a", [])
    picked_in_order = [
        (Path("curl-a.b3"), curl_a_without_curl), (Path("curl-b.b3"), _curl("curl-b")),
    ]

    assert refused_packages(plugin_root, picked_in_order, {}, printer_flags=set()) == {}


def test_permissions_given_as_text_grant_no_module() -> None:
    manifest = _ui_module_manifest("u1-tools", "u1-tools.mjs", permissions=[])
    manifest["permissions"] = "no-ui-module"

    assert "ui-module permission" in (ui_module_refusal("u1-tools", manifest, UI_HOST_FLAGS) or "")
