# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The boot dispatcher hands the bespok3d tree back to root at every start.

Printers enrolled before the tree belonged to root had all of it handed to the Klipper user, who
could then plant a link where root writes a pidfile. `chown` is a stand-in that records what it was
asked, since a test machine cannot give files to root; everything else runs for real.
"""
import re
import stat
import subprocess
from pathlib import Path

DISPATCHER = Path(__file__).resolve().parents[1] / "S99bespok3d"
STAND_IN_CHOWN = '#!/bin/sh\nprintf "%s\\n" "$*" >> "$CHOWN_RECORD"\n'
RECORDING_RM = '#!/bin/sh\nprintf "rm %s\\n" "$*" >> "$CHOWN_RECORD"\nexec /bin/rm "$@"\n'
TEST_PATH = "/usr/bin:/bin"
START_BODIES = re.compile(r"^do_start(?:all)?\(\) \{\n(?P<body>.*?)^\}", re.MULTILINE | re.DOTALL)


def tree_like_an_old_enrollment(tmp_path: Path) -> Path:
    tree = tmp_path / "bespok3d"
    for folder in ("run", "etc/daemon", "auth", "var/log", "var/logs", "usr/local/plugins/camera"):
        (tree / folder).mkdir(parents=True)
    (tree / "etc/daemon/server.key").write_text("key\n")
    (tree / "etc/daemon/server.key").chmod(0o755)
    (tree / "auth").chmod(0o755)
    return tree


def heal(tree: Path, tmp_path: Path) -> list[str]:
    stand_ins = tmp_path / "stand-ins"
    stand_ins.mkdir()
    (stand_ins / "chown").write_text(STAND_IN_CHOWN)
    (stand_ins / "chown").chmod(0o755)
    (stand_ins / "rm").write_text(RECORDING_RM)
    (stand_ins / "rm").chmod(0o755)
    record = tmp_path / "chown-record"
    record.touch()
    subprocess.run(
        ["sh", str(DISPATCHER), "heal"],
        env={"PATH": f"{stand_ins}:{TEST_PATH}", "BESPOK3D": str(tree),
             "CHOWN_RECORD": str(record)},
        check=True,
    )
    return record.read_text().splitlines()


def test_heal_gives_root_the_folders_where_root_writes_and_runs(tmp_path: Path) -> None:
    tree = tree_like_an_old_enrollment(tmp_path)

    calls = heal(tree, tmp_path)

    assert f"-h 0:0 {tree}/." in calls
    assert f"-h 0:0 {tree}/var/log" in calls
    assert f"-h -R 0:0 {tree}/run" in calls
    assert f"-h -R 0:0 {tree}/etc" in calls
    assert f"-h -R 0:0 {tree}/auth" in calls


def test_heal_leaves_plugin_folders_and_the_klipper_log_folder_alone(tmp_path: Path) -> None:
    tree = tree_like_an_old_enrollment(tmp_path)

    touched = " ".join(heal(tree, tmp_path))

    assert "/usr/local/plugins/" not in touched
    assert "/var/logs" not in touched


def test_heal_removes_links_planted_where_root_writes(tmp_path: Path) -> None:
    tree = tree_like_an_old_enrollment(tmp_path)
    (tree / "run/service.pid").symlink_to("/etc/shadow")
    (tree / "var/log/daemon.log.scrub").symlink_to("/etc/shadow")
    (tree / "run/camera.pid").write_text("12\n")

    heal(tree, tmp_path)

    assert not (tree / "run/service.pid").is_symlink()
    assert not (tree / "var/log/daemon.log.scrub").is_symlink()
    assert (tree / "run/camera.pid").read_text() == "12\n"


def test_heal_never_follows_a_folder_swapped_for_a_link(tmp_path: Path) -> None:
    tree = tree_like_an_old_enrollment(tmp_path)
    elsewhere = tmp_path / "system-etc"
    (elsewhere / "daemon").mkdir(parents=True)
    (elsewhere / "daemon/server.key").write_text("system\n")
    (elsewhere / "daemon/server.key").chmod(0o644)
    (tree / "etc").rename(tmp_path / "old-etc")
    (tree / "etc").symlink_to(elsewhere)

    calls = heal(tree, tmp_path)

    assert not any(call.endswith(f"{tree}/etc") for call in calls)
    assert stat.S_IMODE((elsewhere / "daemon/server.key").stat().st_mode) == 0o644


def test_heal_sweeps_links_only_once_root_owns_the_folder(tmp_path: Path) -> None:
    tree = tree_like_an_old_enrollment(tmp_path)
    (tree / "run/service.pid").symlink_to("/etc/shadow")

    calls = heal(tree, tmp_path)

    assert calls.index(f"-h -R 0:0 {tree}/run") < calls.index(f"rm -f {tree}/run/service.pid")


def test_heal_leaves_the_log_folder_writable_by_root_only(tmp_path: Path) -> None:
    tree = tree_like_an_old_enrollment(tmp_path)
    (tree / "var/log").chmod(0o777)

    heal(tree, tmp_path)

    assert stat.S_IMODE((tree / "var/log").stat().st_mode) == 0o755


def test_heal_keeps_the_server_key_and_the_access_list_private(tmp_path: Path) -> None:
    tree = tree_like_an_old_enrollment(tmp_path)

    heal(tree, tmp_path)

    assert stat.S_IMODE((tree / "etc/daemon/server.key").stat().st_mode) == 0o600
    assert stat.S_IMODE((tree / "auth").stat().st_mode) == 0o700


def test_every_start_heals_before_it_runs_a_boot_script() -> None:
    bodies = [found["body"] for found in START_BODIES.finditer(DISPATCHER.read_text())]

    assert len(bodies) == 2
    assert all(body.lstrip().startswith("heal\n") for body in bodies)
