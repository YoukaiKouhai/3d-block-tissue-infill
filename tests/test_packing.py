from dataclasses import replace
from itertools import combinations
from math import dist

import numpy as np
import pytest

from tissue_infill.export import save_packing
from tissue_infill.packing import Config, pack
from tissue_infill.prng import Mulberry32

VECTORS = {
    0: [
        1144304738,
        1416247,
        958946056,
        627933444,
        2007157716,
        2340967985,
        2642484575,
        2787370982,
        1958536065,
        2496316458,
    ],
    1: [
        2693262067,
        11749833,
        2265367787,
        4213581821,
        4159151403,
        1207330352,
        2632122864,
        3095568220,
        1828783984,
        4272732017,
    ],
    4294967295: [
        3850105811,
        813802916,
        3073704848,
        4054706436,
        3630262831,
        2315588663,
        2922715533,
        2042566601,
        583504547,
        4245337221,
    ],
}


@pytest.mark.parametrize("seed", VECTORS)
def test_vectors(seed):
    rng = Mulberry32(seed)
    assert [rng.uint32() for _ in range(10)] == VECTORS[seed]


def test_packing(tmp_path):
    c = Config(mode="stones_void", box_x=18, box_y=20, box_z=22, r_max=3, failures=20)
    p = pack(c)
    assert p == pack(c) and p.spheres != pack(replace(c, seed=2)).spheres
    for x, y, z, r in p.spheres:
        assert all(
            r + c.wall - 1e-12 <= v <= d - r - c.wall + 1e-12
            for v, d in zip((x, y, z), c.dims)
        )
    for a, b in combinations(p.spheres, 2):
        assert dist(a[:3], b[:3]) >= a[3] + b[3] + c.wall - 1e-12
    assert not p.stats["target_reached"] and p.stats["warnings"]
    assert pack(replace(c, target_fraction=0.001)).stats["target_reached"]
    save_packing(p, tmp_path)
    with np.load(tmp_path / "spheres.npz") as data:
        assert np.array_equal(data["spheres"], p.spheres) and data["seed"] == c.seed


@pytest.mark.parametrize(
    "change", [dict(seed=-1), dict(box_x=221), dict(wall=0.3), dict(r_min=0.1)]
)
def test_invalid(change):
    with pytest.raises(ValueError):
        pack(Config(mode="stones_void", **change))


def test_budgets_and_empty_box():
    p = pack(Config(mode="stones_void", max_spheres=1))
    assert len(p.spheres) == 1 and any("budget" in w for w in p.stats["warnings"])
    empty = pack(Config(mode="stones_void", box_z=1))
    assert not empty.spheres and empty.stats["expected_material_fraction"] == 1
