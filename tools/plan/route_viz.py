#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026, Đỗ Lê Chí Kiên and Nguyễn Trương Đăng Quang
# Main libraries: NumPy, Matplotlib; Python stdlib (argparse, math, sys,
# pathlib); local modules (mesh_off, figstamp, plotting).
"""Render planned GEOM paths to PNG, or show them in a 3D window.

Input:  generated/routes/*.geom        (written by tools/plan/ft_main.py)
        data/processed/meshes/<stem>.off  (the mesh the GEOM was solved on)
Output: generated/routes/<stem>.png

Rendering is separate from planning so a view can be redrawn without running
the solver again. Every line of the GEOM file is a route from the source to one
vertex; drawing all of them is unreadable on a 4489-vertex envelope, so the
longest `--max-routes` are drawn and `--goal` can highlight one in red.

Examples:
  .venv/bin/python tools/plan/route_viz.py
  .venv/bin/python tools/plan/route_viz.py --goal 3604
  .venv/bin/python tools/plan/route_viz.py --geom generated/routes/cliff.geom --show
"""
import argparse
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'lib'))

import numpy as np
import matplotlib
from plotting import unavailable_message, use_interactive

if '--show' in sys.argv:
    if use_interactive() is None:
        raise SystemExit(f'route_viz: {unavailable_message()}')
else:
    matplotlib.use('Agg')
import matplotlib.pyplot as plt

from mesh_off import read_off
from figstamp import save as save_stamped

DEFAULT_INPUT = ROOT / 'generated/routes'
DEFAULT_MESHES = ROOT / 'data/processed/meshes'
COLOURS = ('#e67e22', '#8e44ad', '#16a085', '#2980b9', '#d35400',
           '#7f8c8d', '#c0392b', '#2c3e50')
LABELS = {
    'shown': ('shown', ''),
    'goal': ('highlight', ''),
    'vertices': ('vertices', ''),
    'triangles': ('triangles', ''),
}


def read_geom(path):
    """One route per line: count, then that many ``[x y z]`` points."""
    routes = []
    for number, line in enumerate(Path(path).read_text(encoding='utf-8').splitlines(), 1):
        tokens = line.replace('[', ' ').replace(']', ' ').split()
        if not tokens:
            continue
        count = int(tokens[0])
        values = [float(token) for token in tokens[1:]]
        if len(values) != 3 * count:
            raise SystemExit(f'{path}: line {number} does not hold {count} points')
        routes.append([tuple(values[3 * index:3 * index + 3])
                       for index in range(count)])
    return routes


def route_length(points):
    return sum(math.dist(points[index], points[index - 1])
               for index in range(1, len(points)))


def default_goal(geom_path, routes):
    """The line Gazebo flies by default: the envelope target corner.

    `main.py simulate` defaults to the crop corner opposite the source, so the
    image and the flight show the same route. Other meshes fall back to their
    longest path.
    """
    if geom_path.stem == 'city.crop.triangulation':
        crop = ROOT / 'data/processed/meshes/city.crop.off'
        surface = ROOT / 'data/processed/meshes/city.crop.triangulation.off'
        if crop.is_file() and surface.is_file():
            from mesh_off import read_off
            crop_points, _ = read_off(crop)
            surface_points, _ = read_off(surface)
            high = crop_points.max(axis=0)
            distance = ((surface_points[:, 0] - high[0]) ** 2
                        + (surface_points[:, 1] - high[1]) ** 2)
            return int(distance.argmin())
    candidates = [(index, route) for index, route in enumerate(routes)
                  if len(route) >= 2 and route[0] != route[-1]]
    if not candidates:
        return None
    return max(candidates, key=lambda item: route_length(item[1]))[0]


def render(geom_path, output, mesh_dir, limit, goal, show,
           elev=42., azim=-55., zoom=1.2, dense_limit=60):
    routes = read_geom(geom_path)
    mesh_path = Path(mesh_dir) / f'{geom_path.stem}.off'
    if not mesh_path.is_file():
        raise SystemExit(f'route_viz: missing mesh {mesh_path}')
    points, faces = read_off(mesh_path)

    figure = plt.figure(figsize=(10, 9))
    axes = figure.add_subplot(111, projection='3d')
    axes.plot_trisurf(points[:, 0], points[:, 1], points[:, 2], triangles=faces,
                      cmap='viridis', linewidth=0., alpha=.55,
                      antialiased=len(faces) <= 20000)

    reachable = [(index, route) for index, route in enumerate(routes)
                 if len(route) >= 2 and route[0] != route[-1]]
    start = reachable[0][1][0] if reachable else None
    if start is not None:
        axes.scatter(*start, color='#167a40', s=90, depthshade=False, zorder=5,
                     label='START')

    # A 4489-line envelope cannot be drawn: keep only the route Gazebo flies.
    # A fixture has a handful of lines, so every one of them is drawn.
    if limit is None:
        limit = 0 if len(reachable) > dense_limit else -1
    if limit < 0:
        chosen = reachable
    elif limit == 0:
        chosen = []
    elif len(reachable) > limit:
        chosen = sorted(reachable, key=lambda item: route_length(item[1]),
                        reverse=True)[:limit]
    else:
        chosen = reachable
    labelled = goal is not None or len(chosen) <= 12
    for number, (index, route) in enumerate(chosen, 1):
        waypoints = np.array(route)
        colour = COLOURS[(number - 1) % len(COLOURS)]
        axes.plot(waypoints[:, 0], waypoints[:, 1], waypoints[:, 2],
                  color=colour, linewidth=1., alpha=.85,
                  label=(f'line {index} — {route_length(route):.2f} m'
                         if labelled else None))
        axes.scatter(*waypoints[-1], color=colour, marker='*', s=40,
                     depthshade=False, zorder=4)

    if goal is None and limit == 0:
        goal = default_goal(geom_path, routes)
    if goal is not None and not (0 <= goal < len(routes) and len(routes[goal]) >= 2):
        # The same --goal is passed for every GEOM; fixtures are much smaller.
        goal = None
    if goal is not None:
        highlighted = np.array(routes[goal])
        axes.plot(highlighted[:, 0], highlighted[:, 1], highlighted[:, 2],
                  color='#c0392b', linewidth=2.6,
                  label=f'goal {goal} — {route_length(routes[goal]):.2f} m')
        axes.scatter(*highlighted[-1], color='#c0392b', marker='*', s=140,
                     depthshade=False, zorder=6, label='GOAL')
    if labelled and (chosen or goal is not None):
        axes.legend(loc='upper left', fontsize=8)

    span = points.max(axis=0) - points.min(axis=0)
    axes.set_box_aspect(tuple(float(value) or 1. for value in span), zoom=zoom)
    axes.view_init(elev=elev, azim=azim)
    axes.set_xlabel('X')
    axes.set_ylabel('Y')
    axes.set_zlabel('Z')
    shown = len(chosen)
    title = f'{geom_path.stem} — {len(routes)} paths, showing {shown}'
    if goal is not None:
        title += f', goal {goal}'
    axes.set_title(title)

    if show:
        plt.show()
        plt.close(figure)
        return None
    parameters = {'shown': shown, 'vertices': int(len(points)),
                  'triangles': int(len(faces))}
    if goal is not None:
        parameters['goal'] = goal
    image = save_stamped(figure, output, parameters=parameters,
                         labels=LABELS, script=__file__, subject=title)
    plt.close(figure)
    return image


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--geom', type=Path, action='append',
                        help='GEOM file; repeat for several (default: every *.geom)')
    parser.add_argument('--input', type=Path, default=DEFAULT_INPUT,
                        help='Folder scanned when --geom is not given')
    parser.add_argument('--meshes', type=Path, default=DEFAULT_MESHES,
                        help='Folder holding the OFF mesh with the same stem')
    parser.add_argument('--output', type=Path, default=DEFAULT_INPUT,
                        help='PNG folder (default: generated/routes)')
    parser.add_argument('--max-routes', type=int, default=None, metavar='N',
                        help='Draw at most N context routes, the longest ones. '
                             'Default: every line when the GEOM has at most 60, '
                             'otherwise only the selected route; -1 draws every '
                             'route, 0 only the selected one')
    parser.add_argument('--goal', type=int, default=None,
                        help='Highlight this line (default: the one Gazebo flies)')
    parser.add_argument('--elev', type=float, default=42.,
                        help='Camera elevation in degrees (default: 42)')
    parser.add_argument('--azim', type=float, default=-55.,
                        help='Camera azimuth in degrees (default: -55)')
    parser.add_argument('--zoom', type=float, default=1.2,
                        help='Box zoom for the 3D axes (default: 1.2)')
    parser.add_argument('--show', action='store_true',
                        help='Open a 3D window instead of writing PNG files')
    args = parser.parse_args()

    if args.geom:
        paths = [path.resolve() for path in args.geom]
    else:
        paths = sorted(path for path in args.input.glob('*.geom')
                       if 'city.glb2off' not in path.name)
    if not paths:
        raise SystemExit(f'route_viz: no .geom file in {args.input}; '
                         'run tools/plan/ft_main.py first')
    args.output.mkdir(parents=True, exist_ok=True)
    for path in paths:
        if not path.is_file():
            raise SystemExit(f'route_viz: missing {path}')
        output = args.output / f'{path.stem}.png'
        image = render(path, output, args.meshes, args.max_routes, args.goal,
                       args.show, args.elev, args.azim, args.zoom)
        if image is not None:
            print(f'Save at: {image}')
    if not args.show:
        print(f'Rendered {len(paths)} route file(s) to {args.output}')


if __name__ == '__main__':
    main()
