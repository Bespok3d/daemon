# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Templates: render a plugin's $VAR-expanding config templates into its own dir.

A template's 'from' and 'to' must stay relative and within the plugin dir (no absolute path, no
parent escape), and a template naming a value nothing supplied is never written at all.

Root renders into a tree the plugin's runtime user owns, and that user can swap any file or folder
in it for a link at any moment. So the template is read only as the plugin's own plain file, and
the output is written through open folder handles that never follow a link, as a new file in place
of whatever stood at its name: a planted link can make root neither read nor write past the plugin.
"""

import functools
import os
import re
from pathlib import Path, PurePosixPath

from ..results import item, phase
from .members import walks_only_down
from .own_file import own_file_bytes
from .user_vars import expand

_FOLDER_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
_OUTPUT_WRITE_FLAGS = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
_FOLDER_MODE = 0o755
_OUTPUT_MODE = 0o644
NOT_THE_PLUGINS_OWN_TEMPLATE = "the template is not a plain file of the plugin"

_PLACEHOLDER_RE = re.compile(r'\$([A-Z][A-Z0-9_]*)')


def unfilled_placeholders(template_body: str, vars: dict[str, str]) -> list[str]:
    """The $NAMES this template asks for that nothing in the expansion table can fill.

    Read off the TEMPLATE and not off the rendered output, so a value that happens to contain a
    dollar sign (a password, a URL) is never mistaken for a placeholder the render left behind."""
    named = {match.group(1) for match in _PLACEHOLDER_RE.finditer(template_body)}
    return sorted(name for name in named if name not in vars)


def _render_one_template(template_def: dict, plugin_dir: Path, vars: dict[str, str]) -> dict:
    template_rel = template_def["from"]
    template_to = template_def["to"]
    label = f"{template_rel} → {template_to}"
    if not walks_only_down(template_rel) or not walks_only_down(template_to):
        return item(f"{label}: template must be relative and within the plugin dir", ok=False)
    try:
        body = _template_body(plugin_dir, template_rel)
        # Nothing half-filled reaches the printer's config dir. A config file still carrying
        # `$NAME` is read by Klipper or Moonraker at startup as that literal text, which stops the
        # service; failing the phase here leaves the printer with no such file instead.
        unfilled = unfilled_placeholders(body, vars)
        if unfilled:
            return item(f"{label}: no value supplied for {', '.join(unfilled)}", ok=False)
        _write_output(plugin_dir, template_to, expand(body, vars))
    except Exception as exc:
        return item(f"{label}: {exc}", ok=False)
    return item(label, ok=True)


def _template_body(plugin_dir: Path, template_rel: str) -> str:
    template_bytes = own_file_bytes(plugin_dir, template_rel)
    if template_bytes is None:
        raise ValueError(NOT_THE_PLUGINS_OWN_TEMPLATE)
    return template_bytes.decode()


def _write_output(plugin_dir: Path, template_to: str, rendered: str) -> None:
    *folder_names, output_name = PurePosixPath(template_to).parts
    folder_fd = open_folder_without_following(plugin_dir, folder_names)
    try:
        _unlink_if_there(output_name, folder_fd)
        output_fd = os.open(output_name, _OUTPUT_WRITE_FLAGS, _OUTPUT_MODE, dir_fd=folder_fd)
    finally:
        os.close(folder_fd)
    with open(output_fd, "w", encoding="utf-8") as output_stream:
        output_stream.write(rendered)


def open_folder_without_following(root_dir: Path, folder_names: list[str]) -> int:
    """The folder `folder_names` leads to under `root_dir`, opened without following a link on
    the way. A folder that is missing is made first."""
    root_fd = os.open(root_dir, os.O_RDONLY | os.O_DIRECTORY)
    return functools.reduce(_child_folder, folder_names, root_fd)


def _child_folder(parent_fd: int, folder_name: str) -> int:
    """The named folder opened without following a link, made first when it is missing. The parent
    handle is closed whether that worked or not."""
    try:
        if not _exists_in(folder_name, parent_fd):
            os.mkdir(folder_name, _FOLDER_MODE, dir_fd=parent_fd)
        return os.open(folder_name, _FOLDER_FLAGS, dir_fd=parent_fd)
    finally:
        os.close(parent_fd)


def _exists_in(entry_name: str, folder_fd: int) -> bool:
    try:
        os.stat(entry_name, dir_fd=folder_fd, follow_symlinks=False)
    except FileNotFoundError:
        return False
    return True


def _unlink_if_there(entry_name: str, folder_fd: int) -> None:
    try:
        os.unlink(entry_name, dir_fd=folder_fd)
    except FileNotFoundError:
        return


def render_templates(templates: list[dict], plugin_dir: Path, vars: dict[str, str]) -> dict:
    items = [_render_one_template(template_def, plugin_dir, vars) for template_def in templates]
    return phase("templates", "Templates", items)
