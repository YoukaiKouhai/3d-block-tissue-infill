export const filamentArea = Math.PI * (1.75 / 2) ** 2;
export const settings = {
  width: 0.4,
  perimeters: 1,
  firstHeight: 0.2,
  firstSpeed: 12,
  speed: 20,
  travel: 80,
  retract: 0.6,
  retractSpeed: 20,
  flow: 1,
  nozzle: 220,
  bed: 50,
  tolerance: 0.01,
  precision: 5,
};
export function layerPlan(height, first, nominal) {
  const initial = Math.min(height, first),
    n = Math.max(
      0,
      Math.ceil(Number(((height - initial) / nominal).toFixed(10))),
    );
  const thickness = n ? (height - initial) / n : 0;
  return [initial, ...Array(n).fill(thickness)];
}
export function validateSettings(c, t) {
  if (
    c.printer !== "ender3v3se" ||
    ![c.box_x, c.box_y, c.box_z].every(
      (v, i) => Number.isFinite(v) && v > 0 && v <= [220, 220, 250][i],
    )
  )
    throw Error("Part must fit the Ender bed (220 × 220 × 250 mm).");
  for (const k of Object.keys(settings))
    if (!Number.isFinite(t[k])) throw Error("Invalid " + k);
  if (
    t.width < 0.4 ||
    t.width >= Math.min(c.box_x, c.box_y) ||
    ![1, 2].includes(t.perimeters) ||
    t.firstHeight <= 0 ||
    t.firstHeight > 0.32 ||
    c.layer_height <= 0 ||
    c.layer_height > 0.32 ||
    ![3, 5].includes(t.precision) ||
    t.tolerance <= 0 ||
    t.tolerance > t.width / 2 ||
    t.retract < 0 ||
    Math.min(t.firstSpeed, t.speed, t.travel, t.retractSpeed, t.flow) <= 0
  )
    throw Error("Invalid line width, layer, toolpath or extrusion settings.");
}
const distance = (p, q) => Math.hypot(p[0] - q[0], p[1] - q[1]);
function rings(region, offset, tol) {
  const shrunk = region.offset(-offset, "Miter");
  try {
    const simple = shrunk.simplify(tol);
    try {
      return simple.toPolygons();
    } finally {
      simple.delete();
    }
  } finally {
    shrunk.delete();
  }
}
function raster(polys, width, vertical) {
  const paths = [],
    axis = vertical ? 0 : 1,
    along = 1 - axis;
  let lo = Infinity,
    hi = -Infinity;
  for (const ring of polys)
    for (const p of ring) {
      lo = Math.min(lo, p[axis]);
      hi = Math.max(hi, p[axis]);
    }
  if (hi <= lo) return paths;
  const count = Math.ceil((hi - lo) / width);
  for (let j = 0; j < count; j++) {
    const row = lo + ((j + 0.5) * (hi - lo)) / count,
      hits = [];
    for (const ring of polys)
      for (let k = 0; k < ring.length; k++) {
        const a = ring[k],
          b = ring[(k + 1) % ring.length];
        if (a[axis] > row !== b[axis] > row)
          hits.push(
            a[along] +
              ((row - a[axis]) * (b[along] - a[along])) / (b[axis] - a[axis]),
          );
      }
    hits.sort((a, b) => a - b);
    if (hits.length % 2) throw Error("Odd intersection count in raster.");
    for (let k = 0; k < hits.length; k += 2)
      if (hits[k + 1] - hits[k] >= 0.05) {
        const coords = hits
          .slice(k, k + 2)
          .map((x) => (vertical ? [row, x] : [x, row]));
        paths.push(coords);
      }
  }
  return paths;
}
function* nearest(paths, from, closed) {
  while (paths.length) {
    let best = Infinity,
      index = 0,
      entry = 0;
    for (let i = 0; i < paths.length; i++)
      for (let j = 0; j < paths[i].length; j++) {
        const d = from ? distance(paths[i][j], from) : 0;
        if (d < best) {
          best = d;
          index = i;
          entry = j;
        }
        if (!from) break;
      }
    let path = paths.splice(index, 1)[0];
    if (closed)
      path = [...path.slice(entry), ...path.slice(0, entry), path[entry]];
    else if (entry) path.reverse();
    from = path.at(-1);
    yield path;
  }
}
export function* toolpaths(region, t, vertical, from) {
  for (let i = 0; i < t.perimeters; i++) {
    const loops = rings(region, (i + 0.5) * t.width, t.tolerance).filter(
      (r) => r.length >= 3,
    );
    for (const points of nearest(loops, from, true)) {
      yield { points, kind: 1 };
      from = points.at(-1);
    }
  }
  const fill = raster(
    rings(region, t.perimeters * t.width, t.tolerance),
    t.width,
    vertical,
  );
  for (const points of nearest(fill, from, false)) yield { points, kind: 2 };
}
export function estimatedLines(c, t, stats) {
  const layers = layerPlan(c.box_z, t.firstHeight, c.layer_height).length;
  const raster =
    stats.volume_mm3 /
    (t.width *
      c.layer_height *
      Math.max(t.width, Math.min(c.box_x, c.box_y) / 6));
  return Math.ceil(2 * layers + 2 * raster + stats.triangles * 2);
}
