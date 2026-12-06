import { it, expect } from "vitest";
import { defaults, validate, encode, decode } from "./config.js";
it("round trips the controls including the maximum unsigned seed", () => {
  const c = {
    ...defaults,
    seed: 4294967295,
    pore_check: 1,
    printer: "h2d",
    box_x: 101.6,
  };
  expect(decode("#" + encode(c))).toEqual(c);
  validate(c);
});
it.each([
  { seed: -1 },
  { layer_height: 0.33 },
  { neck_min: 0.39 },
  { box_z: 1 },
  { r_min: 9 },
  { max_stones: 2.5 },
])("rejects invalid design %j", (patch) => {
  expect(() => validate({ ...defaults, ...patch })).toThrow();
});
