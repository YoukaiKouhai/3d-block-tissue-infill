"""Native API and independent geometry checks."""

import json
from dataclasses import replace
from pathlib import Path
from math import dist
from itertools import combinations

import numpy as np
import pytest
from tissue_infill import _core
from tissue_infill.native import pack
from tissue_infill.packing import Config
from tissue_infill.growth import graph, lens, volume


def test_pcg_vectors():
    for seed, expected in json.loads(
        (Path(__file__).parent / "fixtures" / "pcg32.json").read_text()
    ).items():
        assert _core.pcg_vector(int(seed)).tolist() == expected


def test_complete_stone_hashes():
    from benchmarks.parity import FIXTURES, digest

    for case in json.loads(FIXTURES.read_text()):
        assert digest(pack(case["config"])) == case["sha256"]


def test_native_arrays():
    c = Config(box_x=20, box_y=20, box_z=20, r_max=3, max_stones=25)
    d = pack(c)
    s = d["spheres"]
    assert len(s) > 1 and np.shares_memory(s, d["x"])
    assert np.array_equal(s, pack(c)["spheres"])
    assert not np.array_equal(s, pack(replace(c, seed=3))["spheres"])
    assert _core.lens(3, 1, 2) == pytest.approx(volume(1)) and _core.lens(3, 1, 4) == 0
    assert _core.separation(1, 1, 0.2) == pytest.approx(1.22, abs=0.005)
    anchored, missing, components, support, fs, ns, loss = graph(c, s)
    assert (
        not missing and components == 1 and np.array_equal(anchored, d["anchored_flag"])
    )
    assert sum(
        anchored[i] for i in range(len(s)) if s[i, 3] >= 0.5 * c.r_max
    ) >= c.anchor_fraction * sum(s[:, 3] >= 0.5 * c.r_max)
    assert d["stats"]["supported_percent"] == pytest.approx(100 * len(support) / len(s))
    for a, b in combinations(s, 2):
        f = lens(a[3], b[3], dist(a[:3], b[:3])) / volume(min(a[3], b[3]))
        assert f <= c.overlap_max + 1e-10
        if f:
            assert f >= c.overlap_min - 1e-10


@pytest.mark.parametrize(
    "params,reason",
    [
        ({"target_solid_fraction": 0.01}, "estimated_target"),
        ({"max_stones": 1}, "max_stones"),
        ({"time_budget_s": 1e-12}, "time_budget_s"),
        ({"max_triangles_estimate": 24}, "max_triangles_estimate"),
        ({"target_solid_fraction": 1, "saturation_gain": 1}, "saturation_gain"),
        ({"target_solid_fraction": 1, "r_min": 3}, "all_classes_finished"),
        ({"neck_min": 50}, "no_printable_radius"),
    ],
)
def test_stops(params, reason):
    s = pack(Config(box_x=20, box_y=20, box_z=20, r_max=3, **params))["stats"]
    assert s["stopping_reason"] == reason and s["target_reached"] is None


def test_engine_aggregate_agreement():
    from tissue_infill.packing import pack as compatibility_pack

    c = Config(box_x=30, box_y=30, box_z=30, r_max=4)
    a = pack(c)["stats"]
    b = compatibility_pack(replace(c, engine="python")).stats
    assert a["graph_components"] == b["graph_components"] == 1
    assert abs(a["expected_material_fraction"] - b["expected_material_fraction"]) < 0.02
    assert abs(a["mean_overlap_fraction"] - b["mean_overlap_fraction"]) < 0.06


def test_pore_access_and_budget():
    c = Config(
        box_x=30,
        box_y=30,
        box_z=30,
        r_min=0.2,
        r_max=4,
        target_solid_fraction=0.01,
        pore_check=1,
        pore_memory_mib=1,
    )
    s = pack(c)["stats"]
    assert s["top_connected_pore_fraction"] == 1
    assert s["pore_grid_voxels"] * 5 <= 1024**2 and s["pore_voxel_pitch_mm"] > 0.1
    assert s["minimum_connectable_radius_mm"] > c.r_min
    closed = pack(replace(c, wall_top_mm=1))["stats"]
    assert closed["top_connected_pore_fraction"] == 0
    assert any("90%" in w for w in closed["warnings"])
    assert "pore_voxels" not in pack(replace(c, pore_check=0))["stats"]
