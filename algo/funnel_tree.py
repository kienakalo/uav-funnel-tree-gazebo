# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026, Đỗ Lê Chí Kiên and Nguyễn Trương Đăng Quang
# Main libraries: Python standard library (dataclasses, math, time).
"""Core Funnel Tree: seed fan, propagation and face-strip reconstruction.

Direct port of ``subFunnelTree`` and the reconstruction step in the reference
C++ file ``algo/ft.cpp``.  Lengths are stored squared (``sp2``, ``pq2``), as in
the C++ struct, and angles are radians.  Procedure 2 (clipping) lives in
``clip_funnels.py``; the multi-source comparison lives in
``shortest_paths.py``.
"""
from dataclasses import dataclass, field
import math
import time

from clip_funnels import ClipBook

PI = math.pi


def angle_sides(ab2, bc2, ca2):
    """Angle at B from three squared sides, as the C++ ``angle()``."""
    denominator = 2. * math.sqrt(max(0., ab2 * bc2))
    if denominator <= 1e-28:
        return 0.0
    return math.acos(max(-1., min(1., (ab2 + bc2 - ca2) / denominator)))


def cal_pv2(pqv, pq2, qv2):
    """Squared p-v side from the C++ ``calPV2``."""
    return max(0., pq2 + qv2 - 2. * math.sqrt(max(0., pq2 * qv2))
               * math.cos(pqv))


def distance2(mesh, a, b):
    return mesh.distance(a, b) ** 2


@dataclass(eq=False)
class Funnel:
    p: int
    q: int
    x: int
    sequence: tuple
    sp2: float
    pq2: float
    spq: float
    psw: float
    pqv: float = 0.
    a: int = -1
    asp: float = 0.
    deleted: bool = False
    children: list = field(default_factory=list)


def seeds(mesh, source):
    remaining = set(mesh.vertex_faces[source])
    result = []
    # Traverse incident triangles consistently; supports a single boundary fan too.
    boundary = [v for edge, faces in mesh.edge_faces.items()
                if source in edge and len(faces) == 1 for v in edge if v != source]
    if boundary:
        p = boundary[0]
        face_id = mesh.edge_faces[tuple(sorted((source, p)))][0]
    else:
        face_id = min(remaining)
        p = next(v for v in mesh.faces[face_id] if v != source)
    while remaining:
        if face_id not in remaining:
            raise ValueError('Incident faces are not one manifold fan.')
        remaining.remove(face_id)
        q = mesh.third_vertex(face_id, source, p)
        result.append(Funnel(p, q, p, (face_id,), distance2(mesh, source, p),
                             distance2(mesh, p, q), mesh.angle(source, p, q),
                             mesh.angle(p, source, q), a=p))
        next_face = mesh.other_face(source, q, face_id)
        if not remaining:
            break
        if next_face is None:
            raise ValueError('Disconnected incident fan.')
        p, face_id = q, next_face
    return result


def propagate(mesh, source, deadline, max_nodes, clipping=True):
    """Propagate one funnel tree from ``source``; no path is reconstructed.

    Returns ``(levels, stats)``.  ``levels`` is the tree by depth, as
    ``subFunnelTree`` builds it.  ``clip_funnels.ClipBook`` applies Procedure 2
    when ``clipping`` is true.
    """
    roots = seeds(mesh, source)
    levels = [roots]
    clip = ClipBook() if clipping else None
    stats = {'source': source, 'nodes': len(roots), 'clip_events': 0,
             'deleted_children': 0, 'levels': 0}
    while levels[-1]:
        if time.monotonic() > deadline:
            raise TimeoutError('Funnel propagation time limit exceeded.')
        if len(levels) > len(mesh.faces) + 1:
            raise RuntimeError('Face-level limit exceeded; inspect topology or algorithm.')
        new = []
        for f in levels[-1]:
            if f.deleted:
                continue
            while True:
                if time.monotonic() > deadline:
                    raise TimeoutError('Funnel propagation time limit exceeded.')
                face = mesh.other_face(f.x, f.q, f.sequence[-1])
                if face is None or face in f.sequence:
                    break
                f.sequence += (face,)
                v = mesh.third_vertex(face, f.x, f.q)
                f.pqv += mesh.angle(f.x, f.q, v)
                vq2 = distance2(mesh, v, f.q)
                pv2 = cal_pv2(f.pqv, f.pq2, vq2)
                vpq = angle_sides(pv2, f.pq2, vq2)
                if f.pqv > PI:
                    vpq = -vpq
                beta = f.spq + vpq
                if beta >= PI:
                    f.x = v
                    continue
                sv2 = cal_pv2(beta, f.sp2, pv2)
                psv = angle_sides(f.sp2, sv2, pv2)
                f.pqv = mesh.angle(f.x, v, f.q) + vpq + f.pqv - PI
                if psv >= f.psw:
                    f.q, f.pq2, f.spq = v, pv2, beta
                    continue
                pvs = angle_sides(pv2, sv2, f.sp2)
                svq = angle_sides(pv2, vq2, f.pq2) - pvs
                left = Funnel(f.p, v, f.x, f.sequence, f.sp2, pv2, beta, psv,
                              f.pqv, a=f.a, asp=f.asp)
                right = Funnel(v, f.q, v, f.sequence, sv2, vq2, svq,
                               f.psw - psv, a=f.a, asp=f.asp + psv)
                f.children = [left, right]
                if clip is not None:
                    events, deleted = clip.consider((f.p, f.q, v), f, sv2, pvs)
                    stats['clip_events'] += events
                    stats['deleted_children'] += deleted
                new.extend(f.children)
                stats['nodes'] += 2
                if stats['nodes'] > max_nodes:
                    raise RuntimeError('Funnel node limit exceeded; no result certified.')
                break
        levels.append([f for f in new if not f.deleted])
    stats['levels'] = len(levels) - 1
    return levels, stats


def reconstruct(mesh, source, funnel, deadline=None):
    """Reconstruct one geodesic the way the reference C++ does.

    The C++ code walks the selected face strip from the source, carrying the
    anchor ``a`` and the angle ``asp`` stored on the funnel, and places each
    crossing point on the shared edge.  It does not unfold the whole strip.
    """
    target = funnel.p
    if source == target:
        point = mesh.points[source]
        return [(point.x, point.y, point.z)] * 2

    def to3(index):
        point = mesh.points[index]
        return (point.x, point.y, point.z)

    points = [to3(source)]
    a = funnel.a
    b = source
    abc_id = funnel.sequence[0]
    ratio = 1.
    ass2 = funnel.asp
    guard = 0
    if a != target:
        while True:
            if deadline is not None and time.monotonic() > deadline:
                raise TimeoutError('Funnel reconstruction time limit exceeded.')
            triangle = mesh.faces[abc_id]
            c = triangle[0] + triangle[1] + triangle[2] - a - b
            if c == target:
                break
            last = points[-1]
            pa, pc = to3(a), to3(c)
            ax, ay, az = pa[0] - last[0], pa[1] - last[1], pa[2] - last[2]
            cx, cy, cz = pc[0] - last[0], pc[1] - last[1], pc[2] - last[2]
            na = math.sqrt(ax * ax + ay * ay + az * az)
            nc = math.sqrt(cx * cx + cy * cy + cz * cz)
            if na <= 1e-15 or nc <= 1e-15:
                raise ValueError('Degenerate triangle while reconstructing.')
            cosine = (ax * cx + ay * cy + az * cz) / (na * nc)
            asc = math.acos(max(-1., min(1., cosine)))
            if asc < ass2:
                ass2 = PI - ass2
                a, b = b, a
            new_ass2 = ass2 + mesh.angle(b, a, c)
            pa = to3(a)
            as2 = ((last[0] - pa[0]) ** 2 + (last[1] - pa[1]) ** 2
                   + (last[2] - pa[2]) ** 2)
            ac2 = mesh.distance(a, c) ** 2
            b = c
            sine = math.sin(new_ass2)
            if abs(sine) <= 1e-15 or ac2 <= 0:
                raise ValueError('Degenerate angle while reconstructing.')
            ratio = math.sqrt(as2 / ac2) * math.sin(ass2) / sine
            ass2 = new_ass2
            abc_id = mesh.other_face(a, b, abc_id)
            if abc_id is None:
                raise ValueError('Selected geodesic leaves the mesh.')
            pb = to3(b)
            points.append((pa[0] + ratio * (pb[0] - pa[0]),
                           pa[1] + ratio * (pb[1] - pa[1]),
                           pa[2] + ratio * (pb[2] - pa[2])))
            guard += 1
            if guard > len(mesh.faces) + 1:
                raise ValueError('Face-strip reconstruction did not terminate.')
    target3 = to3(target)
    if math.dist(target3, points[-1]) > 1e-8:
        points.append(target3)
    return [tuple(map(float, point)) for point in points]


def __getattr__(name):
    """Keep the old imports working while the path layer moved out."""
    if name in ('solve', 'solve_targets', 'trace_path'):
        from shortest_paths import solve, solve_targets, trace_path
        return {'solve': solve, 'solve_targets': solve_targets,
                'trace_path': trace_path}[name]
    raise AttributeError(f'module {__name__!r} has no attribute {name!r}')
