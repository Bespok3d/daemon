# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""A plugin that does something on the printer it does not ask permission for is refused before a
file lands.

`permissions` is what the user is shown and agrees to before install, so a plugin doing more than it
lists would act on the printer without that agreement. Every class a `place` or `instrument` entry
names, on any variant, must be listed, and so must the permission of each verb family the plugin
uses (`service`, `restart`). Older-format entries are read in `legacy_permissions`, and one that no
permission covers refuses the plugin too. Only an install or an update asks: recovery after a
firmware update re-applies what is already on the printer and never switches a plugin off over it.
"""

from bespok3d_contract import coded_refusal

from .. import jinni_client
from ..conditions import VARIANT_SECTIONS
from .errors import PlacementError
from .install_sections import section_entries
from .legacy_permissions import legacy_permissions
from .placement_refusals import placement_forms

_VERB_PERMISSIONS = {"service": "managed-service", "restart": "restart"}


def _used_classes(install: dict) -> set[str]:
    """Every class the plugin places a file of or patches, on any printer its variants reach."""
    classes = {
        form.get("class")
        for section in VARIANT_SECTIONS
        for entry in section_entries(install, section)
        for form in placement_forms(entry)
    }
    return {placement_class for placement_class in classes if isinstance(placement_class, str)}


def _used_verbs(install: dict) -> set[str]:
    return {permission for section, permission in _VERB_PERMISSIONS.items() if install.get(section)}


def required_permissions(manifest: dict) -> set[str]:
    """The permissions the plugin's install section needs listed."""
    install = manifest.get("install")
    if not isinstance(install, dict):
        return set()
    return _used_classes(install) | _used_verbs(install)


def listed_permissions(manifest: dict) -> set[str]:
    """The permissions the plugin asks for. Only a list counts: a string would turn the check into a
    substring test that a permission like `no-ui-module` passes."""
    permissions = manifest.get("permissions")
    if not isinstance(permissions, list):
        return set()
    return {permission for permission in permissions if isinstance(permission, str)}


def permission_refusal(plugin_id: str, manifest: dict) -> str | None:
    """The coded refusal the user is shown when the plugin does something it does not ask
    permission for, or None when it lists everything it does. The missing names stay out of it: they
    mean nothing to a user, and only the plugin's maker can fix the plugin."""
    runtime_user = jinni_client.paths().get("RUNTIME_USER", "")
    older_format_needs = legacy_permissions(plugin_id, manifest, runtime_user)
    if older_format_needs is not None and (
        (required_permissions(manifest) | older_format_needs) <= listed_permissions(manifest)
    ):
        return None
    sentence = (
        f"{plugin_id} does more on the printer than it asks permission for, so it cannot be "
        "installed. Its maker needs to fix the plugin."
    )
    return coded_refusal("undeclared_permission", {"plugin": plugin_id}, sentence)


def refuse_unlisted_permissions(plugin_id: str, manifest: dict) -> None:
    """Raise before unpacking a package that does something it does not ask permission for."""
    refusal = permission_refusal(plugin_id, manifest)
    if refusal:
        raise PlacementError(refusal)
