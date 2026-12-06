import factory from "manifold-3d";
import { geometry } from "./geometry.js";
import { pack } from "./dist/web/core.mjs";
import { defaults } from "./config.js";
import { slice } from "./slicer.js";
import { settings } from "./toolpaths.js";
import { readFileSync } from "node:fs";
const size = Number(process.argv[2]),
  c = { ...defaults, box_x: size, box_y: size, box_z: size };
const md = await factory();
md.setup();
const { mesh } = geometry(md, c, await pack(c));
const template = (name) =>
  readFileSync(
    new URL("../templates/" + name + ".gcode", import.meta.url),
    "utf8",
  );
const start = performance.now(),
  s = slice(md, mesh, c, settings, template("start"), template("end"));
console.log({
  ms: performance.now() - start,
  peakMiB: process.resourceUsage().maxRSS / 1024,
  bytes: s.blob.size,
  lines: s.totalLines,
  passed: s.passed,
  volumeError: s.error,
  layers: s.layers,
});
