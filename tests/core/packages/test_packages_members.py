# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Which members of a .b3 the daemon treats as docs, never deployed."""

from core.packages import members


def test_is_doc_member_matches_doc_tree() -> None:
    assert members.is_doc_member("doc")
    assert members.is_doc_member("doc/README.md")
    assert not members.is_doc_member("files/doc.cfg")
