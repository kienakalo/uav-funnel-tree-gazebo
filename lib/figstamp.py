#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026, Đỗ Lê Chí Kiên and Nguyễn Trương Đăng Quang
# Main libraries: Matplotlib; Python stdlib (json, sys, datetime, pathlib).
"""Write the settings that produced a figure into the figure itself.

A run leaves many PNG files behind: fixtures, the navigation surface, the
routes and one tracking plot per goal. The same file name is reused when the
grid, the envelope or the flight speed changes, so a picture alone cannot say
which configuration it belongs to. This module puts that answer in two places,
both written by one call:

1. a footer drawn into the image, readable when the picture is pasted into a
   report;
2. PNG text metadata, readable by a script without any sidecar.

The footer can only show what the caller knows: a fixture has no grid or
clearance, and a route image has no flight speed until a world is built. Pass
what exists and leave the rest out; the stamp never states a default that was
not actually used.

Examples (inside a tool that already has a Matplotlib figure):
  from figstamp import save
  save(figure, output, parameters={'cell': 5.},
       labels={'cell': ('cell', 'm')}, script=__file__)
"""
import json
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOFTWARE = 'uav-funnel-tree-gazebo'
FOOTER_SIZE = 7
FOOTER_COLOUR = '#4d4d4d'
WRAP = 112


def relative(path):
    path = Path(path).resolve()
    return path.relative_to(ROOT) if path.is_relative_to(ROOT) else path


def now():
    """Local time with its offset, so two machines can be compared."""
    return datetime.now().astimezone().isoformat(timespec='seconds')


def value_text(value):
    if isinstance(value, bool):
        return 'Y' if value else 'N'
    if isinstance(value, float):
        return f'{value:.6g}'
    return str(value)


def pairs(values, labels):
    """'key value unit' for each entry, using the display name in labels."""
    items = []
    for key, value in (values or {}).items():
        if value is None:
            continue
        name, unit = labels.get(key, (key, ''))
        items.append(f'{name} {value_text(value)}{unit}'.rstrip())
    return items


def wrapped(items, width=WRAP):
    """Join items with ' · ', starting a new line before the width is passed."""
    lines, current = [], ''
    for item in items:
        piece = item if not current else f' · {item}'
        if current and len(current) + len(piece) > width:
            lines.append(current)
            current = item
        else:
            current += piece
    if current:
        lines.append(current)
    return lines


def footer_lines(parameters, facts, labels, generated):
    lines = wrapped(pairs(parameters, labels))
    lines += wrapped(pairs(facts, labels))
    if lines:
        lines[-1] = f'{lines[-1]} · {generated[:16].replace("T", " ")}'
    else:
        lines = [generated[:16].replace('T', ' ')]
    return lines


def draw_footer(figure, lines):
    """Put the lines under the axes; bbox_inches='tight' keeps them."""
    figure.text(0.004, -0.008, '\n'.join(lines), ha='left', va='top',
                fontsize=FOOTER_SIZE, family='monospace', color=FOOTER_COLOUR,
                linespacing=1.4)


def save(figure, output, parameters=None, facts=None,
         labels=None, script=None, subject=None, dpi=150):
    """Write one PNG with its footer and its PNG text metadata.

    Returns the image path. The caller closes the figure.
    """
    output = Path(output)
    generated = now()
    parameters = parameters or {}
    facts = facts or {}
    labels = labels or {}
    lines = footer_lines(parameters, facts, labels, generated)
    draw_footer(figure, lines)

    output.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(
        output, dpi=dpi, bbox_inches='tight', pad_inches=0.1,
        metadata={
            'Software': SOFTWARE,
            'Title': str(subject or output.name),
            'Description': ' · '.join(lines),
            'Parameters': json.dumps(parameters, sort_keys=True),
            'Generated': generated,
        })
    return output
