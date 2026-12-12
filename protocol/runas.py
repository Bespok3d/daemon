# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""How a jinni says which `runas` classes it can honour for a plugin service.

A plugin service names a class of user (`klipper`, `web`, `nobody`, ...), never a real account: each
printer's jinni maps the class to a user that exists there. The jinni advertises one capability flag
per class it maps, so the daemon can refuse a plugin the printer cannot run as asked without a new
verb. A jinni that predates `runas` advertises none, so the daemon refuses every non-root class on
it.
Root needs no flag: a service with no `runas` has always run as root.
"""

_RUNAS_FLAG_PREFIX = "runas:"


def runas_flag(runas_class: str) -> str:
    """The capability flag a jinni advertises when it maps this class to a user on its printer."""
    return f"{_RUNAS_FLAG_PREFIX}{runas_class}"
