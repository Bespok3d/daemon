# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The permissions an older-format install section needs, read off where each entry points.

The older format (`symlinks`, `templates`, `patches`, `dirs`, `start`, and the manifest's `stop`)
names device paths and shell commands, not classes, so each entry's permission is read off its
target. Every pattern is narrow: one fixed place or one fixed command shape. Anything that stays
inside the plugin's own directory needs no permission. An entry no pattern covers cannot be held
to the list the user agreed to, so the plugin is refused over it.
"""

import re

from .install_sections import section_entries
from .legacy_settings import settings_keep_entries_readable

_SEGMENT = r"[A-Za-z0-9][A-Za-z0-9._-]*"
_RELATIVE = rf"{_SEGMENT}(?:/{_SEGMENT})*"
_ACTION = r"(?:start|stop|restart)"
_SETTING_ARGUMENTS = r"(?: \$[A-Z][A-Z0-9_]*)*"
# Only the `s65` names, the tier a plugin's service is started in: any other name in that folder,
# the daemon's own boot script included, is not a plugin's to replace.
_AUTOSTART_PATTERN = re.compile(rf"\$BESPOK3D/etc/init\.d/autostart/s65{_SEGMENT}")
_RELATIVE_PATTERN = re.compile(_RELATIVE)

_DEVICE_LINK_PERMISSIONS = (
    (re.compile(rf"\$BESPOK3D_KLIPPER/{_SEGMENT}"), "klipper-config"),
    (_AUTOSTART_PATTERN, "managed-service"),
    (re.compile(rf"/etc/udev/rules\.d/{_SEGMENT}\.rules"), "udev-rule"),
)

_CORE_RESTART_PATTERNS = (
    re.compile(rf"/etc/init\.d/S[0-9]{{2}}{_SEGMENT} restart"),
    re.compile(rf"\$BESPOK3D/etc/init\.d/{_SEGMENT} restart"),
)

NO_PERMISSION = ""


def _own_dir_pattern(plugin_id: str) -> re.Pattern[str]:
    """A path below the plugin's own directory, spelled either way the manifests spell it. The
    directory itself is left out: a link placed onto it would replace the whole plugin."""
    plugin = re.escape(plugin_id)
    return re.compile(
        rf"(?:\$BESPOK3D_PLUGINS|\$BESPOK3D/usr/local/plugins)/{plugin}/{_RELATIVE}"
    )


def _is_web_interface_link(plugin_id: str, runtime_user: str, target: str) -> bool:
    """A web interface is served from a folder named after the plugin in the home folder of the
    user the printer's services run as: only that one name is covered, written out or through the
    layout's `$RUNTIME_USER`, which a setting can never override."""
    named_folders = {f"/home/{runtime_user}/{plugin_id}", f"/home/$RUNTIME_USER/{plugin_id}"}
    return bool(runtime_user) and target in named_folders


def _link_permission(plugin_id: str, runtime_user: str, link: dict) -> str | None:
    source, target = link.get("from"), link.get("to")
    from_own_files = isinstance(source, str) and _RELATIVE_PATTERN.fullmatch(source)
    if not from_own_files or not isinstance(target, str):
        return None
    return _link_target_permission(plugin_id, runtime_user, target)


def _link_target_permission(plugin_id: str, runtime_user: str, target: str) -> str | None:
    if _own_dir_pattern(plugin_id).fullmatch(target):
        return NO_PERMISSION
    if _is_web_interface_link(plugin_id, runtime_user, target):
        return "web-asset"
    return next(
        (permission for pattern, permission in _DEVICE_LINK_PERMISSIONS
         if pattern.fullmatch(target)),
        None,
    )


def _template_permission(template: dict) -> str | None:
    paths = [template.get("from"), template.get("to")]
    own_files = all(isinstance(path, str) and _RELATIVE_PATTERN.fullmatch(path) for path in paths)
    return NO_PERMISSION if own_files else None


def _dir_permission(plugin_id: str, directory: object) -> str | None:
    inside = isinstance(directory, str) and _own_dir_pattern(plugin_id).fullmatch(directory)
    return NO_PERMISSION if inside else None


def _own_service_scripts(install: dict) -> list[str]:
    """The boot scripts the plugin itself links into the autostart directory."""
    targets = [link.get("to") for link in section_entries(install, "symlinks")]
    return [
        target for target in targets
        if isinstance(target, str) and _AUTOSTART_PATTERN.fullmatch(target)
    ]


def _runs_own_service(plugin_id: str, install: dict, command: str) -> bool:
    own_script = rf"sh {_own_dir_pattern(plugin_id).pattern} {_ACTION}{_SETTING_ARGUMENTS}"
    linked_scripts = [
        rf"{re.escape(script)} {_ACTION}" for script in _own_service_scripts(install)
    ]
    return any(re.fullmatch(pattern, command) for pattern in [own_script, *linked_scripts])


def _command_permission(plugin_id: str, install: dict, command: object) -> str | None:
    if not isinstance(command, str):
        return None
    if _runs_own_service(plugin_id, install, command):
        return "managed-service"
    if any(pattern.fullmatch(command) for pattern in _CORE_RESTART_PATTERNS):
        return "restart"
    return None


def _entry_permissions(
    plugin_id: str, runtime_user: str, manifest: dict, install: dict,
) -> list[str | None]:
    commands = [*install.get("start", []), *manifest.get("stop", [])]
    links = section_entries(install, "symlinks")
    return [
        *(_link_permission(plugin_id, runtime_user, link) for link in links),
        *(_template_permission(template) for template in section_entries(install, "templates")),
        *(None for _patch in install.get("patches", [])),
        *(_dir_permission(plugin_id, directory) for directory in install.get("dirs", [])),
        *(_command_permission(plugin_id, install, command) for command in commands),
    ]


def legacy_permissions(plugin_id: str, manifest: dict, runtime_user: str) -> set[str] | None:
    """The permissions the plugin's older-format entries need, or None when one of them points
    somewhere no permission covers. Read after the install section's shape is checked.

    `runtime_user` is the user the printer's services run as, as the jinni names it."""
    install = manifest.get("install")
    if not isinstance(install, dict):
        return set()
    permissions = _entry_permissions(plugin_id, runtime_user, manifest, install)
    if not permissions:
        return set()
    if None in permissions or not settings_keep_entries_readable(manifest):
        return None
    return {permission for permission in permissions if permission}
