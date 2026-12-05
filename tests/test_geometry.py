import numpy as np
import pytest
import trimesh

from tissue_infill.export import export_mesh
from tissue_infill.geometry import build_mesh, prepare
from tissue_infill.packing import Config


@pytest.mark.parametrize("mode", ["stones_void", "stones_solid"])
def test_roundtrip(mode, tmp_path):
    c = Config(box_x=14, box_y=14, box_z=18, r_max=2, mode=mode, max_spheres=12)
    p, b = prepare(c)
    m = build_mesh(p, b)
    export_mesh(m, p, tmp_path)
    for ext in ("stl", "3mf"):
        loaded = trimesh.load_mesh(next(tmp_path.glob("*." + ext)))
        assert loaded.is_watertight and loaded.volume == pytest.approx(
            m.volume, rel=1e-5
        )
    if mode == "stones_solid":
        assert p.stats["mesh_components"] == 1
    assert (
        abs(
            p.stats["actual_material_fraction"] / p.stats["expected_material_fraction"]
            - 1
        )
        < 0.02
    )


def test_custom_boundary(tmp_path):
    path = tmp_path / "shape.stl"
    outer = trimesh.creation.icosphere(radius=9)
    outer.apply_translation([3, 9, -33])
    outer.export(path)
    p, b = prepare(
        Config(
            mode="stones_void", boundary=str(path), r_max=2, failures=8, max_spheres=10
        )
    )
    assert p.spheres
    arr = np.array(p.spheres)
    assert np.all(
        b.nearest.signed_distance(arr[:, :3]) >= arr[:, 3] + p.config.wall - 1e-9
    )
    assert build_mesh(p, b).is_watertight
    outer.update_faces(np.arange(len(outer.faces) - 1))
    outer.export(path)
    with pytest.raises(ValueError, match="not watertight"):
        prepare(p.config)
