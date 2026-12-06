#!/usr/bin/env python3
"""Create editable OpenSCAD and STL size gauges in millimetres."""

import argparse
from math import cos, sin, tau
from pathlib import Path
import struct


def ring(radius, height, segments):
    return [(radius * cos(tau * index / segments), radius * sin(tau * index / segments), height)
            for index in range(segments)]


def make_mesh(diameter, height, chamfer, segments):
    radius = diameter / 2
    profile = [(radius - chamfer, 0), (radius, chamfer),
               (radius, height - chamfer), (radius - chamfer, height)]
    rings = [ring(r, z, segments) for r, z in profile]
    for index in range(segments):
        following = (index + 1) % segments
        yield (0, 0, 0), rings[0][following], rings[0][index]
        for lower, upper in zip(rings, rings[1:]):
            yield lower[index], lower[following], upper[following]
            yield lower[index], upper[following], upper[index]
        yield (0, 0, height), rings[-1][index], rings[-1][following]


def write_models(output, diameter, height, chamfer, segments):
    name = f"SportTag_Core_{diameter:g}x{height:g}"
    output.mkdir(parents=True, exist_ok=True)
    (output / f"{name}.scad").write_text(f'''// SportTag size gauge. Units are mm. For static fit checks.
diameter = {diameter:g};
height = {height:g};
chamfer = {chamfer:g};
$fn = {segments};

radius = diameter / 2;
assert(chamfer > 0 && 2 * chamfer < min(height, diameter));
rotate_extrude()
    polygon([[0, 0], [radius - chamfer, 0], [radius, chamfer],
             [radius, height - chamfer], [radius - chamfer, height], [0, height]]);
''', encoding="utf-8")
    with (output / f"{name}.stl").open("wb") as model:
        model.write(b"SportTag Core static size gauge. Units: mm".ljust(80, b"\0"))
        model.write(struct.pack("<I", 8 * segments))
        for triangle in make_mesh(diameter, height, chamfer, segments):
            a, b, c = triangle
            u = tuple(b[i] - a[i] for i in range(3))
            v = tuple(c[i] - a[i] for i in range(3))
            normal = tuple(u[(i + 1) % 3] * v[(i + 2) % 3] - u[(i + 2) % 3] * v[(i + 1) % 3]
                           for i in range(3))
            length = sum(component ** 2 for component in normal) ** 0.5
            vertices = [coordinate for point in triangle for coordinate in point]
            model.write(struct.pack("<12fH", *(n / length for n in normal), *vertices, 0))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("diameter", type=float)
    parser.add_argument("height", type=float)
    parser.add_argument("--chamfer", type=float, default=0.8)
    parser.add_argument("--output", type=Path, default=Path(__file__).parent)
    args = parser.parse_args()
    if not 0 < 2 * args.chamfer < min(args.height, args.diameter):
        parser.error("chamfer must be positive and less than half of the height and diameter")
    write_models(args.output, args.diameter, args.height, args.chamfer, segments=96)


if __name__ == "__main__":
    main()
