# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Are a manifest's ties to other plugins shaped the way a batch reads them?

A batch sorts every picked package by the services it provides and requires, and checks the
plugins it conflicts with, before any one package is judged on its own. A list of any other shape
would crash that sort and cost every package picked with it, so the shape is checked first.
"""


def _is_text_list(value: object) -> bool:
    return isinstance(value, list) and all(isinstance(item, str) for item in value)


def _names_a_service(item: object) -> bool:
    return isinstance(item, dict) and isinstance(item.get("service"), str)


def _is_provides_list(value: object) -> bool:
    """Provided services come as service objects or, in the legacy form, as bare names."""
    return isinstance(value, list) and all(
        isinstance(item, str) or _names_a_service(item) for item in value
    )


def _is_require_list(value: object) -> bool:
    return value is None or (
        isinstance(value, list) and all(_names_a_service(item) for item in value)
    )


def has_malformed_relations(manifest: dict) -> bool:
    """True when the provided or required services, the legacy dependencies or the conflicts are
    not the list a batch reads. A missing list is fine: it means none."""
    return not (
        _is_provides_list(manifest.get("provides", []))
        and _is_require_list(manifest.get("require"))
        and _is_text_list(manifest.get("depends", []))
        and _is_text_list(manifest.get("conflicts", []))
    )
