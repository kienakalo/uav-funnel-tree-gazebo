#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026, Đỗ Lê Chí Kiên and Nguyễn Trương Đăng Quang
# Main libraries: Python standard library (argparse, math, sys, time, pathlib);
# local modules (shortest_paths, mesh_off).
"""Run Funnel Tree on OFF meshes and write GEOM path files.

This is the Python counterpart of ``ft_main.cpp``: input is a triangle mesh,
output is one line per vertex, each line starting with the number of points of
the shortest path from the source to that vertex, followed by the points.

The source index is zero-based, as in the Python mesh.  ``ft_main.cpp`` sets
``s = 1`` while the sample output files in the reference archive start at
vertex 0; pass ``--source`` to choose explicitly.
"""
import argparse
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'lib'))
sys.path.insert(0, str(ROOT / 'algo'))
from mesh_off import read_mesh
from shortest_paths import solve

DEFAULT_INPUT = ROOT / 'data/raw/meshes'
DEFAULT_OUTPUT = ROOT / 'generated/routes'


def format_point(point):
    return f'[{point[0]:.4f} {point[1]:.4f} {point[2]:.4f}]'


def write_geom(path, paths):
    """Write the same text as the C++ ``operator<<`` on ``Point``."""
    with path.open('w', encoding='utf-8', newline='\n') as handle:
        for path_points in paths:
            handle.write(f'{len(path_points)} ')
            for point in path_points:
                handle.write(f'{format_point(point)} ')
            handle.write('\n')


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('meshes', nargs='*', type=Path,
                        help='OFF mesh files (default: every .off in --input)')
    parser.add_argument('--mesh', action='append', type=Path, default=[],
                        help='OFF mesh file; repeatable (same as positional)')
    parser.add_argument('--input', type=Path, default=DEFAULT_INPUT,
                        help='Folder scanned when no mesh is given')
    parser.add_argument('--output', type=Path, default=DEFAULT_OUTPUT,
                        help='Folder for <mesh>.geom (default: generated/routes)')
    parser.add_argument('--source', type=int, default=0,
                        help='Source vertex, zero-based (default: 0)')
    parser.add_argument('--skip', action='append', default=[], metavar='NAME',
                        help='Skip this mesh name when scanning --input; repeatable')
    parser.add_argument('--seconds', type=float, default=1800.,
                        help='Time limit for one solve (default: 1800)')
    parser.add_argument('--max-nodes', type=int, default=200000,
                        help='Node limit for one propagation (default: 200000)')
    parser.add_argument('--no-clipping', action='store_true',
                        help='Disable funnel clipping')
    args = parser.parse_args()

    requested = list(args.meshes) + list(args.mesh)
    meshes = requested if requested else sorted(
        path for path in args.input.glob('*.off')
        if not path.name.endswith('.glb2off.off'))
    meshes = [path for path in meshes if path.name not in set(args.skip)]
    if not meshes:
        raise SystemExit(f'ft_main: no .off mesh in {args.input}')
    args.output.mkdir(parents=True, exist_ok=True)
    clipping = not args.no_clipping
    for number, mesh_path in enumerate(meshes, 1):
        print(f'[{number}/{len(meshes)}] {mesh_path.name}: solving', flush=True)
        started = time.monotonic()
        mesh = read_mesh(mesh_path)
        paths, stats = solve(mesh, args.source, timeout=args.seconds,
                             max_nodes=args.max_nodes, clipping=clipping)
        output = args.output / f'{mesh_path.stem}.geom'
        write_geom(output, paths)
        elapsed = time.monotonic() - started
        print(f'  {len(paths)} paths, {stats["propagations"]} propagations, '
              f'{elapsed:.1f} s')
        print(f'  Save at: {output}')


if __name__ == '__main__':
    main()
