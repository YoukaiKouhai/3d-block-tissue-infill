# Tissue Infill Studio

[Open Tissue Infill Studio](https://youkaikouhai.github.io/3d-block-tissue-infill/)

Generate a design, inspect the capped layer view, and download its **STL**. For the Ender, **Build toolpaths** uses the same verified mesh. Inspect perimeters, raster fill and travel, then download after the self-check passes. Select Bambu for STL export to Bambu Studio. Use the Python application for 3MF, void-mode blocks and STL boundaries.

The Pages source is **Settings → Pages → Build and deployment → Source → GitHub Actions**. Each push to main builds the site, runs Vitest and the production Chromium smoke test, and publishes that tested artifact. Pull requests run the same checks. The workflow copies the checked-in packing WASM module unchanged. To rebuild it with Emscripten, run the two CMake commands in [WEB_PORT_NOTES.md](../WEB_PORT_NOTES.md), then copy both generated files from `build/wasm/dist/` into `web/dist/` before building the site.

## Exact mesh and slicing measurements

Windows x64, Node 24, single-threaded WASM, fresh process per cube, default web budgets, seed 42, maximum stone radius 4 mm. Peak process RSS includes the runtime; the slicing benchmark includes the preceding mesh construction. Run `node bench-mesh.mjs 30` or `node bench-slice.mjs 30` after building. Replace 30 with 101.6 for the larger cube.

| Cube | Triangles | Mesh time / peak RSS | Slice time / peak RSS | G-code | Layers | Deposited vs mesh volume |
|---|---:|---:|---:|---:|---:|---:|
| 30 mm | 163,568 | 4.78 s / 359 MiB | 5.18 s / 444 MiB | 7,454,146 bytes | 150 | +1.24% |
| 101.6 mm | 218,612 | 4.19 s / 448 MiB | 20.34 s / 656 MiB | 28,038,122 bytes | 508 | +0.79% |

On the seed-zero fixture Python measured 3079.318936 mm³ and browser-compatible WASM measured 3079.319028 mm³. The mesher retains sealed pore shells and counts positive-volume material components. Export requires one verified component. Hide walls affects only the display. Slicing always uses the full wall-and-stone mesh.

Ender G-code is experimental. Set temperatures, leveling and priming for your hardware. The checked template subset supports homing, heating, fan settings and bounded XY travel. Unsupported custom commands produce a diagnostic. Motion time omits acceleration and heating. Inspect the G-code in a separate viewer and print a 20–30 mm coupon first. Side-wall attachments may sag; supports inside pores cannot be removed.

## Run the packing preview

From this directory with Node 22.12 or newer and npm installed:

```sh
npm ci
npm run dev
```

Open the printed local URL under `/3d-block-tissue-infill/`. Change the controls and select **Generate preview**. Share and JSON export use the most recent successful preview. Dimensions are in millimeters. The floor and four sides are shown as a frame around nominal spheres. Layer cuts in this preview are uncapped. The open top is fixed at zero thickness.

## Check the production build

```sh
npm test
npm run build
npx playwright install chromium
npm run selftest
node bench-preview.mjs 30
node bench-preview.mjs 101.6
```

Set `CHROME_CHANNEL=chrome` to use installed Google Chrome. The production browser check opens `?selftest`, checks the WASM MIME type and three stored fixture hashes, then checks the seed-42 preview against the native Python binding and moves the layer slider. The build copies the existing worker and WASM verbatim. Packing runs locally in a terminable module worker. The worker supplies a single completion message, so the progress indicator is indeterminate.

## Phase 1 measurements

Single cold Node 24 process per cube, Windows x64, shipped WASM, seed 42, r_max 4 mm, 500 stones and 250,000 estimated input triangles. Memory is peak process RSS including Node. Preview triangle counts include only the instanced stones.

| Cube | Pack time | Peak RSS | Stones | Stone preview triangles | Estimated solid | Stop |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| 30 mm | 52 ms | 54.6 MiB | 208 | 16,640 | 75.03% | estimated_target |
| 101.6 mm | 32 ms | 54.1 MiB | 195 | 15,600 | 10.31% | max_triangles_estimate |

The larger case hit its triangle budget before smaller radius classes. Both measured target flags remain null. The initial website design is 30 × 30 × 18 mm. Its stone-list hash is `98e24782856918aa2ee89b5111a52cead7cb5fe92916b60f86a45febe9dd2e93`.
