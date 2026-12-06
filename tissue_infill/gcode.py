"""Experimental Cartesian Marlin slicer for rectangular Ender blocks."""

from collections.abc import Iterator
from dataclasses import dataclass
from math import ceil, dist, isfinite, pi, sqrt
from pathlib import Path
from tempfile import NamedTemporaryFile

import manifold3d as md
import numpy as np
from shapely import affinity, build_area
from shapely.geometry import LinearRing, LineString, MultiLineString, Point, Polygon, box
from shapely.geometry.base import BaseGeometry
from shapely.ops import unary_union

from .export import basename
from .packing import BEDS, NOZZLE, Packing

TEMPLATES = Path(__file__).resolve().parent.parent / "templates"
if not TEMPLATES.is_dir():
    TEMPLATES = Path(__file__).resolve().parent / "templates"


@dataclass(frozen=True)
class Toolpath:
    line_width: float = 0.4
    speed: float = 20.0
    first_speed: float = 12.0
    first_height: float = 0.2
    retract: float = 0.6
    retract_speed: float = 20.0
    travel_speed: float = 80.0
    start: Path = TEMPLATES / "start.gcode"
    end: Path = TEMPLATES / "end.gcode"


def sections(p: Packing, z: float) -> Polygon:
    """Sample the nominal sphere cross-sections at a layer midpoint."""
    holes = [
        Point(x, y).buffer(sqrt((r - abs(z - h)) * (r + abs(z - h))), quad_segs=32)
        for x, y, h, r in p.spheres
        if abs(z - h) < r
    ]
    return box(0, 0, p.config.box_x, p.config.box_y).difference(unary_union(holes))


def solid_body(p: Packing) -> md.Manifold:
    """Use the same verified, noise-repaired mesh as the desktop STL export."""
    from .solid_mesh import build

    mesh = build(p)
    body = md.Manifold(md.Mesh64(
        np.ascontiguousarray(mesh.vertices, dtype=np.float64),
        np.ascontiguousarray(mesh.faces, dtype=np.uint64),
    ))
    if body.status() != md.Error.NoError:
        raise ValueError(f"Cannot slice the verified solid mesh: {body.status()}")
    return body


def solid_section(body: md.Manifold, z: float) -> BaseGeometry:
    """Assemble closed contours, preserving holes and islands inside pores."""
    rings = [LinearRing(points) for points in body.slice(z).to_polygons()]
    return build_area(MultiLineString(rings))


def parts(geom: BaseGeometry, kind: str) -> Iterator[BaseGeometry]:
    if geom.is_empty:
        return
    if geom.geom_type == kind:
        yield geom
    elif hasattr(geom, "geoms"):
        for child in geom.geoms:
            yield from parts(child, kind)


def paths(region: BaseGeometry, width: float, vertical: bool) -> Iterator[list]:
    """Offset perimeter centerlines; alternate raster axis and direction."""
    if vertical:
        region = affinity.affine_transform(region, [0, 1, 1, 0, 0, 0])

    def coords(line: LineString) -> list:
        return [(y, x) if vertical else (x, y) for x, y in line.coords]

    center = region.buffer(-width / 2, join_style="mitre")
    for poly in parts(center, "Polygon"):
        for ring in (poly.exterior, *poly.interiors):
            yield coords(ring)
    fill = region.buffer(-width, join_style="mitre")
    if fill.is_empty:
        return
    xmin, ymin, xmax, ymax = fill.bounds
    rows = max(1, ceil((ymax - ymin) / width))
    for i in range(rows):
        y = ymin + (i + 0.5) * (ymax - ymin) / rows
        segments = list(
            parts(fill.intersection(LineString([(xmin, y), (xmax, y)])), "LineString")
        )
        for line in segments[:: (-1 if i % 2 else 1)]:
            yield coords(line)[:: (-1 if i % 2 else 1)]


def generate(p: Packing, out: Path, t: Toolpath) -> Path:
    c = p.config
    c.validate()
    if c.printer != "ender3v3se" or c.boundary:
        raise ValueError("Direct G-code requires an Ender 3 V3 SE and a rectangular box")
    values = [
        t.line_width,
        t.speed,
        t.first_speed,
        t.first_height,
        t.retract_speed,
        t.travel_speed,
    ]
    if (
        not all(isfinite(v) and v > 0 for v in values)
        or not isfinite(t.retract)
        or t.retract < 0
    ):
        raise ValueError("Invalid speed, width, first layer or retraction")
    max_width = c.wall_side_mm if c.mode == "stones_solid" else c.wall
    if (
        not NOZZLE <= t.line_width <= max_width
        or t.first_height > 0.32
        or t.line_width >= min(c.dims[:2])
    ):
        raise ValueError(
            "Line width must fit nozzle, wall and footprint; first layer <= 0.32 mm"
        )
    first = min(t.first_height, c.box_z)
    remaining = c.box_z - first
    count = max(0, ceil(round(remaining / c.layer_height, 10)))
    step = remaining / count if count else 0.0
    start, end = t.start.read_text(), t.end.read_text()
    dx, dy = ((b - d) / 2 for b, d in zip(BEDS[c.printer][:2], c.dims[:2]))
    area = pi * (1.75 / 2) ** 2
    body = solid_body(p) if c.mode == "stones_solid" else None
    out.mkdir(parents=True, exist_ok=True)
    dest = out / (basename(p) + ".gcode")
    tmp = NamedTemporaryFile("w", dir=out, delete=False, encoding="ascii", newline="\n")
    try:
        with tmp as f:
            f.write(start.rstrip() + "\nG21\nG90\nM83\n")
            last = None
            for i in range(count + 1):
                thickness = first if i == 0 else step
                z = first + i * step
                feed = 60 * (t.first_speed if i == 0 else t.speed)
                f.write(f"; layer {i + 1}\nG0 Z{z:.5f} F600\n")
                midpoint = z - thickness / 2
                region = solid_section(body, midpoint) if body is not None else sections(p, midpoint)
                for path in paths(region, t.line_width, bool(i % 2)):
                    jump = (
                        last is not None
                        and dist(last, path[0]) >= 2 * t.line_width
                        and t.retract > 0
                    )
                    if jump:
                        f.write(f"G1 E{-t.retract:.5f} F{60 * t.retract_speed:.1f}\n")
                    x, y = path[0]
                    f.write(
                        f"G0 X{x + dx:.5f} Y{y + dy:.5f} F{60 * t.travel_speed:.1f}\n"
                    )
                    if jump:
                        f.write(f"G1 E{t.retract:.5f} F{60 * t.retract_speed:.1f}\n")
                    for a, b in zip(path, path[1:]):
                        e = dist(a, b) * thickness * t.line_width / area
                        f.write(
                            f"G1 X{b[0] + dx:.5f} Y{b[1] + dy:.5f} E{e:.7f} F{feed:.1f}\n"
                        )
                    last = path[-1]
            f.write(end.rstrip() + "\n")
        Path(tmp.name).replace(dest)
    finally:
        Path(tmp.name).unlink(missing_ok=True)
    return dest
