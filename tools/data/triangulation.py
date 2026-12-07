#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026, Đỗ Lê Chí Kiên and Nguyễn Trương Đăng Quang
# Main libraries: NumPy, Shapely; Python stdlib (argparse, heapq, math, sys,
# pathlib); local modules (mesh_off).
"""Triangulate a navigation surface over the cropped city mesh.

Input:  data/processed/meshes/city.crop.off
Output: data/processed/meshes/city.crop.triangulation.off

The surface is the same conservative clearance envelope used by the delivery
experiment: whole cells over the crop, raised by the vertical clearance and
spread into ramps. It spans the crop and a margin around it, so the envelope
starts and ends at clearance height instead of a cliff. Coordinates are in the
normalized Z-up frame, the same one the crop is written in.

The funnel algorithm runs on this surface, not on the raw crop: the grid is a
closed manifold height field, while the cropped scene is an open triangle soup
with hundreds of boundary fans.

Start and goal default to two opposite corners of the crop and are placed on
the surface, which is what the drone flies on. Pass ``--start``/``--goal`` to
choose a different pair; the Z value is ignored unless ``--off-surface`` is
given.
"""
import argparse
import heapq
import json
import math
import sys
from pathlib import Path

import numpy as np
from shapely import polygons
from shapely.geometry import box
from shapely.strtree import STRtree

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'lib'))
from mesh_off import inspect_mesh, read_off, write_off

DEFAULT_INPUT = ROOT / 'data/processed/meshes/city.crop.off'
DEFAULT_OUTPUT = ROOT / 'data/processed/meshes/city.crop.triangulation.off'
CLEARANCE = 1.5
HALF_WIDTH = 1.6
MAX_AXIS_SLOPE = .5
DEFAULT_CELL = 2.
DEFAULT_MARGIN = 16.


def relative(path):
    path = Path(path).resolve()
    return path.relative_to(ROOT) if path.is_relative_to(ROOT) else path


def build_surface(triangles, start, goal, step, coverage='city',
                  clearance=CLEARANCE, half_width=HALF_WIDTH,
                  max_slope=MAX_AXIS_SLOPE, margin=DEFAULT_MARGIN,
                  on_surface=True):
    """Every whole mesh cell clears all inflated city-triangle AABBs below it."""
    low, high = triangles.min(axis=1), triangles.max(axis=1)
    spatial = STRtree(polygons(triangles[:, :, :2]))
    xy = np.array([start[:2], goal[:2]])
    if coverage == 'city':
        extent = np.vstack((low[:, :2], high[:, :2], xy))
    else:
        extent = xy
    minimum = np.floor((extent.min(axis=0) - margin) / step) * step
    maximum = np.ceil((extent.max(axis=0) + margin) / step) * step
    xs = np.unique(np.r_[np.arange(minimum[0], maximum[0] + step / 2, step), xy[:, 0]])
    ys = np.unique(np.r_[np.arange(minimum[1], maximum[1] + step / 2, step), xy[:, 1]])
    required = np.empty((len(xs) - 1, len(ys) - 1))
    for i in range(len(xs) - 1):
        for j in range(len(ys) - 1):
            query = box(xs[i] - half_width, ys[j] - half_width,
                        xs[i + 1] + half_width, ys[j + 1] + half_width)
            ids = spatial.query(query)
            required[i, j] = (float(high[ids, 2].max()) if len(ids) else 0.) + clearance
    heights = np.full((len(xs), len(ys)), clearance)
    for di, dj in ((0, 0), (1, 0), (0, 1), (1, 1)):
        section = heights[di:di + len(xs) - 1, dj:dj + len(ys) - 1]
        np.maximum(section, required, out=section)

    # Spread roof heights outward to make ramps. This only raises the envelope.
    queue = [(-float(h), i, j) for (i, j), h in np.ndenumerate(heights)]
    heapq.heapify(queue)
    while queue:
        negative_height, i, j = heapq.heappop(queue)
        height = -negative_height
        if height < heights[i, j] - 1e-10:
            continue
        for a, b in ((i - 1, j), (i + 1, j), (i, j - 1), (i, j + 1)):
            if not (0 <= a < len(xs) and 0 <= b < len(ys)):
                continue
            distance = math.hypot(xs[a] - xs[i], ys[b] - ys[j])
            candidate = height - max_slope * distance
            if candidate > heights[a, b] + 1e-10:
                heights[a, b] = candidate
                heapq.heappush(queue, (-candidate, a, b))

    points = np.array([(x, y, heights[i, j]) for i, x in enumerate(xs)
                       for j, y in enumerate(ys)])
    faces = []
    for i in range(len(xs) - 1):
        for j in range(len(ys) - 1):
            a = i * len(ys) + j
            b, c, d = a + len(ys), a + 1, a + len(ys) + 1
            faces.extend([(a, b, c), (b, d, c)])
            if min(heights[i, j], heights[i + 1, j], heights[i, j + 1],
                   heights[i + 1, j + 1]) < required[i, j] - 1e-9:
                raise ValueError('Surface clearance construction failed')
    faces = np.array(faces, dtype=int)
    stats = inspect_mesh(points, faces)
    for key in ('nonmanifold_edges', 'bad_boundary_vertices',
                'disconnected_vertex_fans', 'degenerate_triangles'):
        if stats[key]:
            raise ValueError(f'Invalid surface topology: {key}')
    source = int(np.linalg.norm(points[:, :2] - xy[0], axis=1).argmin())
    target = int(np.linalg.norm(points[:, :2] - xy[1], axis=1).argmin())
    # Entry and delivery descent must also have clear vertical columns. On the
    # surface the column is a single point, so only the cell's own roof counts.
    for location, surface_index in ((start, source), (goal, target)):
        x, y, bottom = location
        ids = spatial.query(box(x - half_width, y - half_width,
                                x + half_width, y + half_width))
        top = points[surface_index, 2]
        if on_surface:
            bottom = top
        overlap = ((high[ids, 2] >= min(bottom, top) - .2) &
                   (low[ids, 2] <= max(bottom, top) + .2))
        if overlap.any():
            raise ValueError('The vertical surface entry or delivery descent '
                             'intersects city geometry')
    return points, faces, source, target, stats


def default_endpoints(points, margin):
    """Two opposite corners of the crop, at clearance height."""
    low = points.min(axis=0)
    high = points.max(axis=0)
    return (np.array([low[0], low[1], 0.]),
            np.array([high[0], high[1], 0.]))


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('mesh', nargs='?', type=Path, default=DEFAULT_INPUT,
                        help='Cropped OFF mesh (default: city.crop.off)')
    parser.add_argument('--start', nargs=3, type=float, default=None,
                        metavar=('X', 'Y', 'Z'),
                        help='Envelope start point (default: crop corner)')
    parser.add_argument('--goal', nargs=3, type=float, default=None,
                        metavar=('X', 'Y', 'Z'),
                        help='Envelope goal point (default: opposite corner)')
    parser.add_argument('--cell', type=float, default=DEFAULT_CELL,
                        help=f'Grid cell in metres (default: {DEFAULT_CELL:g})')
    parser.add_argument('--margin', type=float, default=DEFAULT_MARGIN,
                        help=f'Room around the crop for the ramps '
                             f'(default: {DEFAULT_MARGIN:g})')
    parser.add_argument('--clearance', type=float, default=CLEARANCE,
                        help=f'Vertical clearance above the city in metres '
                             f'(default: {CLEARANCE})')
    parser.add_argument('--half-width', type=float, default=HALF_WIDTH,
                        help=f'Inflation around each cell in metres '
                             f'(default: {HALF_WIDTH})')
    parser.add_argument('--max-slope', type=float, default=MAX_AXIS_SLOPE,
                        help=f'Largest height change per metre while spreading '
                             f'the envelope (default: {MAX_AXIS_SLOPE})')
    parser.add_argument('--coverage', choices=('city', 'mission'), default='city')
    parser.add_argument('--off-surface', action='store_true',
                        help='Keep the Z of --start/--goal instead of the surface')
    parser.add_argument('--output', type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument('--force', action='store_true',
                        help='Overwrite an existing surface')
    args = parser.parse_args()
    if not args.mesh.is_file():
        parser.error(f'Missing cropped mesh: {args.mesh}. Run tools/data/crop_mesh.py first.')
    if args.output.exists() and not args.force:
        parser.error(f'{args.output} already exists; pass --force to overwrite')

    points, faces = read_off(args.mesh)
    points = np.asarray(points, dtype=float)
    faces = np.asarray(faces, dtype=int)
    start, goal = default_endpoints(points, args.margin)
    if args.start is not None:
        start = np.array(args.start)
    if args.goal is not None:
        goal = np.array(args.goal)
    surface, surface_faces, source, target, stats = build_surface(
        points[faces], start, goal, args.cell, args.coverage,
        args.clearance, args.half_width, args.max_slope, args.margin,
        on_surface=not args.off_surface)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    write_off(args.output, surface, surface_faces)
    parameters = {
        'cell': args.cell, 'margin': args.margin, 'coverage': args.coverage,
        'vertical_clearance': args.clearance,
        'horizontal_half_width': args.half_width,
        'max_axis_slope': args.max_slope,
    }
    result = {
        'vertices': int(len(surface)), 'triangles': int(len(surface_faces)),
        'edges': int(stats['edges']), 'surface_source': int(source),
        'surface_target': int(target),
        'nonmanifold_edges': int(stats['nonmanifold_edges']),
    }
    print('Parameters:', json.dumps(parameters))
    print('Result:', json.dumps(result))
    print(f'Start: {np.round(start, 3).tolist()} -> vertex {source}')
    print(f'Goal:  {np.round(goal, 3).tolist()} -> vertex {target}')
    print(f'Save at: {relative(args.output)}')


if __name__ == '__main__':
    main()
