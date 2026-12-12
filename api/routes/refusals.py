# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Turning an op the printer declined (an install, or removing or switching off a plugin others
need) into the response body the app switches on.

A refusal is not a bad request and not a daemon fault: the package was understood and rejected, so
every refusal shares one status and is told apart by the `error` discriminator. The daemon relays a
reason as a TOKEN and never as prose (ADR-0037); the client owns the wording the user reads. A
placement refusal carries a coded refusal (`bespok3d_contract.coded_refusal`), the same one a batch
row carries for that plugin: the app words it from its code, and the English sentence inside it is
only for an app that does not know the code.
"""

from typing import cast

from bespok3d_contract import (
    REFUSAL_KIND_BLOCKED,
    REFUSAL_KIND_CONFLICT,
    REFUSAL_KIND_DEPENDENTS,
    REFUSAL_KIND_INCOMPATIBLE_PAIR,
    REFUSAL_KIND_INTEGRITY,
    REFUSAL_KIND_MISSING_SETTING,
    REFUSAL_KIND_PLACEMENT,
    REFUSAL_KIND_REQUIREMENT,
)

from core import packages

# Ordered as the app reads them: the reasons an install can be declined rather than failed.
REFUSALS = (
    packages.IncompatiblePairError,
    packages.BlockedActionError,
    packages.ConflictError,
    packages.RequirementError,
    packages.MissingSettingError,
    packages.IntegrityError,
    packages.PlacementError,
)


# The token the app switches on, and what each one calls its list of names.
_NAMED_LIST_REFUSALS: dict[type[Exception], tuple[str, str]] = {
    packages.ConflictError: (REFUSAL_KIND_CONFLICT, "conflicts"),
    packages.RequirementError: (REFUSAL_KIND_REQUIREMENT, "missing"),
    packages.MissingSettingError: (REFUSAL_KIND_MISSING_SETTING, "missing"),
}


def refusal_detail(refusal: Exception) -> dict:
    """The 409 body for a refused install: the discriminator plus what that refusal knows.

    The first refusal is about the PRINTER, not the package: this daemon and this printer's jinni do
    not fit together, so no package would have installed. It names the side that is behind and both
    versions, and the client turns that into the sentence telling the user which half to update."""
    if isinstance(refusal, packages.IncompatiblePairError):
        return {
            "error": REFUSAL_KIND_INCOMPATIBLE_PAIR, "side": refusal.side,
            "required": refusal.required, "running": refusal.running,
        }

    return _package_refusal_detail(refusal)


def _package_refusal_detail(refusal: Exception) -> dict:
    """The refusals about the package itself: what it would block, what it would place that the
    printer does not accept, whether its bytes are what it claims, and the three that each name a
    plugin and a list it fell down on."""
    if isinstance(refusal, packages.BlockedActionError):
        return {"error": REFUSAL_KIND_BLOCKED, "blocked_actions": refusal.blocked}
    if isinstance(refusal, packages.PlacementError):
        return {"error": REFUSAL_KIND_PLACEMENT, "message": str(refusal)}
    if isinstance(refusal, packages.IntegrityError):
        return {
            "error": REFUSAL_KIND_INTEGRITY, "plugin_id": refusal.plugin_id,
            "reason": refusal.reason, "paths": refusal.paths,
        }
    return _named_list_detail(refusal)


def _named_list_detail(refusal: Exception) -> dict:
    """The refusals that say which plugin was declined and which names it fell down on: what it
    collides with, what service it needs, what setting it needs. They differ only in the token and
    in what that list of names is called, so the table carries both rather than a branch each."""
    token, list_key = _NAMED_LIST_REFUSALS[type(refusal)]
    named = cast(packages.RequirementError, refusal)
    return {"error": token, "plugin_id": named.plugin_id, list_key: getattr(refusal, list_key)}


def dependents_detail(refusal: packages.DependentsError) -> dict:
    """The 409 body for removing or switching off a plugin others still need, naming them."""
    return {
        "error": REFUSAL_KIND_DEPENDENTS, "plugin_id": refusal.plugin_id,
        "dependents": refusal.dependents,
    }


def detail_text(detail: object) -> str:
    """A failed install's HTTPException detail is a plain string for most errors and a dict for a
    refusal; flatten either into a single line for the progress feed's terminal event. A refusal
    that carries a coded refusal ends the feed with it rather than its token."""
    if not isinstance(detail, dict):
        return str(detail)
    return str(detail.get("message") or detail.get("error", detail))
