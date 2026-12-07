#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026, Đỗ Lê Chí Kiên and Nguyễn Trương Đăng Quang
# Main libraries: NumPy, Matplotlib; Python stdlib (argparse, json, math, sys,
# pathlib); local modules (mesh_off).
"""Render OFF meshes to PNG, or open them in an interactive 3D window.

GLB files can be opened by Blender, MeshLab or any glTF viewer; OFF files need
a dedicated reader. This tool is that reader. It draws the triangulated
surface and can overlay the expected paths from data/expected. It saves one PNG
per mesh under generated/data_viz/.

Examples:
  .venv/bin/python tools/data/data_viz.py --all
  .venv/bin/python tools/data/data_viz.py L star
  .venv/bin/python tools/data/data_viz.py L --show
"""
import argparse
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'lib'))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np
import matplotlib
from plotting import unavailable_message, use_interactive

if '--show' in sys.argv:
    if use_interactive() is None:
        raise SystemExit(f'data_viz: {unavailable_message()}')
else:
    matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator
from figstamp import save as save_stamped
from mesh_off import read_off

DEFAULT_INPUT = ROOT / 'data/processed/meshes'
DEFAULT_OUTPUT = ROOT / 'generated/data_viz'
LABELS = {
    'cell': ('cell', ' m'),
    'vertical_clearance': ('clearance', ' m'),
    'horizontal_half_width': ('half-width', ' m'),
    'max_axis_slope': ('max-slope', ' m/m'),
    'coverage': ('coverage', ''),
    'width': ('width', ' m'),
    'expected paths': ('expected paths', ''),
    'source': ('source', ''),
    'vertices': ('vertices', ''),
    'triangles': ('triangles', ''),
}


def read_geom(path):
    """Read a reference ``.geom`` file: one line per vertex, count then points."""
    routes = []
    for number, line in enumerate(Path(path).read_text(encoding='utf-8').splitlines(), 1):
        tokens = line.replace('[', ' ').replace(']', ' ').split()
        if not tokens:
            continue
        count = int(tokens[0])
        values = [float(token) for token in tokens[1:]]
        if len(values) != 3 * count:
            raise SystemExit(f'{path}: line {number} does not hold {count} points')
        route = [tuple(values[3 * index:3 * index + 3]) for index in range(count)]
        if any(not all(math.isfinite(value) for value in point) for point in route):
            raise SystemExit(f'{path}: invalid coordinates at line {number}')
        routes.append(route)
    return routes


def stamp_data(points, faces, drawn, show_paths, source):
    """What the picture must carry: the mesh counts and the render options."""
    parameters = {'expected paths': show_paths}
    if source is not None:
        parameters['source'] = source
    facts = {'vertices': int(len(points)), 'triangles': int(len(faces))}
    if drawn != len(faces):
        facts['drawn'] = int(drawn)
    return parameters, facts


def sample_faces(faces, limit):
    """Every n-th triangle, so a 300k-face city can still be previewed."""
    if limit <= 0 or len(faces) <= limit:
        return faces
    stride = int(np.ceil(len(faces) / limit))
    return faces[::stride]


def render(path, output, show_paths, source, show, max_triangles=0,
           elev=42., azim=-55., zoom=1.2):
    points, faces = read_off(path)
    drawn = sample_faces(faces, max_triangles)

    figure = plt.figure(figsize=(9, 8))
    axes = figure.add_subplot(111, projection='3d')
    dense = len(drawn) > 20000
    axes.plot_trisurf(points[:, 0], points[:, 1], points[:, 2],
                      triangles=drawn, cmap='viridis',
                      edgecolor='none' if dense else '#333333',
                      linewidth=0. if dense else 0.2,
                      alpha=1. if dense else 0.95,
                      antialiased=not dense)

    expected = ROOT / 'data/expected' / f'{path.stem}.geom'
    if show_paths and expected.is_file():
        for number, route in enumerate(read_geom(expected), 1):
            route = np.array(route)
            axes.plot(route[:, 0], route[:, 1], route[:, 2],
                      color='#c0392b', linewidth=1.2,
                      label='expected path' if number == 1 else None)
        axes.legend(loc='upper right')

    if source is not None:
        if not 0 <= source < len(points):
            raise SystemExit(f'{path}: source {source} outside 0..{len(points) - 1}')
        axes.scatter(*points[source], color='#e67e22', s=60, depthshade=False,
                     label=f'source {source}')
        axes.legend(loc='upper right')

    span = points.max(axis=0) - points.min(axis=0)
    # A 200 m city is 18 m tall: proportional axes make it a flat sheet, so a
    # thin vertical span is exaggerated for the preview (not for measurement).
    floor = .3 * max(span[0], span[1])
    z_span = span[2] if span[2] >= floor else floor
    axes.set_box_aspect((span[0] or 1., span[1] or 1., z_span or 1.), zoom=zoom)
    axes.zaxis.set_major_locator(MaxNLocator(5))
    axes.view_init(elev=elev, azim=azim)
    axes.set_xlabel('X')
    axes.set_ylabel('Y')
    axes.set_zlabel('Z')
    axes.set_title(f'{path.name} — {len(points)} vertices, {len(faces)} triangles')

    if show:
        plt.show()
        return None
    parameters, facts = stamp_data(points, faces, len(drawn), show_paths, source)
    image = save_stamped(
        figure, output, parameters=parameters, facts=facts,
        labels=LABELS, script=__file__,
        subject=f'{path.name} — {len(points)} vertices, {len(faces)} triangles')
    plt.close(figure)
    return image


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('meshes', nargs='*', metavar='name',
                        help='Mesh stems or paths (default: all with --all)')
    parser.add_argument('--all', action='store_true', help='Render every .off in the input folder')
    parser.add_argument('--skip', action='append', default=[], metavar='NAME',
                        help='Skip this mesh name when scanning with --all; repeatable')
    parser.add_argument('--input', type=Path, default=DEFAULT_INPUT)
    parser.add_argument('--output', type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument('--source', type=int, default=None,
                        help='Mark this vertex index as the path source')
    parser.add_argument('--no-paths', action='store_true',
                        help='Do not overlay data/expected paths')
    parser.add_argument('--max-triangles', type=int, default=0, metavar='N',
                        help='Draw at most N triangles (default: 0, every triangle)')
    parser.add_argument('--elev', type=float, default=42.,
                        help='Camera elevation in degrees (default: 42)')
    parser.add_argument('--azim', type=float, default=-55.,
                        help='Camera azimuth in degrees (default: -55)')
    parser.add_argument('--zoom', type=float, default=1.2,
                        help='Box zoom for the 3D axes (default: 1.2)')
    parser.add_argument('--show', action='store_true',
                        help='Open interactive windows instead of writing PNG files')
    args = parser.parse_args()

    if args.all:
        paths = sorted(path for path in args.input.glob('*.off')
                       if path.name not in set(args.skip))
    else:
        if not args.meshes:
            parser.error('Pass one or more mesh names, or --all')
        paths = []
        for name in args.meshes:
            candidate = Path(name)
            if not candidate.is_file():
                candidate = args.input / (name if name.endswith('.off') else name + '.off')
            if not candidate.is_file():
                parser.error(f'Mesh not found: {name}')
            paths.append(candidate)

    for path in paths:
        output = args.output / f'{path.stem}.png'
        image = render(path, output, not args.no_paths, args.source, args.show,
                       args.max_triangles, args.elev, args.azim, args.zoom)
        if image is not None:
            print(f'Save at: {image}')
    if not args.show:
        print(f'Rendered {len(paths)} mesh(es) to {args.output}')


if __name__ == '__main__':
    main()
