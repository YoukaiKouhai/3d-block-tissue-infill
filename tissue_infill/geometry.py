"""STL boundary adapter and verified manifold geometry."""

import warnings
from dataclasses import replace
from math import ceil, sqrt
from pathlib import Path

import manifold3d as md
import numpy as np
import trimesh

from .packing import Config, Packing, pack


def prepare(c: Config) -> tuple[Packing, trimesh.Trimesh | None]:
    if not c.boundary:
        return pack(c), None
    outer = trimesh.load_mesh(Path(c.boundary), process=True)
    if not outer.is_watertight:
        raise ValueError("Boundary STL is not watertight")
    if not outer.is_volume:
        raise ValueError(
            "Boundary must have consistent outward winding and positive volume"
        )
    outer.apply_translation(-outer.bounds[0])
    c = replace(c, **dict(zip(("box_x", "box_y", "box_z"), map(float, outer.extents))))

    def inside(x: float, y: float, z: float, clearance: float) -> bool:
        return outer.nearest.signed_distance([[x, y, z]])[0] >= clearance

    return pack(c, inside=inside, volume=float(outer.volume)), outer


def build_mesh(p: Packing, outer: trimesh.Trimesh | None = None) -> trimesh.Trimesh:
    """Boolean disjoint cavities and verify volume against analytical spheres."""
    c = p.config
    if c.mode == "stones_solid":
        from .solid_mesh import build

        return build(p)
    if c.boundary and outer is None:
        raise ValueError("Missing boundary mesh")
    base = (
        md.Manifold.cube(c.dims)
        if outer is None
        else md.Manifold(
            md.Mesh64(
                np.asarray(outer.vertices), np.asarray(outer.faces, dtype=np.uint64)
            )
        )
    )
    if base.status() != md.Error.NoError:
        raise ValueError(f"Invalid manifold boundary: {base.status()}")
    expected = p.stats["expected_material_fraction"]
    for quality in (1, 2, 3):
        # Segment count divisible by four; unit octahedron subdivision costs n*n/2 faces.
        segments = {
            r: 4 * ceil(max(12, 10 * sqrt(r)) * quality / 4) for *_, r in p.spheres
        }
        estimate = sum(segments[r] ** 2 // 2 for *_, r in p.spheres) + base.num_tri()
        if estimate * 50 > 50_000_000:
            warnings.warn(
                f"Estimated binary STL {estimate * 50 / 1e6:.0f} MB", stacklevel=2
            )
        units = {r: md.Manifold.sphere(r, n) for r, n in segments.items()}
        balls = [units[r].translate((x, y, z)) for x, y, z, r in p.spheres]
        op = md.OpType
        shape = md.Manifold.batch_boolean([base, *balls], op.Subtract)
        if shape.status() != md.Error.NoError:
            raise ValueError(f"Boolean failed: {shape.status()}")
        actual = shape.volume() / p.stats["boundary_volume_mm3"]
        if abs(actual - expected) <= 0.02 * expected:
            break
    else:
        raise ValueError("Mesh misses 2% relative material-volume tolerance")
    raw = shape.to_mesh64()
    mesh = trimesh.Trimesh(
        vertices=raw.vert_properties[:, :3], faces=raw.tri_verts, process=False
    )
    actual = float(mesh.volume / p.stats["boundary_volume_mm3"])
    if (
        not mesh.is_watertight
        or not mesh.is_winding_consistent
        or abs(actual - expected) > 0.02 * expected
    ):
        raise ValueError(
            "Mesh failed independent watertightness, winding or volume verification"
        )
    p.stats.update(
        actual_material_fraction=actual,
        material_volume_mm3=float(mesh.volume),
        triangles=len(mesh.faces),
        watertight=True,
    )
    return mesh
