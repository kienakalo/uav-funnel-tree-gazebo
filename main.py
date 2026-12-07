#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026, Đỗ Lê Chí Kiên and Nguyễn Trương Đăng Quang
"""Three stages: data, plan and simulate.

  python3 main.py data      # city.glb -> OFF, crop 20x20, envelope, previews
  python3 main.py plan      # Funnel Tree on OFF meshes -> .geom paths
  python3 main.py simulate  # build a Gazebo world for one GEOM line, fly, score
  python3 main.py           # data, plan, simulate
  python3 main.py flow      # print the commands without running them
"""
import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VENV = ROOT / '.venv/bin/python'
PYTHON = os.environ.get('FUNNEL_PYTHON') or (
    str(VENV) if VENV.is_file() else sys.executable)
PYTHON_NAME = '.venv/bin/python' if PYTHON == str(VENV) else 'python3'

MESHES = ROOT / 'data/processed/meshes'
CROP = MESHES / 'city.crop.off'
SURFACE = MESHES / 'city.crop.triangulation.off'
ROUTES = ROOT / 'generated/routes'
SURFACE_MISSION = 'city.crop.triangulation'

STAGES = {
    'data': [
        {'run': [PYTHON, 'tools/data/copy_meshes.py', '--write']},
        {'run': [PYTHON, 'tools/data/glb2off.py', '--force']},
        {'run': [PYTHON, 'tools/data/crop_mesh.py', '--force']},
        {'run': [PYTHON, 'tools/data/triangulation.py', '--force']},
        {'run': [PYTHON, 'tools/data/data_viz.py', '--all',
                 '--skip', 'city.glb2off.off']},
    ],
    'plan': [
        {'run': [PYTHON, 'tools/plan/ft_main.py']},
        {'run': [PYTHON, 'tools/plan/ft_main.py']},
        {'run': [PYTHON, 'tools/plan/route_viz.py']},
    ],
    'simulate': [
        {'run': [PYTHON, 'tools/simulate/build_world.py']},
        {'run': ['bash', 'tools/simulate/run_simulate.sh']},
        {'run': [PYTHON, 'tools/simulate/validate.py']},
    ],
}

DEFAULT_STAGES = ['data', 'plan', 'simulate']

DESCRIPTIONS = {
    'data': 'city.glb -> OFF, crop 20x20, triangle envelope, previews',
    'plan': 'Funnel Tree on the fixtures and on the envelope -> GEOM + PNG',
    'simulate': 'one Gazebo world, the flight and its validation',
}

CLEARED = {
    'data': [MESHES, ROOT / 'generated/data_viz'],
    'plan': [ROUTES],
}


def surface_endpoints():
    """Source and goal vertex of the envelope: two opposite crop corners.

    The indices are read back from the generated meshes, so no sidecar is
    needed between the data and the plan stage.
    """
    sys.path.insert(0, str(ROOT / 'lib'))
    try:
        from mesh_off import read_off
    except ImportError:
        return 0, 0
    if not (CROP.is_file() and SURFACE.is_file()):
        return 0, 0
    crop, _ = read_off(CROP)
    surface, _ = read_off(SURFACE)
    low, high = crop.min(axis=0), crop.max(axis=0)
    source = int(((surface[:, 0] - low[0]) ** 2
                  + (surface[:, 1] - low[1]) ** 2).argmin())
    target = int(((surface[:, 0] - high[0]) ** 2
                  + (surface[:, 1] - high[1]) ** 2).argmin())
    return source, target


def display(command):
    shown = list(command)
    if shown and shown[0] == PYTHON:
        shown[0] = PYTHON_NAME
    return ' '.join(shown)


def stage_commands(name, args):
    steps = [{'run': list(step['run'])} for step in STAGES[name]]
    if name == 'data':
        steps[2]['run'] += ['--center', f'{args.crop_center[0]:g}',
                            f'{args.crop_center[1]:g}',
                            '--size', f'{args.crop_size[0]:g}',
                            f'{args.crop_size[1]:g}']
        if args.crop_bounds:
            steps[2]['run'] += ['--bounds', *[f'{v:g}' for v in args.crop_bounds]]
        steps[3]['run'] += ['--cell', f'{args.cell:g}']
    if name == 'plan':
        source, target = surface_endpoints()
        steps[0]['run'] += [
            '--source', str(args.source),
            '--seconds', f'{args.seconds:g}',
            '--max-nodes', str(args.max_nodes),
            '--input', str(MESHES),
            '--output', str(ROUTES),
            '--skip', 'city.crop.off',
            '--skip', 'city.glb2off.off',
            '--skip', SURFACE.name,
        ]
        steps[1]['run'] += [
            '--source', str(source),
            '--seconds', f'{args.seconds:g}',
            '--max-nodes', str(args.max_nodes),
            '--mesh', str(SURFACE),
            '--output', str(ROUTES),
        ]
        steps[2]['run'] += ['--goal', str(target)]
        if args.no_clipping:
            steps[0]['run'].append('--no-clipping')
            steps[1]['run'].append('--no-clipping')
    if name == 'simulate':
        geom = (ROUTES / f'{SURFACE_MISSION}.geom').resolve()
        mission = geom.stem
        _, target = surface_endpoints()
        goal = args.goal if args.goal is not None else target
        steps[0]['run'] += ['--geom', str(geom), '--goal', str(goal),
                            '--scene', str(CROP)]
        if not args.no_surface:
            steps[0]['run'] += ['--surface', str(SURFACE)]
        steps[1]['run'] += ['--mission', mission, '--goal', str(goal),
                            '--no-build']
        steps[2]['run'] += ['--mission', mission, '--goal', str(goal)]
        if args.headless:
            steps[1]['run'].append('--headless')
    return steps


def show_flow(args):
    print('Stages:')
    for name, description in DESCRIPTIONS.items():
        print(f'  {name:8s} {description}')
        for step in stage_commands(name, args):
            print('        ' + display(step['run']))
    print('\nNo stage given: ' + ', '.join(DEFAULT_STAGES) + ' in that order.')


def clear(stage):
    for folder in CLEARED.get(stage, []):
        if folder.exists():
            shutil.rmtree(folder)
            print(f'  xoá {folder.relative_to(ROOT)}', flush=True)


def run(command, quiet):
    shown = display(command)
    if not quiet:
        print(f'$ {shown}', flush=True)
    result = subprocess.run(command, cwd=ROOT, text=True,
                            stdout=subprocess.DEVNULL if quiet else None)
    if result.returncode:
        raise SystemExit(f'main.py: lệnh thất bại ({result.returncode}): {shown}')


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('stage', nargs='?', choices=['data', 'plan', 'simulate', 'flow'],
                        help='Stage to run (default: data, plan, simulate)')
    parser.add_argument('--fresh', action='store_true',
                        help='Delete what the selected stages rebuild first')
    parser.add_argument('--quiet', action='store_true', help='Hide tool output')
    parser.add_argument('--crop-center', nargs=2, type=float, default=(0., 0.),
                        metavar=('X', 'Y'), help='Crop centre (default: 0 0)')
    parser.add_argument('--crop-size', nargs=2, type=float, default=(20., 20.),
                        metavar=('W', 'H'), help='Crop size (default: 20 20)')
    parser.add_argument('--crop-bounds', nargs=4, type=float,
                        metavar=('XMIN', 'XMAX', 'YMIN', 'YMAX'),
                        help='Crop window; overrides --crop-center/--crop-size')
    parser.add_argument('--cell', type=float, default=.5,
                        help='Data: envelope grid cell in metres (default: 0.5)')
    parser.add_argument('--source', type=int, default=0,
                        help='Plan: source vertex for the fixtures (default: 0)')
    parser.add_argument('--seconds', type=float, default=1800.,
                        help='Plan: time limit per mesh (default: 1800)')
    parser.add_argument('--max-nodes', type=int, default=200000,
                        help='Plan: node limit (default: 200000)')
    parser.add_argument('--no-clipping', action='store_true',
                        help='Plan: disable funnel clipping')
    parser.add_argument('--goal', type=int, default=None,
                        help='Simulate: goal vertex = GEOM line index '
                             '(default: the envelope target corner)')
    parser.add_argument('--headless', action='store_true',
                        help='Simulate: no Gazebo GUI')
    parser.add_argument('--no-surface', action='store_true',
                        help='Simulate: do not draw the triangulated surface '
                             'over the city')
    args = parser.parse_args()

    if args.stage == 'flow':
        show_flow(args)
        return
    stages = [args.stage] if args.stage else list(DEFAULT_STAGES)
    for stage in stages:
        if args.fresh:
            clear(stage)
        for step in stage_commands(stage, args):
            run(step['run'], args.quiet)


if __name__ == '__main__':
    main()
