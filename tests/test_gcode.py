from dataclasses import replace
from math import dist, pi

import pytest
from shapely.geometry import LineString

from tissue_infill.gcode import Toolpath, generate, paths, sections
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
    "change", [dict(printer="h2d"), dict(printer="x1c"), dict(mode="stones_solid")]
)
def test_restrict(change, tmp_path):
    p = pack(Config(mode="stones_void", max_spheres=1))
    p.config = replace(p.config, **change)
    with pytest.raises(ValueError):
        generate(p, tmp_path, Toolpath())
    assert not list(tmp_path.glob("*.gcode"))
