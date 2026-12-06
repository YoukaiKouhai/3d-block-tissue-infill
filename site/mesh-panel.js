const el = (id) => document.getElementById(id);
export function download(blob, name) {
  const url = URL.createObjectURL(blob),
    link = document.createElement("a");
  link.href = url;
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
export function filename(c) {
  return (
    "block_stones_solid_" +
    [c.box_x, c.box_y, c.box_z].join("x") +
    "_seed" +
    c.seed
  );
}
export function meshPanel(show) {
  let snapshot, stones, exact, worker;
  function reset() {
    worker?.terminate();
    worker = null;
    exact = null;
    snapshot = null;
    el("exact").hidden = true;
    el("hideWalls").checked = false;
    el("hideWalls").disabled = el("exportSTL").disabled = true;
    window.dispatchEvent(new Event("mesh-reset"));
  }
  function stop(text) {
    worker?.terminate();
    worker = null;
    el("meshStatus").textContent = text;
    el("buildMesh").disabled = false;
    el("cancelMesh").disabled = true;
  }
  function build() {
    const cfg = snapshot.config;
    el("buildMesh").disabled = true;
    el("cancelMesh").disabled = false;
    el("meshStatus").textContent = "Loading mesh worker…";
    worker = new Worker(new URL("./mesh-worker.js", import.meta.url), {
      type: "module",
    });
    worker.onerror = (e) => stop(e.message);
    worker.onmessage = ({ data }) => {
      if (data.error) {
        stop(data.error);
        return;
      }
      if (data.message) {
        el("meshStatus").textContent = data.message;
        return;
      }
      exact = data;
      const s = exact.stats;
      Object.assign(snapshot.stats, s);
      show(cfg, exact.mesh);
      stop(
        s.triangles.toLocaleString() +
          " triangles · " +
          s.volume_mm3.toFixed(1) +
          " mm³ · " +
          s.components +
          " connected body · watertight · " +
          (100 * s.porosity).toFixed(2) +
          "% porosity · estimate difference " +
          (100 * s.relative_error).toFixed(2) +
          "%" +
          (Math.abs(s.relative_error) > 0.03 ? " (exceeds 3%)" : ""),
      );
      el("buildMesh").disabled = true;
      el("exportSTL").disabled = el("hideWalls").disabled = false;
      for (const dt of el("stats").querySelectorAll("dt"))
        if (dt.textContent === "Measured fraction")
          dt.nextElementSibling.textContent =
            (100 * s.solid_fraction).toFixed(2) +
            "% · target " +
            (s.target_reached ? "reached" : "missed");
      window.dispatchEvent(
        new CustomEvent("mesh-ready", {
          detail: { config: cfg, mesh: exact.mesh, stats: s },
        }),
      );
    };
    worker.postMessage({ config: cfg, result: stones });
  }
  el("cancelMesh").onclick = () => stop("Mesh build cancelled.");
  el("buildMesh").onclick = build;
  el("hideWalls").onchange = () =>
    show(snapshot.config, el("hideWalls").checked ? exact.bare : exact.mesh);
  el("exportSTL").onclick = () =>
    download(exact.stl, filename(snapshot.config) + ".stl");
  return {
    reset,
    prepare(state, result) {
      reset();
      snapshot = state;
      stones = result;
      el("exact").hidden = false;
      stop("Ready to build.");
      const triangles = result.r.reduce(
        (n, r) => n + (r >= 2 ? 1280 : 320),
        24,
      );
      if (triangles <= 250000) build();
    },
  };
}
