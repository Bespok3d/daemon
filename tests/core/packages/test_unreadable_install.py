# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""A package whose install section the printer cannot read, a section that is not a list of what
the install reads or a per-printer variant list that is not a list of variants, is refused in plain
words before a file lands, never crashing the install; in a batch it costs only itself and the
plugins that need it. A broken list already on the printer never crashes another plugin's checks."""

import json
from pathlib import Path

import pytest

from core import packages
from core.packages import archive
from core.packages.batch_refusals import refused_packages
from core.packages.errors import PlacementError
from tests.coded_refusals import decoded_refusal
from tests.package_fixtures import package_bytes

PLAIN_REFUSAL = "has a malformed install list, so it cannot be installed"

BROKEN_VARIANT_LISTS = [
    "files/bin/curl",
    {"when": {"arch": "riscv64"}, "src": "files/bin/curl"},
    ["files/bin/curl"],
    [{"when": {}, "src": "files/bin/curl"}, 7],
    7,
]


MALFORMED_SECTIONS = [
    {"install": {"symlinks": "files/x.cfg"}},
    {"install": {"service": {"name": "curl", "command": "/usr/bin/curl"}}},
    {"install": {"place": ["files/bin/curl"]}},
    {"install": {"start": [{"command": "echo"}]}},
    {"install": {"restart": None}},
    {"install": "files/x.cfg"},
    {"install": {}, "stop": "/etc/init.d/S99curl stop"},
]


def _manifest(name: str, variants: object) -> dict:
    place = {"class": "system-bin", "name": "curl", "variants": variants}
    return {
        "name": name, "version": "0.1.0", "permissions": ["system-bin"],
        "install": {"place": [place]},
    }


def _good_manifest(name: str) -> dict:
    return _manifest(name, [{"when": {}, "src": "files/bin/curl"}])


@pytest.mark.parametrize("variants", BROKEN_VARIANT_LISTS)
def test_install_refuses_a_broken_variant_list_in_plain_words(
    variants: object, tmp_path: Path, plugin_root: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(packages, "PLUGIN_ROOT", plugin_root)
    package_path = tmp_path / "curl-a.b3"
    package_path.write_bytes(
        package_bytes(_manifest("curl-a", variants), {"files/bin/curl": "payload\n"}),
    )

    with pytest.raises(PlacementError, match=PLAIN_REFUSAL):
        packages.install(package_path, {"BESPOK3D": str(tmp_path / "b3d")})

    assert not (plugin_root / "curl-a").exists()


def test_a_broken_variant_list_in_an_instrument_entry_is_refused_too(plugin_root: Path) -> None:
    instrument = {"class": "klipper-extra", "target": "toolhead.py", "variants": "files/p.patch"}
    manifest = {
        "name": "curl-a", "version": "0.1.0", "permissions": ["klipper-extra"],
        "install": {"instrument": [instrument]},
    }

    refused = refused_packages(plugin_root, [(Path("curl-a.b3"), manifest)], {}, set())

    assert PLAIN_REFUSAL in refused["curl-a"]


@pytest.mark.parametrize("variants", BROKEN_VARIANT_LISTS)
def test_a_batch_refuses_only_the_plugin_with_the_broken_variant_list(
    variants: object, tmp_path: Path, plugin_root: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(packages, "PLUGIN_ROOT", plugin_root)
    broken_path = tmp_path / "curl-a.b3"
    broken_path.write_bytes(
        package_bytes(_manifest("curl-a", variants), {"files/bin/curl": "payload\n"}),
    )
    good_path = tmp_path / "wget-a.b3"
    good_path.write_bytes(package_bytes({**_good_manifest("wget-a"), "install": {}}, {}))

    results = packages.install_batch({}, [broken_path, good_path], {})

    rows = {row["plugin_id"]: row for row in results}
    assert rows["curl-a"]["ok"] is False
    assert PLAIN_REFUSAL in rows["curl-a"]["reason"]
    assert rows["wget-a"]["ok"] is True
    assert not (plugin_root / "curl-a").exists()


def test_a_broken_variant_list_on_the_printer_does_not_crash_another_plugins_check(
    plugin_root: Path,
) -> None:
    installed_dir = plugin_root / "curl-old"
    installed_dir.mkdir(parents=True)
    installed = _manifest("curl-old", ["stray", {"when": {}, "src": "files/bin/curl"}])
    (installed_dir / "manifest.json").write_text(json.dumps(installed))

    picked = [(Path("wget-a.b3"), _good_manifest("wget-a"))]

    refused = refused_packages(plugin_root, picked, {}, printer_flags=set())

    assert list(refused) == ["wget-a"]
    refusal = decoded_refusal(refused["wget-a"])
    assert refusal["code"] == "conflict"
    assert refusal["params"] == {"plugins": ["curl-old"]}
    assert refusal["message"] == "Conflicts with: curl-old"


@pytest.mark.parametrize("malformed", MALFORMED_SECTIONS)
def test_install_refuses_a_malformed_section_before_the_print_guard_reads_it(
    malformed: dict, tmp_path: Path, plugin_root: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    guarded: list[dict] = []
    monkeypatch.setattr(packages, "PLUGIN_ROOT", plugin_root)
    monkeypatch.setattr(archive, "guard_no_print_during_restart", guarded.append)
    package_path = tmp_path / "curl-a.b3"
    package_path.write_bytes(
        package_bytes({"name": "curl-a", "version": "0.1.0", **malformed}, {}),
    )

    with pytest.raises(PlacementError, match=PLAIN_REFUSAL):
        packages.install(package_path, {"BESPOK3D": str(tmp_path / "b3d")})

    assert guarded == []
    assert not (plugin_root / "curl-a").exists()


@pytest.mark.parametrize("malformed", MALFORMED_SECTIONS)
def test_a_batch_leaves_out_only_the_malformed_plugin_and_the_plugins_that_need_it(
    malformed: dict, tmp_path: Path, plugin_root: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(packages, "PLUGIN_ROOT", plugin_root)
    provider = {"name": "curl-a", "version": "0.1.0", "provides": ["curl"], **malformed}
    dependent = {"name": "uses-curl", "version": "0.1.0", "install": {}, "depends": ["curl"]}
    unrelated = {"name": "wget-a", "version": "0.1.0", "install": {}}
    picked = (provider, dependent, unrelated)
    package_paths = [tmp_path / f"{manifest['name']}.b3" for manifest in picked]
    for package_path, manifest in zip(package_paths, picked, strict=True):
        package_path.write_bytes(package_bytes(manifest, {}))

    results = packages.install_batch({}, package_paths, {})

    rows = {row["plugin_id"]: row for row in results}
    assert PLAIN_REFUSAL in rows["curl-a"]["reason"]
    assert rows["uses-curl"]["ok"] is False
    assert rows["wget-a"]["ok"] is True
    assert not (plugin_root / "curl-a").exists()
    assert not (plugin_root / "uses-curl").exists()
