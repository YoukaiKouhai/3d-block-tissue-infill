# tissue_infill

Generate a rectangular TPU phantom from seeded, overlapping stones. The default stones_solid mode fuses the stones to printable side walls and a floor. Pores are empty and the top is open. Select --mode stones_void for the original closed block with spherical cavities.

## Run on Windows

For an existing installation, open the project folder in VS Code, select the project's
`.venv\Scripts\python.exe` with **Python: Select Interpreter**, then open **main.py**
and click **Run Python File**. Edit the variables at the top and save before running
again. The initial settings preview a 30 mm cube using the Python packer and seed 42.
Set ACTION to `"export"` to write STL and 3MF. For solid stones with empty pores,
set `ACTION = "gcode"`, `ENGINE = "python"`, `MODE = "stones_solid"`, and
`PRINTER = "ender3v3se"`. The G-code file is saved in the folder set by `OUT`.

The solid-mode default is the C++17 engine. For an MSVC build, use a developer PowerShell with the x64 Desktop development with C++ tools and Windows SDK. Alternatively, after creating the virtual environment below and before installing the project, run `.\.venv\Scripts\python -m pip install ziglang==0.14.1 ninja`, set `$env:CMAKE_TOOLCHAIN_FILE="$pwd/cmake/zig.cmake"` and `$env:CMAKE_GENERATOR="Ninja"`, then set `$env:PATH="$pwd\.venv\Scripts;$env:PATH"`. The included CMake helpers use Zig from the virtual environment. Tested with 64-bit Python 3.13.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python -m pip install -e .
.\.venv\Scripts\python -m pytest -q
.\.venv\Scripts\python -m tissue_infill --help
```

On macOS install Xcode Command Line Tools, or on Linux install a C++17 compiler, standard library, and Python development headers (for example the distribution's build-essential and python3-dev packages on Ubuntu). From the project folder:

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e .
python -m pip install pytest
python -m pytest -q
```

The editable build uses scikit-build-core, CMake and pybind11. Re-run `python -m pip install -e .` after changing C++. See [benchmark results](BENCHMARKS.md) and [WASM build and parity checks](WEB_PORT_NOTES.md).

Try a small preview first. Drag Layer to see a cut, left-drag to orbit, and scroll to zoom. Use Enter seed or adjust target solid fraction, maximum overlap or shape noise, then click Regenerate. Hide walls and Color wall anchors change only the display. Next seed increments the unsigned seed and regenerates. Regeneration and exact capped cuts run synchronously; dense meshes can take time.

```powershell
.\.venv\Scripts\python -m tissue_infill view --box-x 30 --box-y 30 --box-z 18 --r-max 4 --seed 42
.\.venv\Scripts\python -m tissue_infill pack --seed 1 --out out-pack
.\.venv\Scripts\python -m tissue_infill export --printer x1c --seed 1 --out out-cube
.\.venv\Scripts\python -m tissue_infill export --mode stones_void --boundary specimen.stl --seed 12 --out out-custom
```

For Python callers, use `from tissue_infill.packing import Config, pack`. Pass a Config to pack for a box. For STL boundaries call `prepare(config)` in geometry.py and pass its (packing, boundary) result to build_mesh.

## Solid growth and verification

The native engine uses a 101.6 mm cube, 1.2 mm side walls, 1.5 mm floor and open top. The printer setting checks fit. Each geometric radius class generates a repeatable jittered lattice with spacing about its radius. The grid supplies nearby centers for exact pair-specific surface-clearance checks. Every overlap is bounded by lens volume divided by the smaller sphere's volume (spherical caps at walls). At least one contact must meet the 1 mm neck diameter. Positions are ranked by qualifying contact count and a PCG32 tie key; they are checked again against all stones accepted since scoring. The grid updates immediately and the same class lattice is rescanned until exhausted. At every placement at least 30% of large stones must have a qualifying wall contact by default. Gaps below the current lattice resolution may remain.

Use `--engine python` to reproduce the earlier Mulberry32 attachment model. Its triangular overlap mode, candidate count, and failure budget apply to that engine. The native lattice takes overlap from position; it enforces the configured lower and upper bounds. Its PCG32 seed identifies a different structure than the same seed in the older engine.

```python
from tissue_infill.native import pack
result = pack({"box_x": 30, "box_y": 30, "box_z": 30, "r_max": 4, "seed": 42})
xyzr = result["spheres"]  # contiguous N×4 float64 array, mm
print(result["stats"]["stopping_reason"])
```

The array API exposes x, y, z, r, parent_id, anchored_flag and wall_flags along with stats. Coordinate columns share memory with xyzr. The existing `packing.pack(Config(...))` API still returns a Packing for the mesh and viewer.

Use `--target-solid-fraction 1` to fill until saturation, class exhaustion or a resource limit. As stones get smaller the volume gained per class can diminish. The default saturation threshold is a gain of 0.002 of the block volume; use `--saturation-gain 0` to exhaust all printable classes if budgets permit. Native defaults are `--max-stones 20000`, `--max-triangles-estimate 4000000` and `--time-budget-s 0` (unlimited). An explicit --max-spheres also caps native stone count. The triangle budget estimates primitive input faces; boolean output can differ. Multi-million-triangle meshes can exceed slicer memory. A wall-clock cutoff bounds candidate search approximately; auditing, optional pore analysis and meshing take additional time. Leave the deadline disabled for deterministic hashes.

The 0.4 mm nozzle limits printable stone and contact sizes. For a wall contact solve the unit spherical-cap equation at the permitted overlap to find cap height h. The largest available patch per unit stone radius is 2√(h(2−h)), peaking at h=1. Dividing neck_min by that factor gives the planar radius floor. At 20% overlap and a 1 mm neck the floor is about 0.55 mm, while two equal spheres require about 0.63 mm. The engine raises an undersized minimum and still checks each actual neighbor's exact neck. An unprintable radius range has its own stopping reason.

Use `--pore-check` for optional six-neighbor voxel flood fill from the open top. It samples nominal pre-noise spheres and walls at approximately r_min/2, coarsening to fit --pore-memory-mib. Stats report voxel pitch, pore count and accessible fraction, with a warning below 90%. Near-resolution channels and shape noise can change connectivity in the meshed or printed part.

The box permits centers inside its envelope; projecting stone tips are clipped flat. Solid packing currently needs a rectangular box with planar anchor faces. Use void mode for a custom STL. Core estimates include the wall frame and sphere volumes, subtracting pairwise lenses, inner wall caps and protruding open-top caps. Intersections of three or more regions, noise and tessellation cause differences from actual mesh volume. A pack-only run leaves target_reached null until export or view measures the final mesh. The mesh reports the signed volume difference and warns above 3% relative error. That tolerance is tested on fixtures and is not a universal bound on this estimator.

The independent contact graph uses physical patch diameter (default 1 mm minimum). Parents and direct wall-anchor flags are saved alongside sphere coordinates; parent -1 means a wall root. The native engine independently rebuilds the contact graph and checks reachability from the common wall node. The legacy engine handles floaters according to --floating-stones. The mesh must still pass the single-body check to export. Negative-volume surface shells can bound sealed pores within that body. Noisy icospheres use a seeded smoothstep lattice and radial displacement about the sphere normal. Broken parent contacts trigger local amplitude halving and up to three retries.

The HUD and stats.json report measured solid fraction, porosity and volume, graph and mesh results, support from below and overlap/neck statistics. Means include all geometric intersections, including weak incidental contacts. Kozeny–Carman permeability is a rough estimate in mm² using volume-weighted mean diameter and measured porosity. It was derived for non-overlapping sphere packs. Sealed pores contribute to porosity but cannot carry through-flow.

The default 3–20% overlap range is a design choice to tune. A 90% solid fraction is probably unreachable for typical fused-sphere settings. A printed TPU skeleton will be much stiffer than real tissue, and FDM layers are anisotropic. Side-wall attachments can sag. Switch supports off because supports trapped inside pores cannot be removed. The support statistic describes geometric contacts, not a layer-by-layer print simulation.

## Void mode and shared outputs

In explicit stones_void mode the defaults are a 101.6 mm cube, seed 1, target stone fraction 0.75, radii 12 down to 0.75 mm, wall 0.6 mm, layer height 0.2 mm, stones_void and Ender 3 V3 SE. All dimensions are mm. Each radius class gets 64 consecutive misses before advancing. Increase --failures for a more thorough search. --max-spheres defaults to 3000 to bound mesh size. Both affect results. The full interval includes the minimum radius unless target or budget ends packing first. The generator also leaves one wall of clearance at the exterior. The 0.4 mm nozzle sets minimum diameter and minimum wall. Layer height is limited to 0.32 mm.

In void mode an STL overrides all box dimensions. Coordinates are interpreted as mm and translated so the minimum corner is the origin. Supply a non-self-intersecting, watertight solid with consistent winding. The candidate center must be inside and its distance from the nearest surface must exceed or equal radius plus wall. The envelope check uses the supplied orientation without rotation, purge paths, skirts or reserved bed areas. Nominal limits: [H2D single nozzle, 325 × 320 × 325](https://cdn1.bambulab.com/documentation/h2d/en/H2D_Laser_Full_Combo_20250305.pdf), [X1C, 256 × 256 × 256](https://public-cdn.bambulab.com/store/bambulab-X1-carbon-tech-specs.pdf), [Ender, 220 × 220 × 250](https://www.creality.com/compare/compare-ender-3-v3-series).

- spheres.npz stores an N×4 array named spheres (x, y, z, radius) and named config scalars. stats.json includes measured packing outcomes, counts per sampled radius and warnings.
- Export adds STL, millimetre 3MF and recommended_slicer_settings.txt. Use separate output directories for runs you want to keep. Mesh stats include triangle count, watertightness, actual material fraction and geometric material volume. In void mode sphere tessellation scales with radius and refines if the relative material-volume error exceeds 2%.
- stones_solid exports one connected material body including the wall frame. A void mesh can have many interior surface shells while still having one connected material body.
- Void-mode packing uses the original Python spatial hash and Mulberry32 stream. The native solid engine is a dependency-free C++17 library with separate Python and WASM bindings.

## Physical interpretation

Stone fraction describes enclosed cavity volume in void mode. Adding a softer second material would require a separate manufacturing process. Random sequential placement with finite radii and printable gaps can fall far below 75%; 90% is unlikely. In the void-mode seed-1 run the budget stopped at 3,000 stones and 37.09% stone volume. The mesh contained 63.27% material (about 664 cm³) versus 62.91% analytically. These fractions describe geometry. Thin TPU walls can be much stiffer than real fat, and fused layers are anisotropic. Measure compression on printed coupons in the intended direction before interpreting tissue-like response. Cavities over 10 mm receive bridging warnings; smaller roofs can also sag.

## Experimental Ender G-code

```powershell
.\.venv\Scripts\python -m tissue_infill gcode --mode stones_void --printer ender3v3se --box-x 20 --box-y 20 --box-z 6 --r-max 2 --first-height 0.2 --first-speed 12 --speed 20 --retract 0.6 --out out-ender
```

For a rectangular `stones_solid` part, the desktop slicer intersects the verified STL geometry at each layer midpoint. It prints the configured walls and floor, and places perimeters and raster fill inside the fused stones. Travel moves can cross pores with extrusion off. Both packing engines use this slicer. In `stones_void` mode, the slicer subtracts nominal circular cavities from the layer.

The part is centered on the Ender bed. The first height is configurable; subsequent layers evenly divide the remaining height up to the requested nominal thickness. The viewer uses nominal complete layers. Extrusion uses relative M83 and length × layer thickness × line width divided by the area of 1.75 mm filament. Speeds are mm/s and retraction distance is mm.

Edit templates/start.gcode and templates/end.gcode or pass --start and --end. The example start homes and heats to 220 °C nozzle / 50 °C bed. Set temperatures, bed leveling, priming and cooling for your actual firmware, surface and spool. The fixed-width slicer lacks variable-width gap fill, support planning, pressure tuning and dedicated bridge paths. Narrow walls may receive overlapping beads or incomplete fill. Inspect the generated file in a G-code preview and test a small coupon. Toolpaths were software-tested; physical prints have not been verified.

For a Bambu printer, the gcode action exports meshes for Bambu Studio. Printer-specific startup, calibration and machine profiles belong in the vendor slicer. Creality Print can also slice the mesh for the Ender.
