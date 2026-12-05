import createModule from "./dist/tissue_core.mjs";
let runtime;

/** Load WASM once per worker; return independently owned typed arrays in mm. */
export async function pack(config = {}) {
  const cfg = {...config};
  const beds = {h2d:[325,320,325],x1c:[256,256,256],ender3v3se:[220,220,250]};
  const bed = beds[cfg.printer ?? "ender3v3se"];
  if (!bed || ["box_x","box_y","box_z"].some((k,i)=>(cfg[k] ?? 101.6)>bed[i]))
    throw new RangeError("Part exceeds printer envelope or unknown printer");
  if ((cfg.mode ?? "stones_solid") !== "stones_solid" || cfg.boundary)
    throw new RangeError("WASM pack requires a rectangular stones_solid block");
  for (const k of ["seed","max_stones","max_spheres","max_triangles_estimate","pore_memory_mib","pore_check"]) {
    if (cfg[k] !== undefined && (!Number.isInteger(cfg[k]) || cfg[k] < (k==="max_spheres"?-1:0) ||
        cfg[k] > (k==="seed"?0xffffffff:0x7fffffff))) throw new RangeError("Invalid "+k);
  }
  if (cfg.max_spheres !== undefined && cfg.max_spheres!==-1)
    cfg.max_stones=Math.min(cfg.max_stones ?? 20000,cfg.max_spheres);
  runtime ??= createModule();
  return (await runtime).pack(cfg);
}
