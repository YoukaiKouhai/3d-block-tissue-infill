from dataclasses import replace
from hashlib import sha256
from itertools import combinations
from math import dist, sqrt
import struct
import numpy as np
import pytest
from tissue_infill.growth import (
    cap,
    cap_height,
    distance_for,
    lens,
    neck,
    volume,
    planes,
)
from tissue_infill.packing import Config, pack
from tissue_infill.geometry import build_mesh
from tissue_infill.viewer import Viewer


def test_void_saved_seed():
    c = Config(mode="stones_void", box_x=18, box_y=20, box_z=22, r_max=3, failures=20)
    raw = b"".join(struct.pack("<4d", *s) for s in pack(c).spheres)
    assert (
        sha256(raw).hexdigest()
        == "382f5915c55ead0247da901c4119f4dfc68209d43f54b1857457291ea922ef53"
    )


def test_contact_math():
    for R, r in [(3, 1), (1, 1)]:
        assert lens(R, r, R + r) == 0 and lens(R, r, R - r) == volume(r)
        d = distance_for(R, r, 0.2)
        assert lens(R, r, d) / volume(r) == pytest.approx(0.2)
    assert d == pytest.approx(1.22, abs=0.005)
    assert neck(1, 1, d) == pytest.approx(1.58, abs=0.01)
    assert cap(3, cap_height(3, 0.08)) / volume(3) == pytest.approx(0.08)


def test_growth_and_mesh():
    c = Config(
        engine="python",
        box_x=22,
        box_y=21,
        box_z=19,
        r_max=3,
        candidates=12,
        failures=12,
        max_spheres=65,
    )
    p = pack(c)
    assert p == pack(c) and p.spheres != pack(replace(c, seed=99)).spheres
    a = n = 0
    for i, s in enumerate(p.spheres):
        r = s[3]
        anchor = False
        for axis, sign, pos in planes(c):
            h = max(0, r - sign * (s[axis] - pos))
            assert cap(r, h) / volume(r) <= c.overlap_max + 1e-9
            anchor |= 2 * sqrt(max(0, h * (2 * r - h))) >= c.neck_min - 1e-8
        assert anchor == p.anchored[i]
        if r >= c.large_stone_threshold * c.r_max:
            a += anchor
            n += 1
            assert a >= c.anchor_fraction * n - 1e-12
        j = p.parents[i]
        if j < 0:
            assert anchor
        else:
            assert (
                j < i
                and neck(r, p.spheres[j][3], dist(s[:3], p.spheres[j][:3]))
                >= c.neck_min - 1e-8
            )
    for s, t in combinations(p.spheres, 2):
        assert (
            lens(s[3], t[3], dist(s[:3], t[:3])) / volume(min(s[3], t[3]))
            <= c.overlap_max + 1e-9
        )
    assert (
        p.stats["graph_components"] == 1
        and not p.stats["unreachable_ids_before_removal"]
    )
    m = build_mesh(p)
    assert (
        m.is_watertight
        and p.stats["mesh_components"] == 1
        and abs(p.stats["volume_relative_error"]) < 0.03
    )
    assert p.stats["target_reached"] == (
        p.stats["solid_fraction"] >= c.target_solid_fraction
    )


def test_solid_viewer():
    p = pack(Config(box_x=16, box_y=16, box_z=15, r_max=2, max_spheres=5))
    viewer = Viewer(p, build_mesh(p), off_screen=True)
    try:
        viewer.cut(round(p.spheres[0][2] / 0.2))
        viewer.toggle("hide_walls", True)
        viewer.toggle("highlight", True)
        assert viewer.plot.screenshot(return_img=True).std() > 5
        viewer.stage("seed", 42)
        viewer.regenerate()
        assert viewer.packing.config.seed == 42
    finally:
        viewer.plot.close()


def test_default_volume_and_permeability():
    from io import BytesIO
    import trimesh
    p = pack(Config())
    mesh = build_mesh(p)
    stl = trimesh.load_mesh(BytesIO(mesh.export(file_type="stl")), file_type="stl")
    assert stl.is_watertight and stl.volume == pytest.approx(mesh.volume, rel=1e-5)
    s = p.stats
    assert s["mesh_components"] == 1 and mesh.is_watertight
    assert abs(s["volume_relative_error"]) < 0.03
    assert s["porosity"] == pytest.approx(1 - mesh.volume / 101.6**3)
    assert s["rough_kozeny_carman_mm2"] == pytest.approx(
        s["volume_weighted_diameter_mm"] ** 2
        * s["porosity"] ** 3
        / (180 * s["solid_fraction"] ** 2)
    )


def test_unreachable_neck():
    p = pack(Config(engine="python",r_min=0.75, r_max=0.75, neck_min=4, failures=2))
    assert not p.spheres and p.stats["class_log"][0]["stop"] == "consecutive failures"
    build_mesh(p)
    assert not p.stats["target_reached"] and p.stats["mesh_components"] == 1
