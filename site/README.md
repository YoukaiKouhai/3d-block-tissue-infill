# Tissue Infill Studio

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

Single cold Node 24 process per cube, Windows x64, shipped WASM, seed 42, r_max 4 mm, 500 stones and 250,000 estimated input triangles. Memory is peak process RSS including Node. Preview triangle counts include only the instanced stones. Exact mesh and G-code measurements belong to later phases.

| Cube | Pack time | Peak RSS | Stones | Stone preview triangles | Estimated solid | Stop |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| 30 mm | 52 ms | 54.6 MiB | 208 | 16,640 | 75.03% | estimated_target |
| 101.6 mm | 32 ms | 54.1 MiB | 195 | 15,600 | 10.31% | max_triangles_estimate |

The larger case hit its triangle budget before smaller radius classes. Both measured target flags remain null. The initial website design is 30 × 30 × 18 mm. Its stone-list hash is `98e24782856918aa2ee89b5111a52cead7cb5fe92916b60f86a45febe9dd2e93`.
