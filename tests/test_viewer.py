import numpy as np
import pytest

from tissue_infill.geometry import build_mesh, prepare
from tissue_infill.packing import Config
from tissue_infill.viewer import Viewer, layers


def test_renderer():
    assert layers(101.6, 0.2) == 508 and layers(0.3, 0.1) == 3
    p, b = prepare(
        Config(mode="stones_void", box_x=10, box_y=10, box_z=10, r_max=2, max_spheres=1)
    )
    mesh = build_mesh(p, b)
    viewer = Viewer(p, mesh, off_screen=True)
    try:
        viewer.cut(round(p.spheres[0][2] / 0.2))
        cut = viewer.plot.actors["part"].mapper.dataset
        assert cut.n_open_edges == 0 and cut.bounds.z_max == pytest.approx(
            viewer.layer * 0.2
        )
        # Cap must have a hole through the sphere section.
        x, y, z, r = p.spheres[0]
        cells = cut.triangulate()
        pts = cells.points[cells.regular_faces]
        cap = pts[np.all(np.isclose(pts[:, :, 2], cut.bounds.z_max), axis=1)]
        area = (
            np.linalg.norm(
                np.cross(cap[:, 1] - cap[:, 0], cap[:, 2] - cap[:, 0]), axis=1
            ).sum()
            / 2
        )
        assert 85 < area < 91
        viewer.stage("wall", 0.8)
        viewer.next_seed()
        assert viewer.packing.config.seed == 2 and viewer.packing.config.wall == 0.8
        img = viewer.plot.screenshot(return_img=True)
        assert img.std() > 5
    finally:
        viewer.plot.close()
