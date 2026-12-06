import base from "./icosahedron.json" with { type: "json" };
const cache = new Map();
function template(level) {
  if (cache.has(level)) return cache.get(level);
  let vertices = base.vertices.slice(),
    faces = base.faces;
  for (let k = 0; k < level; k++) {
    const edges = new Map();
    function midpoint(a, b) {
      const key = Math.min(a, b) + "," + Math.max(a, b);
      if (edges.has(key)) return edges.get(key);
      const v = vertices[a].map((x, i) => x + vertices[b][i]),
        length = Math.hypot(...v);
      const idx = vertices.push(v.map((x) => x / length)) - 1;
      edges.set(key, idx);
      return idx;
    }
    faces = faces.flatMap(([a, b, c]) => {
      const u = midpoint(a, b),
        v = midpoint(b, c),
        w = midpoint(c, a);
      return [
        [a, u, w],
        [u, b, v],
        [w, v, c],
        [u, v, w],
      ];
    });
  }
  const result = { vertices, triVerts: Uint32Array.from(faces.flat()) };
  cache.set(level, result);
  return result;
}
function lattice(seed) {
  return Float64Array.from({ length: 216 }, () => {
    let t = (seed = (seed + 0x6d2b79f5) >>> 0);
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 2147483648 - 1;
  });
}
function noise(v, values) {
  const q = v.map((n) => n * 1.8 + 2),
    p = q.map(Math.floor),
    s = q.map((n, i) => {
      const t = n - p[i];
      return t * t * (3 - 2 * t);
    });
  let sum = 0;
  for (let i = 0; i < 2; i++)
    for (let j = 0; j < 2; j++)
      for (let k = 0; k < 2; k++)
        sum +=
          values[(p[0] + i) * 36 + (p[1] + j) * 6 + p[2] + k] *
          (i ? s[0] : 1 - s[0]) *
          (j ? s[1] : 1 - s[1]) *
          (k ? s[2] : 1 - s[2]);
  return sum;
}
function stone(md, c, s, i) {
  const r = s.r[i],
    { vertices, triVerts } = template(r >= 2 ? 3 : 2);
  const values = lattice(c.seed ^ Math.imul(i + 1, 0x9e3779b9));
  const n = vertices.map((v) => noise(v, values)),
    mean = n.reduce((a, b) => a + b, 0) / n.length;
  const scale = Math.max(1, ...n.map((x) => Math.abs(x - mean)));
  const center = [s.x[i], s.y[i], s.z[i]];
  const vertProperties = Float32Array.from(
    vertices.flatMap((v, j) =>
      v.map(
        (x, k) =>
          center[k] + x * r * (1 + (c.shape_noise * (n[j] - mean)) / scale),
      ),
    ),
  );
  return new md.Manifold(new md.Mesh({ numProp: 3, vertProperties, triVerts }));
}
export function geometry(md, c, s, progress = () => {}) {
  const held = [],
    own = (obj) => (held.push(obj), obj);
  try {
    const dims = [c.box_x, c.box_y, c.box_z],
      box = own(md.Manifold.cube(dims)),
      side = c.wall_side_mm,
      floor = c.wall_floor_mm;
    const cavity = own(
      md.Manifold.cube([
        dims[0] - 2 * side,
        dims[1] - 2 * side,
        dims[2] - floor,
      ]),
    );
    const walls = own(box.subtract(own(cavity.translate([side, side, floor]))));
    const stones = [];
    for (let i = 0; i < s.r.length; i++) {
      stones.push(own(stone(md, c, s, i)));
      if (i % 32 === 0)
        progress("Building stone " + (i + 1) + " / " + s.r.length);
    }
    progress("Fusing stones and measuring solid");
    const all = own(md.Manifold.union(stones)),
      bare = own(all.intersect(box)),
      solid = own(own(all.add(walls)).intersect(box));
    const raw = (m) => {
      const g = m.getMesh();
      return {
        numProp: 3,
        vertProperties: g.vertProperties,
        triVerts: g.triVerts,
      };
    };
    const mesh = raw(solid),
      roundtrip = own(new md.Manifold(new md.Mesh(mesh)));
    const components = solid.decompose();
    held.push(...components);
    const volume = roundtrip.volume(),
      fraction = volume / (dims[0] * dims[1] * dims[2]);
    const stats = {
      volume_mm3: volume,
      solid_fraction: fraction,
      porosity: 1 - fraction,
      target_reached: fraction >= c.target_solid_fraction,
      triangles: mesh.triVerts.length / 3,
      watertight: roundtrip.status() === "NoError",
      components: components.filter((m) => m.volume() > 0).length,
      relative_error: fraction / s.stats.expected_material_fraction - 1,
    };
    if (!stats.watertight || stats.components !== 1)
      throw Error(
        "Mesh verification failed: " +
          roundtrip.status() +
          ", " +
          stats.components +
          " material bodies. Reduce shape noise and regenerate.",
      );
    return { mesh, bare: raw(bare), stats };
  } finally {
    for (const obj of held.reverse()) obj.delete();
  }
}
