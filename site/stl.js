export function binarySTL({ vertProperties: v, triVerts: f }) {
  const bytes = new ArrayBuffer(84 + (50 * f.length) / 3),
    view = new DataView(bytes);
  view.setUint32(80, f.length / 3, true);
  let pos = 84;
  const write = (x) => {
    view.setFloat32(pos, x, true);
    pos += 4;
  };
  for (let i = 0; i < f.length; i += 3) {
    const [a, b, c] = [0, 1, 2].map((j) =>
      v.subarray(3 * f[i + j], 3 * f[i + j] + 3),
    );
    const u = b.map((x, k) => x - a[k]),
      w = c.map((x, k) => x - a[k]);
    const n = [
        u[1] * w[2] - u[2] * w[1],
        u[2] * w[0] - u[0] * w[2],
        u[0] * w[1] - u[1] * w[0],
      ],
      len = Math.hypot(...n) || 1;
    n.forEach((x) => write(x / len));
    for (const p of [a, b, c]) p.forEach(write);
    pos += 2;
  }
  return new Blob([bytes], { type: "model/stl" });
}
