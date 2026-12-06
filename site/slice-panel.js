import { settings, estimatedLines, validateSettings } from "./toolpaths.js";
import { download, filename } from "./mesh-panel.js";
import startTemplate from "../templates/start.gcode?raw";
import endTemplate from "../templates/end.gcode?raw";
const labels = {
  width: "Line width (mm)",
  perimeters: "Perimeters (1 or 2)",
  firstHeight: "First layer (mm)",
  firstSpeed: "First layer speed (mm/s)",
  speed: "Print speed (mm/s)",
  travel: "Travel speed (mm/s)",
  retract: "Retraction (mm)",
  retractSpeed: "Retraction speed (mm/s)",
  flow: "Flow multiplier",
  nozzle: "Nozzle temperature (°C)",
  bed: "Bed temperature (°C)",
  tolerance: "Simplification (mm)",
  precision: "Coordinate decimals (3 or 5)",
};
export function slicePanel() {
  const el = (id) => document.getElementById(id);
  let job, model, result;
  const panel = el("slicing"),
    report = el("sliceReport"),
    button = el("gcode"),
    canvas = el("paths");
  for (const [key, v] of Object.entries(settings)) {
    const label = document.createElement("label"),
      input = document.createElement("input");
    label.textContent = labels[key];
    Object.assign(input, {
      type: "number",
      value: v,
      step: "any",
      id: "slice-" + key,
    });
    label.append(input);
    el("sliceSettings").append(label);
  }
  el("startCode").value = startTemplate;
  el("endCode").value = endTemplate;
  function clear() {
    job?.terminate();
    job = null;
    result = null;
    button.disabled = true;
    el("cancelSlice").disabled = true;
    el("inspect").hidden = true;
    report.textContent = "Build and check toolpaths to enable download.";
  }
  function printer() {
    clear();
    const ender = el("printer").value === "ender3v3se";
    panel.hidden = !ender;
    el("bambuNote").hidden = ender;
    el("sliceNow").disabled =
      !model || model.config.printer !== el("printer").value;
  }
  el("printer").addEventListener("change", printer);
  window.addEventListener("mesh-reset", () => {
    model = null;
    printer();
  });
  window.addEventListener("mesh-ready", (e) => {
    model = e.detail;
    printer();
  });
  el("sliceOptions").addEventListener("input", clear);
  for (const [key, commands] of [
    ["nozzle", ["M109"]],
    ["bed", ["M140", "M190"]],
  ]) {
    el("slice-" + key).addEventListener("input", () => {
      for (const cmd of commands)
        el("startCode").value = el("startCode").value.replace(
          new RegExp("^(" + cmd + "\\s+S)[\\d.]+", "gm"),
          (_, p) => p + el("slice-" + key).value,
        );
    });
  }
  const options = () =>
    Object.fromEntries(
      Object.keys(settings).map((k) => [k, el("slice-" + k).valueAsNumber]),
    );
  function draw() {
    if (!result) return;
    const idx = el("pathLayer").value - 1,
      c = model.config,
      ctx = canvas.getContext("2d");
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    const scale = Math.min(
      (canvas.width - 12) / c.box_x,
      (canvas.height - 12) / c.box_y,
    );
    const data = result.paths[idx],
      colors = ["#a7acb4", "#276454", "#cd734e"];
    for (let j = 0; j < data.length; j += 5) {
      ctx.strokeStyle = colors[data[j]];
      ctx.beginPath();
      ctx.moveTo(
        6 + scale * data[j + 1],
        canvas.height - 6 - scale * data[j + 2],
      );
      ctx.lineTo(
        6 + scale * data[j + 3],
        canvas.height - 6 - scale * data[j + 4],
      );
      ctx.stroke();
    }
    el("layerReport").textContent =
      "Layer " +
      (idx + 1) +
      " · unsupported " +
      result.overhang[idx].toFixed(2) +
      " mm²";
  }
  el("pathLayer").oninput = draw;
  el("sliceNow").onclick = () => {
    clear();
    const { config, mesh, stats } = model,
      t = options();
    try {
      validateSettings(config, t);
    } catch (e) {
      report.textContent = e.message;
      return;
    }
    const count = estimatedLines(config, t, stats);
    if (count > 2e6 && !el("largeSlice").checked) {
      report.textContent =
        "Estimated " +
        count.toLocaleString() +
        " lines. Reduce block size, increase simplification, or use 3 decimals for a smaller file. Enable large slices to proceed.";
      return;
    }
    el("cancelSlice").disabled = false;
    job = new Worker(new URL("./slice-worker.js", import.meta.url), {
      type: "module",
    });
    function finish() {
      job?.terminate();
      job = null;
      el("cancelSlice").disabled = true;
    }
    job.onerror = (e) => {
      finish();
      report.textContent = e.message;
    };
    job.onmessage = ({ data }) => {
      if (data.layer) {
        report.textContent =
          "Slicing layer " + data.layer + " of " + data.count;
        return;
      }
      finish();
      if (typeof data.error === "string") {
        report.textContent = "Check failed · " + data.error;
        return;
      }
      result = data;
      button.disabled = !result.passed;
      const affected = data.overhang
        .map((area, i) => ({ area, i }))
        .filter((v) => v.area > 0.0001)
        .sort((a, b) => b.area - a.area);
      report.textContent =
        "Self-check " +
        (data.passed ? "passed" : "failed") +
        " · " +
        data.layers +
        " layers · " +
        data.filament.toFixed(1) +
        " mm filament · " +
        data.mass.toFixed(2) +
        " g TPU (assumed 1.2 g/cm³) · " +
        Math.ceil(data.seconds / 60) +
        " minutes of motion · " +
        (data.blob.size / 1e6).toFixed(2) +
        " MB · deposited volume difference " +
        (100 * data.error).toFixed(1) +
        "%. Unsupported area on " +
        ((100 * affected.length) / data.layers).toFixed(1) +
        "% of layers. Worst layers: " +
        (affected
          .slice(0, 5)
          .map((v) => v.i + 1 + " (" + v.area.toFixed(1) + " mm²)")
          .join(", ") || "none") +
        ".";
      el("marks").replaceChildren(
        ...affected.map((v) => {
          const o = document.createElement("option");
          o.value = v.i + 1;
          return o;
        }),
      );
      el("inspect").hidden = false;
      el("pathLayer").max = data.layers;
      el("pathLayer").value = 1;
      draw();
    };
    report.textContent = "Loading slicer…";
    job.postMessage({
      config,
      mesh,
      settings: t,
      start: el("startCode").value,
      end: el("endCode").value,
    });
  };
  el("cancelSlice").onclick = () => {
    clear();
    report.textContent = "Slicing cancelled.";
  };
  button.onclick = () => {
    if (result?.passed && el("printer").value === "ender3v3se")
      download(result.blob, filename(model.config) + ".gcode");
  };
  printer();
}
