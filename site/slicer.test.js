import { beforeAll, it, expect } from "vitest";
import factory from "manifold-3d";
import { slice } from "./slicer.js";
import { toolpaths, layerPlan, settings } from "./toolpaths.js";
import { defaults } from "./config.js";
import { binarySTL } from "./stl.js";
let md, mesh;
const c = { ...defaults, box_x: 20, box_y: 20, box_z: 2 };
beforeAll(async () => {
  md = await factory();
  md.setup();
  const box = md.Manifold.cube([20, 20, 2]);
  try {
    mesh = box.getMesh();
  } finally {
    box.delete();
  }
});
it("slices two box perimeters and verifies deposited volume", async () => {
  const t = { ...settings, perimeters: 2 };
  const square = md.CrossSection.square([20, 20]);
  try {
    expect(
      [...toolpaths(square, t, false, null)].filter((p) => p.kind === 1),
    ).toHaveLength(2);
  } finally {
    square.delete();
  }
  const s = slice(md, mesh, c, t, "G28", "M84");
  expect(s.passed).toBe(true);
  expect(Math.abs(s.error)).toBeLessThan(0.03);
  expect(s.layers).toBe(10);
  expect(Math.max(...s.overhang)).toBe(0);
  expect((await s.blob.text()).trimEnd()).toMatch(/M84$/);
});
it("rejects unsafe bounds and failed volume checks", () => {
  expect(() =>
    slice(md, mesh, { ...c, box_x: 221 }, settings, "G28", "M84"),
  ).toThrow(/fit/);
  expect(() => slice(md, mesh, c, settings, "G0 X0", "M84")).toThrow(/outside/);
  expect(
    slice(md, mesh, c, { ...settings, flow: 0.5 }, "G28", "M84").passed,
  ).toBe(false);
  expect(layerPlan(0.51, 0.2, 0.2)).toEqual([0.2, 0.155, 0.155]);
});
it("writes little-endian facet count and 50-byte STL records", async () => {
  const b = await binarySTL(mesh).arrayBuffer();
  expect(new DataView(b).getUint32(80, true)).toBe(12);
  expect(b.byteLength).toBe(684);
});
