"""Save reproducible packing artifacts."""

import json
from dataclasses import asdict
from pathlib import Path

import numpy as np
from trimesh import Trimesh

from .packing import Packing


def save_packing(p: Packing, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    params = asdict(p.config)
    np.savez_compressed(
        out / "spheres.npz",
        spheres=np.asarray(p.spheres).reshape(-1, 4),
        **(
            {
                "parents": np.asarray(p.parents, dtype=int),
                "anchored": np.asarray(p.anchored, dtype=bool),
            }
            if p.config.mode == "stones_solid"
            else {}
        ),
        **params,
    )
    (out / "stats.json").write_text(
        json.dumps({**p.stats, "parameters": params}, indent=2)
    )


def basename(p: Packing) -> str:
    dims = "x".join(f"{d:g}" for d in p.config.dims)
    return f"block_{dims}_seed{p.config.seed}_{p.config.mode}"


def export_mesh(mesh: Trimesh, p: Packing, out: Path) -> None:
    """Write millimetre meshes and settings for full-density slicing."""
    out.mkdir(parents=True, exist_ok=True)
    for ext in ("stl", "3mf"):
        mesh.export(out / f"{basename(p)}.{ext}")
    settings = (
        f"Printer: {p.config.printer}. Slice STL/3MF in Bambu Studio or Creality Print.\n"
        f"0.4 mm nozzle; {p.config.layer_height:g} mm layers; 1-2 wall loops; 100% infill.\n"
        "Start with the printer/filament TPU profile and test 15-25 mm/s on a small coupon.\n"
        "Inspect cavity roofs for bridges and check that the slicer preserves thin walls.\n"
        "Avoid trapped supports in closed cavities. Tune cooling and flow for your TPU.\n"
    )
    if p.config.mode == "stones_solid":
        settings = (
            f"{p.config.printer}, 0.4 mm nozzle, {p.config.layer_height:g} mm layers. "
            "Slice in Bambu Studio or Creality Print. Use 100% infill, 2+ wall loops, supports off. "
            "Start with slow TPU speeds (15-25 mm/s) and test a coupon. "
            "Gaps are intentionally empty and could later be filled with silicone gel.\n"
        )
    (out / "recommended_slicer_settings.txt").write_text(settings)
