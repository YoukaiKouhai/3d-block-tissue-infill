import { it, expect } from "vitest";
import factory from "manifold-3d";
import { defaults } from "./config.js";
import { geometry } from "./geometry.js";
import { pack } from "../web/core.mjs";
it("matches measured Python volume for the seed-zero fixture", async () => {
  const c = {
    ...defaults,
    seed: 0,
    box_x: 17,
    box_y: 20,
    box_z: 13,
    r_max: 3,
    max_stones: 25,
  };
  const md = await factory();
  md.setup();
  const { stats } = geometry(md, c, await pack(c));
  expect(Math.abs(stats.volume_mm3 - 3079.3189356950074)).toBeLessThan(0.01);
  expect(stats.components).toBe(1);
  expect(stats.watertight).toBe(true);
  expect(stats.target_reached).toBe(false);
});
