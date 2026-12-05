"""Portable random sequential addition. No third-party imports."""

from collections.abc import Callable
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import numpy as np
from itertools import product
from math import floor, isfinite, pi, prod

from .prng import Mulberry32

Sphere = tuple[float, float, float, float]
BEDS = {"h2d": (325, 320, 325), "x1c": (256, 256, 256), "ender3v3se": (220, 220, 250)}
NOZZLE = 0.4


@dataclass(frozen=True)
class Config:
    box_x: float = 101.6
    box_y: float = 101.6
    box_z: float = 101.6
    seed: int = 1
    target_fraction: float = 0.75
    r_min: float = 0.75
    r_max: float = 12.0
    wall: float = 0.6
    layer_height: float = 0.2
    mode: str = "stones_solid"
    printer: str = "ender3v3se"
    failures: int = 64
    max_spheres: int = -1  # legacy explicit limit; -1 selects the engine default
    boundary: str = ""
    target_solid_fraction: float = 0.75
    class_ratio: float = 0.8
    overlap_min: float = 0.03
    overlap_max: float = 0.20
    overlap_mode: float = 0.08
    neck_min: float = 1.0
    radius_noise: float = 0.10
    shape_noise: float = 0.08
    anchor_fraction: float = 0.30
    large_stone_threshold: float = 0.5
    wall_floor_mm: float = 1.5
    wall_side_mm: float = 1.2
    wall_top_mm: float = 0.0
    floating_stones: str = "remove"
    candidates: int = 40
    engine: str = "cpp"
    max_stones: int = 20000
    max_triangles_estimate: int = 4000000
    saturation_gain: float = 0.002
    time_budget_s: float = 0.0
    pore_check: int = 0
    pore_memory_mib: int = 32

    @property
    def dims(self) -> tuple[float, float, float]:
        return self.box_x, self.box_y, self.box_z

    def validate(self) -> None:
        Mulberry32(self.seed)
        sizes = (*self.dims, self.r_min, self.r_max, self.wall, self.layer_height)
        if not all(isfinite(v) and v > 0 for v in sizes):
            raise ValueError(
                "dimensions, radii, wall and layer height must be finite and positive"
            )
        if min(self.dims[:2]) < NOZZLE:
            raise ValueError("XY footprint must accommodate the 0.4 mm nozzle")
        if type(self.max_spheres) is not int or type(self.failures) is not int:
            raise ValueError("attempt and sphere limits must be integers")
        if self.printer not in BEDS or self.mode not in ("stones_void", "stones_solid"):
            raise ValueError("unknown printer or mode")
        if any(d > b for d, b in zip(self.dims, BEDS[self.printer])):
            raise ValueError(
                f"{self.dims} exceeds {self.printer} build volume {BEDS[self.printer]}"
            )
        if self.wall < NOZZLE or not NOZZLE / 2 <= self.r_min <= self.r_max:
            raise ValueError(
                "wall and stone diameter must accommodate the 0.4 mm nozzle"
            )
        if not 0 < self.layer_height <= min(0.32, self.box_z):
            raise ValueError("layer height must fit part and be <= 0.32 mm")
        if (
            not 0 < self.target_fraction <= 1
            or self.failures < 1
            or (self.max_spheres != -1 and self.max_spheres < 1)
        ):
            raise ValueError(
                "require 0 < target <= 1 and positive attempt and stone limits"
            )


@dataclass(eq=False)
class Packing:
    config: Config
    spheres: "list[Sphere] | np.ndarray"
    stats: dict
    parents: "list[int] | np.ndarray" = field(default_factory=list)
    anchored: "list[bool] | np.ndarray" = field(default_factory=list)
    wall_flags: "np.ndarray | None" = None

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Packing):
            return NotImplemented
        if self.config != other.config or self.stats != other.stats:
            return False
        if isinstance(self.spheres, list) and isinstance(other.spheres, list):
            return (self.spheres, self.parents, self.anchored) == (
                other.spheres,
                other.parents,
                other.anchored,
            )
        import numpy as np

        return all(
            np.array_equal(getattr(self, key), getattr(other, key))
            for key in ("spheres", "parents", "anchored", "wall_flags")
        )


def pack(
    c: Config, *, inside: Callable[..., bool] | None = None, volume: float | None = None
) -> Packing:
    """inside(x,y,z,clearance) must certify boundary clearance for custom shapes."""
    if c.engine not in ("cpp", "python"):
        raise ValueError("engine must be cpp or python")
    if c.max_spheres == -1:
        c = replace(
            c,
            max_spheres=c.max_stones
            if c.mode == "stones_solid" and c.engine == "cpp"
            else 3000,
        )
    c.validate()
    if c.mode == "stones_solid":
        if c.engine == "cpp":
            from .native import pack as native_pack

            d = native_pack(c)
            return Packing(
                c,
                d["spheres"],
                d["stats"],
                d["parent_id"],
                d["anchored_flag"],
                d["wall_flags"],
            )
        from .growth import grow

        return grow(c)
    if c.boundary and (inside is None or volume is None):
        raise ValueError("custom boundary requires clearance test and measured volume")
    volume = prod(c.dims) if volume is None else volume
    rng = Mulberry32(c.seed)
    grid: dict[tuple[int, ...], list[Sphere]] = {}
    spheres: list[Sphere] = []
    histogram = {}
    occupied = 0.0
    r = c.r_max
    while True:
        failures = count = 0
        inset = r + c.wall
        if 2 * inset <= min(c.dims):
            while (
                failures < c.failures
                and len(spheres) < c.max_spheres
                and occupied / volume < c.target_fraction
            ):
                x, y, z = (inset + rng.random() * (d - 2 * inset) for d in c.dims)
                key = tuple(floor(v / c.r_max) for v in (x, y, z))
                # Search only cells within the candidate's largest possible contact box.
                reach = r + c.r_max + c.wall
                ranges = [
                    range(
                        max(0, floor((v - reach) / c.r_max)),
                        floor((v + reach) / c.r_max) + 1,
                    )
                    for v in (x, y, z)
                ]
                if inside and not inside(x, y, z, inset):
                    failures += 1
                    continue
                cells = grid if prod(map(len, ranges)) > len(grid) else product(*ranges)
                if any(
                    (x - a) ** 2 + (y - b) ** 2 + (z - d) ** 2 < (r + s + c.wall) ** 2
                    for cell in cells
                    for a, b, d, s in grid.get(cell, ())
                ):
                    failures += 1
                    continue
                sphere = (x, y, z, r)
                grid.setdefault(key, []).append(sphere)
                spheres.append(sphere)
                occupied += (4 * pi / 3) * r * r * r
                count += 1
                failures = 0
        histogram[str(r)] = count
        if (
            occupied / volume >= c.target_fraction
            or r == c.r_min
            or len(spheres) >= c.max_spheres
        ):
            break
        r = max(c.r_min, r * 0.8)
    fraction = occupied / volume
    warnings = []
    if fraction < c.target_fraction:
        warnings.append(
            f"Below target: achieved {fraction:.6f}, requested {c.target_fraction:g}."
        )
    if len(spheres) >= c.max_spheres:
        warnings.append(
            "Sphere budget reached; increase max_spheres to continue packing."
        )
    large = sum(2 * s[3] > 10 for s in spheres)
    if large:
        warnings.append(
            f"{large} stones exceed 10 mm diameter: TPU overhang/bridging risk."
        )
    if len(spheres) >= 3000:
        warnings.append("Large mesh: 3000 or more stones.")
    return Packing(
        c,
        spheres,
        dict(
            sphere_count=len(spheres),
            achieved_fraction=fraction,
            expected_material_fraction=1 - fraction,
            boundary_volume_mm3=volume,
            target_reached=fraction >= c.target_fraction,
            radius_histogram=histogram,
            warnings=warnings,
        ),
    )
