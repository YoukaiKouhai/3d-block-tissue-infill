"""Edit the settings below, save this file, and press Run Python File in VS Code."""
from pathlib import Path

from tissue_infill.cli import main as run_cli

# Run settings
ACTION = "view"           # "view", "export" (STL + 3MF), "pack", or "gcode"
ENGINE = "python"         # "python" for the original packer, "cpp" for the faster packer
MODE = "stones_solid"     # "stones_solid" or "stones_void"
PRINTER = "ender3v3se"    # "ender3v3se", "h2d", or "x1c"

# Dimensions and radii in millimeters
BOX_X = 30
BOX_Y = 30
BOX_Z = 30
R_MAX = 4
SEED = 42
OUT = "out-python-42"     # Folder beside this file. Change it to keep separate runs.


def main() -> int:
    output = Path(__file__).resolve().parent / OUT
    print(f"Running {ACTION} with seed {SEED}. Output folder: {output}", flush=True)
    return run_cli([
        ACTION, "--engine", ENGINE, "--mode", MODE, "--printer", PRINTER,
        "--box-x", str(BOX_X), "--box-y", str(BOX_Y), "--box-z", str(BOX_Z),
        "--r-max", str(R_MAX), "--seed", str(SEED), "--out", str(output),
    ])


if __name__ == "__main__":
    raise SystemExit(main())
