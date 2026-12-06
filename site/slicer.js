import {
  validateSettings,
  filamentArea,
  layerPlan,
  toolpaths,
} from "./toolpaths.js";
function templateCheck(text, c) {
  // Arbitrary macros can change the coordinate system behind the validator.
  for (const line of text.split(/\r?\n/)) {
    const code = line.split(";")[0].trim().toUpperCase();
    if (!code) continue;
    if (/NAN|INFINITY/.test(code)) throw Error("Nonfinite template value");
    if (/^(G0?0|G0?1)\s/.test(code)) {
      const tokens = code.split(/\s+/).slice(1);
      for (const token of tokens) {
        if (!/^[XYEFZ][-+]?(\d+\.?\d*|\.\d+)$/.test(token))
          throw Error("Uncheckable template move");
        const axis = token[0],
          v = Number(token.slice(1)),
          span = axis === "X" ? c.box_x : c.box_y;
        if (
          (axis === "X" || axis === "Y") &&
          (v < (220 - span) / 2 || v > (220 + span) / 2)
        )
          throw Error("Template travel outside part bounds");
        if (axis === "Z" || axis === "E")
          throw Error(
            "Use the generated layer and extrusion moves for a checked file.",
          );
      }
    } else if (
      !/^(G21|G90|G28|G29|G92 E0|M83|M84|M107|M400)$/.test(code) &&
      !/^(M104|M109|M140|M190|M106) S\d+(\.\d+)?$/.test(code)
    )
      throw Error("Cannot verify template command " + code);
  }
}
export function slice(md, mesh, c, t, start, end, progress = () => {}) {
  validateSettings(c, t);
  templateCheck(start, c);
  templateCheck(end, c);
  if (!start.trim() || !end.trim()) throw Error("Both templates are required.");
  const body = new md.Manifold(new md.Mesh(mesh));
  let previous = null;
  try {
    if (body.status() !== "NoError") throw Error("Invalid slicing mesh.");
    const volume = body.volume(),
      layers = layerPlan(c.box_z, t.firstHeight, c.layer_height);
    const d = t.precision,
      dx = (220 - c.box_x) / 2,
      dy = (220 - c.box_y) / 2;
    const chunks = [start.trimEnd() + "\nG21\nG90\nM83\n"],
      paths = [],
      overhang = [];
    let filament = 0,
      seconds = 0,
      last = null,
      z = 0,
      previousZ = 0,
      checks = true,
      totalLines = 0;
    for (let i = 0; i < layers.length; i++) {
      const h = layers[i];
      z += h;
      const emittedZ = Number(z.toFixed(d));
      checks &&= emittedZ >= previousZ;
      previousZ = emittedZ;
      const region = body.slice(z - h / 2);
      try {
        if (previous) {
          const expanded = previous.offset(h, "Round");
          try {
            const unsupported = region.subtract(expanded);
            try {
              overhang.push(unsupported.area());
            } finally {
              unsupported.delete();
            }
          } finally {
            expanded.delete();
          }
        } else overhang.push(0);
        const lines = ["; layer " + (i + 1), "G0 Z" + emittedZ + " F600"],
          segments = [];
        const speed = i ? t.speed : t.firstSpeed;
        for (const { points, kind } of toolpaths(region, t, i % 2, last)) {
          const coords = points.map(([x, y]) => [
            Number((x + dx).toFixed(d)),
            Number((y + dy).toFixed(d)),
          ]);
          for (const [x, y] of coords)
            checks &&=
              Number.isFinite(x + y) &&
              x >= 0 &&
              y >= 0 &&
              x <= 220 &&
              y <= 220 &&
              x >= dx - 1e-5 &&
              x <= dx + c.box_x + 1e-5 &&
              y >= dy - 1e-5 &&
              y <= dy + c.box_y + 1e-5;
          const [x, y] = coords[0],
            jump = last ? Math.hypot(last[0] + dx - x, last[1] + dy - y) : 0;
          const retract = jump >= 2 * t.width && t.retract > 0;
          if (retract)
            lines.push("G1 E-" + t.retract + " F" + 60 * t.retractSpeed);
          lines.push("G0 X" + x + " Y" + y + " F" + 60 * t.travel);
          if (last) segments.push(0, last[0], last[1], x - dx, y - dy);
          seconds += jump / t.travel;
          if (retract) {
            lines.push("G1 E" + t.retract + " F" + 60 * t.retractSpeed);
            seconds += (2 * t.retract) / t.retractSpeed;
          }
          for (let k = 1; k < coords.length; k++) {
            const [a, b] = coords[k - 1],
              [u, v] = coords[k],
              length = Math.hypot(u - a, v - b);
            const e = Number(
              ((length * h * t.width * t.flow) / filamentArea).toFixed(7),
            );
            checks &&= Number.isFinite(e);
            filament += e;
            seconds += length / speed;
            lines.push("G1 X" + u + " Y" + v + " E" + e + " F" + 60 * speed);
            segments.push(kind, a - dx, b - dy, u - dx, v - dy);
          }
          last = points.at(-1);
        }
        totalLines += lines.length;
        paths.push(Float32Array.from(segments));
        chunks.push(new Blob([lines.join("\n") + "\n"]));
      } catch (e) {
        region.delete();
        throw e;
      }
      previous?.delete();
      previous = region;
      progress(i + 1, layers.length);
    }
    chunks.push(end.trimEnd() + "\n");
    const error = (filament * filamentArea) / volume - 1;
    const passed =
      checks &&
      Math.abs(error) <= 0.15 &&
      paths.length === layers.length &&
      Math.abs(z - c.box_z) < 1e-6 &&
      chunks.at(-1).trimEnd() === end.trimEnd();
    return {
      blob: new Blob(chunks, { type: "text/plain" }),
      paths,
      overhang,
      passed,
      error,
      filament,
      seconds,
      mass: (filament * filamentArea * 1.2) / 1000,
      layers: layers.length,
      totalLines,
    };
  } finally {
    previous?.delete();
    body.delete();
  }
}
