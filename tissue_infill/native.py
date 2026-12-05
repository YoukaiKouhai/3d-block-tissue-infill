"""Array API. x, y, z and r are strided views of the contiguous N×4 spheres array."""

from dataclasses import asdict, replace
from .packing import Config
from .growth import validate


def pack(config: Config | dict) -> dict:
    c = Config(**config) if isinstance(config, dict) else config
    limit = c.max_stones if c.max_spheres == -1 else min(c.max_spheres, c.max_stones)
    c = replace(c, max_spheres=limit, max_stones=limit)
    c.validate()
    validate(c)
    if c.mode != "stones_solid":
        raise ValueError("Native core requires stones_solid")
    try:
        from . import _core
    except ImportError as exc:
        raise ValueError(
            "Native extension unavailable: run pip install -e . or select --engine python"
        ) from exc
    result = _core.pack(asdict(c))
    stats = result["stats"]
    for key in (
        "seed",
        "sphere_count",
        "graph_components",
        "stones_removed",
        "triangles_estimate",
        "pore_voxels",
        "pore_grid_voxels",
    ):
        if key in stats:
            stats[key] = int(stats[key])
    stats["estimated_target_reached"] = bool(stats["estimated_target_reached"])
    return result
