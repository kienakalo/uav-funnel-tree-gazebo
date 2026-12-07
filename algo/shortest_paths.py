# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026, Đỗ Lê Chí Kiên and Nguyễn Trương Đăng Quang
# Main libraries: Python standard library (dataclasses, math, time).
"""Funnel tree for finding shortest paths.

Direct port of ``FunnelTree()`` in ``algo/ft.cpp``.  The reference does not run
a graph search: it builds one funnel tree from the source, one from every
secondary (concave) vertex, then compares, for each vertex, the direct path
with the path through a secondary tree and keeps the shorter one.  A shortest
path can bend only at a concave vertex, so a chain of such comparisons is
enough.

Lengths are squared throughout, as in the C++ ``PathInfo`` (``sp2``,
``totalLength``); the square root is taken only when a distance is printed.
The C++ code makes ``C - 1`` passes over the secondary vertices and then one
final pass over every vertex.  This module keeps that order.
"""
from dataclasses import dataclass
import math
import time

from funnel_tree import PI, Funnel, propagate, reconstruct


@dataclass
class PathInfo:
    """One row of the C++ ``PathInfo``: linear length, funnel and source.

    ``generatePathInfo`` takes the square root before returning in C++, so the
    merge below adds linear lengths; the funnel itself keeps ``sp2`` squared.
    """

    length: float
    funnel: object = None
    origin: int = 0


def _path_info(mesh, source, deadline, max_nodes, clipping):
    """Port of ``generatePathInfo``: best funnel per vertex from one source."""
    levels, _stats = propagate(mesh, source, deadline, max_nodes, clipping)
    infos = [PathInfo(math.inf, None, source) for _ in range(len(mesh.points))]
    infos[source].length = 0.
    for level in levels:
        for funnel in level:
            length = math.sqrt(funnel.sp2)
            if infos[funnel.p].length > length:
                infos[funnel.p] = PathInfo(length, funnel, source)
    # An open fan has one terminal q that never becomes another root's p.
    for face_id in mesh.vertex_faces[source]:
        for vertex in mesh.faces[face_id]:
            if vertex == source:
                continue
            length = mesh.distance(source, vertex)
            if length <= infos[vertex].length + 1e-12:
                q = mesh.third_vertex(face_id, source, vertex)
                infos[vertex] = PathInfo(
                    length,
                    Funnel(vertex, q, vertex, (face_id,), length ** 2,
                           mesh.distance(vertex, q) ** 2,
                           mesh.angle(source, vertex, q),
                           mesh.angle(vertex, source, q), a=vertex),
                    source)
    return infos


def _secondary_sources(mesh, source):
    """Vertices where a shortest path may bend: total angle over the threshold."""
    boundary = {vertex for edge, adjacent in mesh.edge_faces.items()
                if len(adjacent) == 1 for vertex in edge}
    result = []
    for vertex in range(len(mesh.points)):
        if vertex == source:
            continue
        total = 0.
        for face in mesh.vertex_faces[vertex]:
            a, b = [other for other in mesh.faces[face] if other != vertex]
            total += mesh.angle(a, vertex, b)
        if total > (PI if vertex in boundary else 2 * PI) + 1e-5:
            result.append(vertex)
    return result


def trace_path(mesh, source, vertex, previous, cache, deadline):
    """Concatenate the comparison chain down to one vertex."""
    if vertex in cache:
        return cache[vertex]
    if vertex == source:
        point = mesh.points[vertex]
        path = [(point.x, point.y, point.z)] * 2
    else:
        origin, funnel = previous[vertex]
        try:
            segment = reconstruct(mesh, origin, funnel, deadline=deadline)
        except ValueError:
            # A grid-aligned mesh can put the unfolded line exactly on a
            # vertex; that strip cannot be reconstructed. Treat the target as
            # unreachable instead of aborting the whole solve.
            return None
        if origin == source:
            path = segment
        else:
            origin_path = trace_path(mesh, source, origin, previous, cache,
                                     deadline)
            if origin_path is None:
                return None
            path = origin_path[:-1] + segment
    cache[vertex] = path
    return path


def _solve(mesh, source, targets, timeout, max_nodes, clipping,
           missing_ok=False):
    deadline = time.monotonic() + timeout
    concave = _secondary_sources(mesh, source)
    infos = _path_info(mesh, source, deadline, max_nodes, clipping)
    sub_infos = []
    usable = []
    for vertex in concave:
        try:
            sub_infos.append(_path_info(mesh, vertex, deadline, max_nodes, clipping))
        except ValueError:
            # A cropped raw scene can have a vertex whose incident faces do not
            # form one fan; the reference would fail here. Skip that source.
            continue
        usable.append(vertex)
    concave = usable

    def update(vertex):
        for index, origin in enumerate(concave):
            length = infos[origin].length + sub_infos[index][vertex].length
            if infos[vertex].length > length:
                infos[vertex] = PathInfo(length, sub_infos[index][vertex].funnel,
                                         origin)

    for _ in range(1, len(concave)):
        for vertex in concave:
            update(vertex)
    for vertex in targets:
        update(vertex)

    previous = {vertex: (info.origin, info.funnel)
                for vertex, info in enumerate(infos)
                if vertex != source and info.funnel is not None}
    cache = {}
    paths = {}
    for target in targets:
        if target == source:
            paths[target] = trace_path(mesh, source, source, previous, cache,
                                       deadline)
            continue
        if infos[target].funnel is None:
            if missing_ok:
                paths[target] = []
                continue
            raise ValueError(f'No funnel reached vertex {target}.')
        path = trace_path(mesh, source, target, previous, cache, deadline)
        if path is None:
            if missing_ok:
                paths[target] = []
                continue
            raise ValueError(f'Could not reconstruct vertex {target}.')
        paths[target] = path
    stats = {'sources_considered': 1 + len(concave),
             'propagations': 1 + len(concave), 'clipping': clipping,
             'implementation_status': 'experimental; validate per mesh'}
    return paths, stats


def solve_targets(mesh, source, targets, timeout=20., max_nodes=200000,
                  clipping=True):
    """Shortest paths from the source to the requested vertices only."""
    targets = sorted({int(target) for target in targets})
    if not targets:
        raise ValueError('No target vertices.')
    if any(target < 0 or target >= len(mesh.points) for target in targets):
        raise ValueError('Target out of range.')
    if not 0 <= source < len(mesh.points):
        raise ValueError('Source out of range.')
    return _solve(mesh, source, targets, timeout, max_nodes, clipping)


def solve(mesh, source, timeout=20., max_nodes=200000, clipping=True):
    """Paths from the source to every vertex, as a list indexed by vertex."""
    targets = list(range(len(mesh.points)))
    paths, stats = _solve(mesh, source, targets, timeout, max_nodes, clipping,
                          missing_ok=True)
    return [paths[vertex] for vertex in targets], stats
