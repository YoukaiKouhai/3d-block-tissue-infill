// Run each size in a fresh process to isolate peak RSS (includes Node and WASM).
import { pack } from "./dist/web/core.mjs";
import { defaults } from "./config.js";
const size = Number(process.argv[2] ?? 30);
const start = performance.now();
const result = await pack({
  ...defaults,
  box_x: size,
  box_y: size,
  box_z: size,
});
console.log(
  JSON.stringify({
    size,
    ms: performance.now() - start,
    peakRSSMiB: process.resourceUsage().maxRSS / 1024,
    stones: result.r.length,
    estimatedFraction: result.stats.expected_material_fraction,
    stop: result.stats.stopping_reason,
    previewStoneTriangles: 80 * result.r.length,
  }),
);
