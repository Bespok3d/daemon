# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The in-process integration teardown a fake jinni performs: prune dead include links, remove the
bespok3d include lines, and prune or remove the bespok3d config dir. Mirrors the jinni's
integration facet in plain stdlib (the daemon test suite cannot import the jinni runtime); the fake
klipper jinni takes these verbs from `FakeIntegrationVerbs` at the end.
"""
import shutil
from pathlib import Path


def _dead_links(directory: Path) -> list[Path]:
    if not directory.is_dir():
        return []
    return [entry for entry in sorted(directory.iterdir())
            if entry.is_symlink() and not entry.exists()]


def _prune_tree(root: Path) -> None:
    if not root.is_dir():
        return
    for child in sorted(root.iterdir()):
        if child.is_symlink():
            child.unlink()
        elif child.is_dir():
            _prune_tree(child)
    if not any(root.iterdir()):
        root.rmdir()


def prune_dead_links(include_dirs: list[str]) -> list[str]:
    removed: list[str] = []
    for directory in include_dirs:
        for dead in _dead_links(Path(directory)):
            dead.unlink()
            removed.append(str(dead))
    return removed


def remove_includes(printer_cfg: str, moonraker_cfg: str) -> None:
    for cfg_path, pattern in ((printer_cfg, "[include bespok3d/klipper"),
                              (moonraker_cfg, "[include bespok3d/moonraker")):
        path = Path(cfg_path)
        if path.exists():
            kept = [ln for ln in path.read_text().splitlines(keepends=True) if pattern not in ln]
            path.write_text("".join(kept))


def restore_includes(printer_cfg: str, moonraker_cfg: str) -> None:
    for cfg_path, include_line in ((printer_cfg, "[include bespok3d/klipper/*.cfg]"),
                                   (moonraker_cfg, "[include bespok3d/moonraker/*.cfg]")):
        path = Path(cfg_path)
        if path.exists() and include_line not in path.read_text():
            path.write_text(f"{path.read_text()}\n{include_line}\n")


def include_status(printer_cfg: str, moonraker_cfg: str) -> dict[str, bool]:
    return {
        "printer.cfg": _carries_include(printer_cfg, "[include bespok3d/klipper"),
        "moonraker.conf": _carries_include(moonraker_cfg, "[include bespok3d/moonraker"),
    }


def _carries_include(cfg_path: str, pattern: str) -> bool:
    path = Path(cfg_path)
    return path.exists() and pattern in path.read_text()


def prune_config_dir(bespok3d_klipper: str) -> None:
    config_dir = Path(bespok3d_klipper).parent
    if config_dir.name == "bespok3d":
        _prune_tree(config_dir)


def remove_config_dir(bespok3d_klipper: str) -> None:
    config_dir = Path(bespok3d_klipper).parent
    if config_dir.name == "bespok3d" and config_dir.is_dir():
        shutil.rmtree(config_dir)


class FakeIntegrationVerbs:
    """The integration verbs of a fake klipper jinni, wired to the functions above from the
    jinni's own paths, as a real device jinni answers them. Kept beside what they call so the fake
    jinni's file stays the contract surface alone."""

    def paths(self) -> dict[str, str]:
        raise NotImplementedError

    def prune_dead_config_links(self) -> list[str]:
        paths = self.paths()
        return prune_dead_links(
            [paths[key] for key in ("BESPOK3D_KLIPPER", "BESPOK3D_MOONRAKER") if paths.get(key)]
        )

    def remove_bespok3d_includes(self) -> None:
        paths = self.paths()
        remove_includes(paths["PRINTER_CFG"], paths["MOONRAKER_CFG"])

    def restore_bespok3d_includes(self) -> None:
        paths = self.paths()
        restore_includes(paths["PRINTER_CFG"], paths["MOONRAKER_CFG"])

    def prune_bespok3d_config_dir(self) -> None:
        prune_config_dir(self.paths()["BESPOK3D_KLIPPER"])

    def remove_bespok3d_config_dir(self) -> None:
        remove_config_dir(self.paths()["BESPOK3D_KLIPPER"])

    def bespok3d_include_status(self) -> dict[str, bool]:
        paths = self.paths()
        return include_status(paths["PRINTER_CFG"], paths["MOONRAKER_CFG"])
