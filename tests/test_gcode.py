from dataclasses import replace
from math import dist, pi

import manifold3d as md

import pytest
from shapely.geometry import LineString, Point

from tissue_infill.gcode import Toolpath, generate, paths, sections, solid_section
from tissue_infill.packing import Config, pack


def test_slice(tmp_path):
    c = Config(
        mode="stones_void", box_x=10, box_y=11, box_z=5.35, r_max=1, max_spheres=1
    )
    p = pack(c)
    x, y, z, r = p.spheres[0]
    region = sections(p, z)
    assert region.area == pytest.approx(110 - pi * r * r, rel=0.001)
    for vertical in (True, False):
        lines = list(paths(region, 0.4, vertical))
        assert sum(path[0] == path[-1] for path in lines) == 2
        assert all(region.covers(LineString(path)) for path in lines)
    t = Toolpath()
    f = generate(p, tmp_path, t)
    code = f.read_text().splitlines()
    assert "M83" in code and "G28" in code and "M104 S0" in code
    pos = None
    top = 0.0
    for line in code:
        words = line.split()
        if not words or words[0] not in ("G0", "G1"):
            continue
        v = {w[0]: float(w[1:]) for w in words[1:]}
        if "Z" in v:
            h = v["Z"] - top
            top = v["Z"]
        if "X" in v:
            xy = v["X"], v["Y"]
            assert all(0 <= n <= 220 for n in xy)
            if "E" in v:
                assert v["E"] == pytest.approx(
                    dist(pos, xy) * h * 0.4 / (pi * 0.875**2), abs=2e-5
                )
            pos = xy
    assert top == pytest.approx(c.box_z)


@pytest.mark.parametrize(
    "change", [dict(printer="h2d"), dict(printer="x1c"), dict(boundary="custom.stl")]
)
def test_restrict(change, tmp_path):
    p = pack(Config(mode="stones_void", max_spheres=1))
    p.config = replace(p.config, **change)
    with pytest.raises(ValueError):
        generate(p, tmp_path, Toolpath())
    assert not list(tmp_path.glob("*.gcode"))


def test_section_preserves_nested_material_island():
    frame = md.Manifold.cube((20, 20, 5)) - md.Manifold.cube((18, 18, 5)).translate((1, 1, 0))
    island = md.Manifold.cube((2, 2, 5)).translate((9, 9, 0))
    region = solid_section(frame + island, 2.5)
    assert region.area == pytest.approx(80)
    assert region.contains(Point(10, 10))
    assert not region.contains(Point(5, 5))
    assert solid_section(frame, 6).is_empty


def test_python_solid_gcode_extrudes_inside_stones_and_leaves_air(tmp_path):
    c = Config(engine="python", box_x=16, box_y=16, box_z=10, r_max=3,
               seed=42, max_spheres=1, shape_noise=0.08)
    p = pack(c)
    assert len(p.spheres) == 1
    cx, cy, cz, radius = p.spheres[0]
    t = Toolpath()
    dest = generate(p, tmp_path, t)
    z = last_z = filament = 0.0
    stone_moves = floor_moves = 0
    xy = None
    for line in dest.read_text().splitlines():
        words = line.split()
        if not words or words[0] not in ("G0", "G1"):
            continue
        v = {word[0]: float(word[1:]) for word in words[1:]}
        if "Z" in v:
            last_z, z = z, v["Z"]
        if "X" not in v:
            continue
        pos = (v["X"] - (220 - c.box_x) / 2, v["Y"] - (220 - c.box_y) / 2)
        if "E" in v:
            filament += v["E"]
            x, y = ((a + b) / 2 for a, b in zip(xy, pos))
            height = (z + last_z) / 2
            if min(x, c.box_x - x, y, c.box_y - y) > c.wall_side_mm + 1e-5:
                if height < c.wall_floor_mm:
                    floor_moves += 1
                else:
                    # Outside the wall frame, every deposition lies within
                    # the maximum noisy radius of this single known stone.
                    assert dist((x, y, height), (cx, cy, cz)) <= radius * (1 + c.shape_noise) + 1e-5
                    stone_moves += 1
        xy = pos
    assert stone_moves and floor_moves
    assert z == pytest.approx(c.box_z)
    assert filament * pi * 0.875**2 == pytest.approx(p.stats["material_volume_mm3"], rel=.15)
