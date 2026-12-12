# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""A plugin service names a class of user it runs as, and only the printer's jinni maps that class
to a real account. A service asking for a class the printer does not map is refused before a file
lands, single or batched; no `runas`, or `root`, keeps running as root as services always have."""

from pathlib import Path

import pytest

from core import packages
from core.packages.batch_refusals import refused_packages
from core.packages.errors import PlacementError
from core.packages.runas_refusal import runas_refusal
from protocol import runas_flag
from tests.coded_refusals import decoded_refusal
from tests.package_fixtures import package_bytes

KLIPPER_HOST_FLAGS = {"managed-service", runas_flag("klipper")}


def _service_manifest(plugin_id: str, runas: object = None) -> dict:
    service: dict = {"name": plugin_id, "command": f"/opt/{plugin_id}/run.sh"}
    if runas is not None:
        service["runas"] = runas
    return {
        "name": plugin_id, "version": "0.1.0", "permissions": ["managed-service"],
        "install": {"place": [], "service": [service]},
    }


def _package(tmp_path: Path, manifest: dict) -> Path:
    package_path = tmp_path / f"{manifest['name']}.b3"
    package_path.write_bytes(package_bytes(manifest, {}))
    return package_path


def test_a_service_without_runas_runs_as_root_on_any_printer() -> None:
    assert runas_refusal("tailscale", _service_manifest("tailscale"), set()) is None


def test_a_service_declaring_root_needs_no_flag() -> None:
    assert runas_refusal("tailscale", _service_manifest("tailscale", "root"), set()) is None


def test_a_class_the_printer_maps_is_accepted() -> None:
    manifest = _service_manifest("octoeverywhere", "klipper")

    assert runas_refusal("octoeverywhere", manifest, KLIPPER_HOST_FLAGS) is None


def test_a_class_the_printer_does_not_map_is_refused() -> None:
    manifest = _service_manifest("octoeverywhere", "web")

    refusal = decoded_refusal(runas_refusal("octoeverywhere", manifest, KLIPPER_HOST_FLAGS))
    assert refusal["params"] == {"plugin": "octoeverywhere", "users": ["web"]}


def test_a_real_user_name_instead_of_a_class_is_refused() -> None:
    manifest = _service_manifest("octoeverywhere", "lava")

    refusal = decoded_refusal(runas_refusal("octoeverywhere", manifest, KLIPPER_HOST_FLAGS))
    assert refusal["params"] == {"plugin": "octoeverywhere", "users": ["lava"]}


def test_a_runas_that_is_not_text_is_refused() -> None:
    manifest = _service_manifest("octoeverywhere", 1000)

    assert runas_refusal("octoeverywhere", manifest, KLIPPER_HOST_FLAGS) is not None


def test_install_refuses_a_class_the_printer_lacks_with_nothing_kept(
    tmp_path: Path, plugin_root: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(packages, "PLUGIN_ROOT", plugin_root)
    manifest = _service_manifest("octoeverywhere", "klipper")

    with pytest.raises(PlacementError) as refused:
        packages.install(_package(tmp_path, manifest), {})

    assert decoded_refusal(str(refused.value))["params"]["users"] == ["klipper"]
    assert not (plugin_root / "octoeverywhere").exists()


def test_a_batch_refuses_a_class_the_printer_lacks(plugin_root: Path) -> None:
    manifest = _service_manifest("octoeverywhere", "nobody")

    refused = refused_packages(
        plugin_root, [(Path("octoeverywhere.b3"), manifest)], {}, KLIPPER_HOST_FLAGS,
    )

    assert decoded_refusal(refused["octoeverywhere"])["params"]["users"] == ["nobody"]


def test_a_batch_accepts_a_class_the_printer_maps(plugin_root: Path) -> None:
    manifest = _service_manifest("octoeverywhere", "klipper")

    refused = refused_packages(
        plugin_root, [(Path("octoeverywhere.b3"), manifest)], {}, KLIPPER_HOST_FLAGS,
    )

    assert refused == {}


def test_every_unmet_class_is_named_once() -> None:
    manifest = _service_manifest("octoeverywhere", "web")
    manifest["install"]["service"] += [
        {"name": "two", "command": "/opt/two", "runas": "nobody"},
        {"name": "three", "command": "/opt/three", "runas": "web"},
    ]

    refusal = decoded_refusal(runas_refusal("octoeverywhere", manifest, KLIPPER_HOST_FLAGS))

    assert refusal["params"]["users"] == ["nobody", "web"]
    assert 'run services as the "nobody" and "web" users' in refusal["message"]


def test_three_unmet_classes_read_as_a_list() -> None:
    manifest = _service_manifest("octoeverywhere", "web")
    manifest["install"]["service"] += [
        {"name": "two", "command": "/opt/two", "runas": "nobody"},
        {"name": "three", "command": "/opt/three", "runas": "daemon"},
    ]

    sentence = decoded_refusal(runas_refusal("octoeverywhere", manifest, KLIPPER_HOST_FLAGS))[
        "message"
    ]

    assert 'as the "daemon", "nobody" and "web" users' in sentence
    assert "may add them." in sentence
