import factory from "manifold-3d";
import { geometry } from "./geometry.js";
import { pack } from "./dist/web/core.mjs";
import { defaults } from "./config.js";
const size = Number(process.argv[2]),
  fixture = process.argv[2] === "fixture";
const c = {
  ...defaults,
  ...(fixture
    ? { seed: 0, box_x: 17, box_y: 20, box_z: 13, r_max: 3, max_stones: 25 }
    : { box_x: size, box_y: size, box_z: size }),
};
const s = await pack(c),
  md = await factory();
md.setup();
const start = performance.now(),
  { stats } = geometry(md, c, s);
console.log({
  ...stats,
  ms: performance.now() - start,
  peakMiB: process.resourceUsage().maxRSS / 1024,
});
