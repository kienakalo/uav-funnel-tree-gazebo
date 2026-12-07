# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026, Đỗ Lê Chí Kiên and Nguyễn Trương Đăng Quang
# Main libraries: Python standard library (math).
"""Procedure 2: clip off duplicate funnels.

The reference C++ comment in ``algo/ft.cpp`` leaves this step for later
("there is no clip off funnel").  This module is that step on its own: two
funnels that describe the same angular corridor from a common p-side are
compared and, when one is clearly shorter, the redundant child is deleted.

The rule is unchanged from the version that lived in ``funnel_tree.py``:
lengths are squared lengths (``sp2`` in the C++ struct), angles are measured at
the shared vertex v from the common p-side, and equality uses a relative
numerical tolerance.
"""


def clip_children(length_a, angle_a, length_b, angle_b, tolerance=1e-10):
    """Procedure 2, returning (which funnel, which child), 0=left, 1=right.

    Lengths are squared lengths; angles are at v from the common p-side.
    Equality uses a relative numerical tolerance.
    """
    da = angle_a - angle_b
    dl = length_a - length_b
    leps = tolerance * max(1., abs(length_a), abs(length_b))
    if abs(da) <= tolerance:
        return []
    if dl < -leps:
        return [('B', 1 if da > 0 else 0)]
    if dl > leps:
        return [('A', 0 if da > 0 else 1)]
    return [('A', 0), ('B', 1)] if da > 0 else [('A', 1), ('B', 0)]


class ClipBook:
    """One occupied funnel per (p, q, v), plus the deletions already made."""

    def __init__(self):
        self.occupied = {}

    def consider(self, key, funnel, length, angle):
        """Compare a new right child with the funnel already at ``key``.

        Returns ``(events, deleted)``: one comparison event when a previous
        funnel exists, and the number of children newly marked deleted.
        """
        previous = self.occupied.get(key)
        if previous is None:
            self.occupied[key] = (funnel, length, angle)
            return 0, 0

        old, old_length, old_angle = previous
        deleted = 0
        for who, side in clip_children(length, angle, old_length, old_angle):
            child = (funnel if who == 'A' else old).children[side]
            if not child.deleted:
                child.deleted = True
                deleted += 1
        if length < previous[1]:
            self.occupied[key] = (funnel, length, angle)
        return 1, deleted
