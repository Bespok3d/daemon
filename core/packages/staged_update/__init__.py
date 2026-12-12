# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The staged update: a new version is unpacked and checked beside the installed one, swapped in
only once nothing refuses it, and kept only once it fully worked. `staging` holds the folders an
update keeps aside, `staged_install` swaps the new version in, `retirement` takes off what it
dropped, `update_outcome` keeps it or puts the installed version back through `rollback`,
`batch_updates` settles a batch's updates, and `cut_off_updates` puts right at start a swap a crash
cut off.
"""
