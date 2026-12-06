"""Command-line entry point for the tissue infill generator."""

import argparse
import json
import sys
from dataclasses import fields
from pathlib import Path

from .packing import Config


def parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="tissue_infill")
    ap.add_argument("action", choices=("pack", "export", "view", "gcode"))
    for field in fields(Config):
        ap.add_argument(
            "--" + field.name.replace("_", "-"),
            "--" + field.name,
            dest=field.name,
            default=field.default,
            type=type(field.default),
            **({"nargs": "?", "const": 1} if field.name == "pore_check" else {}),
        )
    ap.add_argument("--out", type=Path, default=Path("out"))
    from .gcode import Toolpath

    group = ap.add_argument_group("Ender G-code settings (speeds in mm/s)")
    for field in fields(Toolpath):
        group.add_argument(
            "--" + field.name.replace("_", "-"),
            default=field.default,
            type=Path if isinstance(field.default, Path) else float,
        )
    return ap


def main(argv: list[str] | None = None) -> int:
    ap = parser()
    args = ap.parse_args(argv)
    c = Config(**{f.name: getattr(args, f.name) for f in fields(Config)})
    from .export import export_mesh, save_packing
    from .geometry import build_mesh, prepare

    try:
        p, boundary = prepare(c)
        for warning in p.stats["warnings"]:
            print("WARNING:", warning, file=sys.stderr, flush=True)
        if args.action == "gcode" and c.printer != "ender3v3se":
            print(
                "Bambu profiles require the vendor slicer; exporting meshes.",
                file=sys.stderr,
            )
            args.action = "export"
        if args.action == "gcode":
            from .gcode import Toolpath, generate

            settings = Toolpath(
                **{f.name: getattr(args, f.name) for f in fields(Toolpath)}
            )
            warning_count = len(p.stats["warnings"])
            print(generate(p, args.out, settings))
            for warning in p.stats["warnings"][warning_count:]:
                print("WARNING:", warning, file=sys.stderr, flush=True)
        if args.action in ("export", "view"):
            warning_count = len(p.stats["warnings"])
            mesh = build_mesh(p, boundary)
            for warning in p.stats["warnings"][warning_count:]:
                print("WARNING:", warning, file=sys.stderr, flush=True)
            if args.action == "view":
                from .viewer import Viewer

                viewer = Viewer(p, mesh)
                viewer.plot.show()
                p = viewer.packing
            else:
                export_mesh(mesh, p, args.out)
        save_packing(p, args.out)
        print(json.dumps(p.stats, indent=2))
    except (OSError, ValueError) as exc:
        ap.error(str(exc))
    return 0
