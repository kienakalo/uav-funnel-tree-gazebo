#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026, Đỗ Lê Chí Kiên and Nguyễn Trương Đăng Quang
# Main libraries: NumPy; Python standard library (argparse, sys, pathlib);
# local modules (mesh_off).
"""Crop a triangle mesh to a small XY window.

Input:  data/processed/meshes/city.glb2off.off   (or another OFF mesh)
Output: data/processed/meshes/city.crop.off

A triangle is kept when its centroid falls inside the window. Vertices that no
kept triangle uses are dropped. The window can be given as
``--bounds xmin xmax ymin ymax`` or as ``--center x y --size width height``.
"""
import argparse
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'lib'))
from mesh_off import read_off, write_off

DEFAULT_INPUT = ROOT / 'data/processed/meshes/city.glb2off.off'
DEFAULT_OUTPUT = ROOT / 'data/processed/meshes/city.crop.off'


def relative(path):
    path = Path(path).resolve()
    return path.relative_to(ROOT) if path.is_relative_to(ROOT) else path


def make_manifold(faces):
    """Drop faces on edges with more than two incidents, until none remain."""
    faces = [tuple(int(vertex) for vertex in face) for face in faces]
    while True:
        edge_faces = {}
        for index, face in enumerate(faces):
            for a, b in ((face[0], face[1]), (face[1], face[2]),
                         (face[2], face[0])):
                edge_faces.setdefault(tuple(sorted((a, b))), []).append(index)
        bad = {index for indices in edge_faces.values() if len(indices) > 2
               for index in indices}
        if not bad:
            return np.array(faces, dtype=np.int64).reshape(-1, 3)
        faces = [face for index, face in enumerate(faces) if index not in bad]


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('mesh', nargs='?', type=Path, default=DEFAULT_INPUT)
    parser.add_argument('--output', type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument('--bounds', nargs=4, type=float,
                        metavar=('XMIN', 'XMAX', 'YMIN', 'YMAX'),
                        help='Crop window in metres')
    parser.add_argument('--center', nargs=2, type=float, default=(0., 0.),
                        metavar=('X', 'Y'), help='Window centre (default: 0 0)')
    parser.add_argument('--size', nargs=2, type=float, default=(15., 15.),
                        metavar=('W', 'H'), help='Window size (default: 15 15)')
    parser.add_argument('--centroid', action='store_true',
                        help='Keep a triangle when its centroid is inside; '
                             'default keeps only triangles fully inside')
    parser.add_argument('--force', action='store_true')
    args = parser.parse_args()

    if args.bounds:
        xmin, xmax, ymin, ymax = args.bounds
    else:
        width, height = args.size
        if width <= 0 or height <= 0:
            parser.error('--size must be positive')
        xmin, xmax = args.center[0] - width / 2, args.center[0] + width / 2
        ymin, ymax = args.center[1] - height / 2, args.center[1] + height / 2
    if xmin >= xmax or ymin >= ymax:
        parser.error('empty crop window')

    mesh = args.mesh.resolve()
    if not mesh.is_file():
        raise SystemExit(f'crop_mesh: missing mesh {mesh}')
    if args.output.exists() and not args.force:
        raise SystemExit(f'crop_mesh: {relative(args.output)} exists; use --force')
    points, faces = read_off(mesh)
    triangles = points[faces]
    if args.centroid:
        centroid = triangles.mean(axis=1)
        keep = ((centroid[:, 0] >= xmin) & (centroid[:, 0] <= xmax) &
                (centroid[:, 1] >= ymin) & (centroid[:, 1] <= ymax))
    else:
        keep = ((triangles[:, :, 0].min(axis=1) >= xmin) &
                (triangles[:, :, 0].max(axis=1) <= xmax) &
                (triangles[:, :, 1].min(axis=1) >= ymin) &
                (triangles[:, :, 1].max(axis=1) <= ymax))
    if not keep.any():
        raise SystemExit('crop_mesh: no triangle inside the window')
    faces = faces[keep]
    used, inverse = np.unique(faces, return_inverse=True)
    cropped = points[used]
    faces = inverse.reshape(faces.shape)
    # glTF primitives repeat vertices at seams; weld exact duplicates so the
    # Mesh constructor (and the C++ TriangleMesh) accepts the crop.
    cropped, inverse = np.unique(cropped, axis=0, return_inverse=True)
    faces = inverse[faces]
    valid = ((faces[:, 0] != faces[:, 1]) & (faces[:, 1] != faces[:, 2]) &
             (faces[:, 2] != faces[:, 0]))
    faces = faces[valid]
    _, unique = np.unique(np.sort(faces, axis=1), axis=0, return_index=True)
    faces = faces[unique]
    faces = make_manifold(faces)
    used, inverse = np.unique(faces, return_inverse=True)
    cropped = cropped[used]
    faces = inverse.reshape(faces.shape)
    if not len(faces):
        raise SystemExit('crop_mesh: no non-degenerate triangle inside the window')
    args.output.parent.mkdir(parents=True, exist_ok=True)
    write_off(args.output, cropped, faces)
    print(f'Window: x [{xmin:g}, {xmax:g}]  y [{ymin:g}, {ymax:g}]')
    print(f'Input:  {relative(mesh)} — {len(points)} vertices, '
          f'{int(keep.size)} triangles')
    print(f'Output: {relative(args.output)} — {len(cropped)} vertices, '
          f'{len(faces)} triangles')
    print(f'Save at: {args.output}')


if __name__ == '__main__':
    main()
