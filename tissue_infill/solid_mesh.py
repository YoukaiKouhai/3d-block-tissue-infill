"""Noisy icospheres, printable wall envelope, and measured union statistics."""

from functools import lru_cache
from itertools import product
import numpy as np
import manifold3d as md
import trimesh
from .packing import Packing, Config
from .prng import Mulberry32


@lru_cache(maxsize=3)
def unit(level: int):
    return trimesh.creation.icosphere(subdivisions=level)


def stone_shape(p: Packing, i: int, amplitude: float) -> md.Manifold:
    x, y, z, r = p.spheres[i]
    template = unit(3 if r >= 2 else 2)
    normals = np.asarray(template.vertices)
    points = normals
    if amplitude:
        # Trilinear interpolation on a seeded smoothstep lattice in local coordinates.
        rng = Mulberry32((p.config.seed ^ (0x9E3779B9 * (i + 1))) & 0xFFFFFFFF)
        lattice = np.array([2 * rng.random() - 1 for _ in range(216)]).reshape(6, 6, 6)
        q = normals * 1.8 + 2
        lower = q.astype(int)
        t = q - lower
        t = t * t * (3 - 2 * t)
        noise = np.zeros(len(points))
        for offset in product((0, 1), repeat=3):
            indices = (lower + offset).T
            noise += lattice[tuple(indices)] * np.where(offset, t, 1 - t).prod(axis=1)
        noise -= noise.mean()
        noise /= max(1.0, np.max(np.abs(noise)))
        points = normals * (1 + noise[:, None] * amplitude)
    return md.Manifold(
        md.Mesh64(
            np.ascontiguousarray(points * r + [x, y, z]),
            np.asarray(template.faces, dtype=np.uint64),
        )
    )


def walls(c: Config) -> md.Manifold:
    s = c.wall_side_mm
    interior = md.Manifold.cube(
        (c.box_x - 2 * s, c.box_y - 2 * s, c.box_z - c.wall_floor_mm - c.wall_top_mm)
    )
    return md.Manifold.cube(c.dims) - interior.translate((s, s, c.wall_floor_mm))


def as_trimesh(shape: md.Manifold) -> trimesh.Trimesh:
    if shape.status() != md.Error.NoError:
        raise ValueError(f"Boolean failed: {shape.status()}")
    raw = shape.to_mesh64()
    return trimesh.Trimesh(
        vertices=raw.vert_properties[:, :3].copy(),
        faces=raw.tri_verts.copy(),
        process=False,
    )


def union(shapes):
    return md.Manifold.batch_boolean(shapes, md.OpType.Add) if shapes else md.Manifold()


def weld_at_stl_precision(mesh: trimesh.Trimesh) -> trimesh.Trimesh:
    """Handle sub-ULP edges before verifying the topology shared by both exports."""
    vertices, indices = np.unique(
        np.asarray(mesh.vertices, dtype=np.float32), axis=0, return_inverse=True
    )
    if len(vertices) == len(mesh.vertices):
        return mesh
    faces = indices.reshape(-1)[mesh.faces]
    a, b, c = faces.T
    distinct = (a != b) & (b != c) & (c != a)
    return trimesh.Trimesh(vertices=vertices, faces=faces[distinct], process=False)


def build(p: Packing) -> trimesh.Trimesh:
    c = p.config
    s = p.stats
    warnings = s["warnings"]
    amplitudes = [c.shape_noise] * len(p.spheres)
    base = walls(c)
    outer = md.Manifold.cube(c.dims)
    retries = []
    for attempt in range(4):
        stones = [stone_shape(p, i, a) for i, a in enumerate(amplitudes)]
        fused = union([base, *stones]) ^ outer
        mesh = weld_at_stl_precision(as_trimesh(fused))
        if not mesh.is_watertight or not mesh.is_winding_consistent:
            raise ValueError("Solid union failed watertightness/winding verification")
        # A sealed internal pore has a separate negative-volume surface; it belongs to the same body.
        components = sum(bool(m.volume > 0) for m in mesh.split(only_watertight=False))
        if components == 1:
            break
        if attempt == 3:
            raise ValueError(
                f"Solid has {components} bodies after noise repairs {retries}"
            )
        broken = set()
        for i, j in enumerate(p.parents):
            other = stones[j] if j >= 0 else base
            if (stones[i] ^ other ^ outer).volume() <= 0:
                broken.add(i)
                if j >= 0:
                    broken.add(j)
        if not broken:
            raise ValueError("Disconnected union without a recoverable parent contact")
        for i in broken:
            amplitudes[i] *= 0.5
        retries.append(sorted(broken))
    actual = float(mesh.volume)
    fraction = actual / s["boundary_volume_mm3"]
    eps = 1 - fraction
    error = actual / s["estimated_solid_volume_mm3"] - 1
    s.update(
        solid_fraction=fraction,
        actual_material_fraction=fraction,
        porosity=eps,
        material_volume_mm3=actual,
        volume_cm3=actual / 1000,
        mesh_components=components,
        volume_difference_mm3=actual - s["estimated_solid_volume_mm3"],
        volume_relative_error=error,
        target_reached=fraction >= c.target_solid_fraction,
        watertight=True,
        triangles=len(mesh.faces),
        noise_repairs=retries,
        rough_kozeny_carman_mm2=s["volume_weighted_diameter_mm"] ** 2
        * eps**3
        / (180 * fraction**2),
        permeability_basis="Rough estimate derived for non-overlapping sphere packs.",
    )
    if not s["target_reached"]:
        warnings.append(
            f"Measured solid fraction {fraction:.4%} falls below target {c.target_solid_fraction:.4%}."
        )
    if abs(error) > 0.03:
        warnings.append(
            "Mesh volume differs from first-order estimate by more than 3%."
        )
    if len(mesh.faces) > 1_000_000:
        warnings.append("Large mesh: estimated binary STL exceeds 50 MB.")
    return mesh


def display_groups(p: Packing, hide_walls: bool, highlight: bool):
    """Partition the exact accepted geometry so independently capped colors do not overlap."""
    c = p.config
    outer = md.Manifold.cube(c.dims)
    repairs = p.stats["noise_repairs"]
    groups = [[], []]
    for i, anchored in enumerate(p.anchored):
        amp = c.shape_noise * 0.5 ** sum(i in ids for ids in repairs)
        groups[int(highlight and anchored)].append(stone_shape(p, i, amp))
    anchored = union(groups[1]) ^ outer
    normal = union(groups[0]) ^ outer
    if not hide_walls:
        normal = normal + walls(c)
    normal = normal - anchored
    return [
        (as_trimesh(shape), color)
        for shape, color in ((normal, "#f2bb84"), (anchored, "#50b7be"))
        if not shape.is_empty()
    ]
