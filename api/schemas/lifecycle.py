# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
from pydantic import BaseModel, Field


class DeactivateResponse(BaseModel):
    ok: bool = Field(description="True on success")


class TeardownRequest(BaseModel):
    remove_data: bool = Field(
        default=False,
        description="Also remove the Bespok3d config folder whole, plugin data and the user's own "
                    "config files in it included. Needs a jinni that can (refused otherwise).",
    )


class TeardownResponse(BaseModel):
    ok: bool = Field(description="True on success")
