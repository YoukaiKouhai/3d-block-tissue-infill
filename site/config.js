export const beds = {
  ender3v3se: [220, 220, 250],
  x1c: [256, 256, 256],
  h2d: [325, 320, 325],
};
// Label, default, lower and upper input limits.
export const fields = {
  box_x: ["Length (mm)", 30, 0.4, 325],
  box_y: ["Width (mm)", 30, 0.4, 320],
  box_z: ["Height (mm)", 18, 0.4, 325],
  target_solid_fraction: ["Target solid fraction", 0.75, 0.05, 1],
  r_max: ["Maximum radius (mm)", 4, 0.2, 350],
  r_min: ["Minimum radius (mm)", 0.75, 0.2, 350],
  overlap_max: ["Maximum overlap fraction", 0.2, 0.08, 1],
  shape_noise: ["Surface noise fraction", 0.08, 0, 0.5],
  layer_height: ["Layer height (mm)", 0.2, 0.01, 0.32],
  neck_min: ["Minimum neck (mm)", 1, 0.4, 350],
  anchor_fraction: ["Large stone anchor fraction", 0.3, 0, 1],
  wall_side_mm: ["Side wall (mm)", 1.2, 0.4, 160],
  wall_floor_mm: ["Floor (mm)", 1.5, 0.4, 325],
  saturation_gain: ["Saturation gain", 0.002, 0, 1],
  max_stones: ["Stone budget", 500, 1, 1000000],
  max_triangles_estimate: ["Triangle budget", 250000, 24, 2147483647],
  time_budget_s: ["Time budget (s)", 0, 0, 86400],
};
export const defaults = {
  printer: "ender3v3se",
  seed: 42,
  pore_check: 0,
  ...Object.fromEntries(Object.entries(fields).map(([k, v]) => [k, v[1]])),
};
export function encode(config) {
  return new URLSearchParams(config).toString();
}
export function decode(hash) {
  const cfg = { ...defaults };
  for (const [k, v] of new URLSearchParams(hash.replace(/^#/, ""))) {
    if (Object.hasOwn(cfg, k)) cfg[k] = k === "printer" ? v : Number(v);
  }
  return cfg;
}
export function validate(c) {
  if (!Object.hasOwn(beds, c.printer))
    throw Error("Select a supported printer.");
  if (!Number.isInteger(c.seed) || c.seed < 0 || c.seed > 4294967295)
    throw Error("Enter a seed from 0 to 4294967295.");
  for (const [k, [name, , min, max]] of Object.entries(fields)) {
    if (!Number.isFinite(c[k]) || c[k] < min || c[k] > max)
      throw Error(name + " must be between " + min + " and " + max + ".");
  }
  if (
    !Number.isInteger(c.max_stones) ||
    !Number.isInteger(c.max_triangles_estimate)
  )
    throw Error("Use whole numbers for both budgets.");
  if (c.r_min > c.r_max) throw Error("Minimum radius exceeds maximum radius.");
  if (
    Math.min(c.box_x, c.box_y) <= 2 * c.wall_side_mm ||
    c.box_z <= c.wall_floor_mm
  )
    throw Error("The wall thickness leaves no open interior.");
  if (c.box_z < c.layer_height)
    throw Error("The block must contain at least one complete layer.");
}
