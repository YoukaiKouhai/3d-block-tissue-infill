import { fields, defaults, beds, encode, decode, validate } from "./config.js";
import { packingJob, stoneHash } from "./worker-client.js";
import { preview } from "./preview.js";
import { meshPanel } from "./mesh-panel.js";
import { slicePanel } from "./slice-panel.js";
const el = (id) => document.getElementById(id);
const status = (text) => {
  el("status").textContent = text;
};
if (new URLSearchParams(location.search).has("selftest")) {
  import("./selftest-page.js")
    .then((m) => m.selftest())
    .catch((error) => status(error.message));
} else {
  start();
}
function start() {
  let display, job, snapshot;
  slicePanel();
  const exact = meshPanel((c, g) => display?.exact(c, g));
  const form = el("controls");
  for (const [key, [name, , min, max]] of Object.entries(fields)) {
    const label = document.createElement("label");
    label.textContent = name;
    const input = document.createElement("input");
    Object.assign(input, {
      id: key,
      type: "number",
      min,
      max,
      step: key.startsWith("max_") ? "1" : "any",
      required: true,
    });
    label.append(input);
    if (["target_solid_fraction", "shape_noise", "overlap_max"].includes(key)) {
      const range = document.createElement("input");
      Object.assign(range, { type: "range", min, max, step: 0.01 });
      range.setAttribute("aria-label", name + " slider");
      range.oninput = () => {
        input.value = range.value;
      };
      input.oninput = () => {
        range.value = input.value;
      };
      label.append(range);
    } else {
      label.htmlFor = key;
    }
    el(Object.keys(fields).indexOf(key) < 9 ? "basic" : "advanced").append(
      label,
    );
  }
  function populate(c) {
    for (const [key, value] of Object.entries(c)) {
      if (key === "pore_check") el(key).checked = Boolean(value);
      else {
        el(key).value = value;
        el(key).oninput?.();
      }
    }
  }
  function config() {
    const c = {};
    for (const key of Object.keys(defaults)) {
      const input = el(key);
      c[key] =
        key === "printer"
          ? input.value
          : key === "pore_check"
            ? Number(input.checked)
            : Number(input.value);
    }
    return c;
  }
  function layer() {
    if (!snapshot) return;
    const z = Number(el("layer").value) * snapshot.config.layer_height;
    el("cut").textContent =
      el("layer").value +
      " / " +
      el("layer").max +
      " · " +
      z.toFixed(2) +
      " mm";
    display?.layer(z);
  }
  function clampBed() {
    const bed = beds[el("printer").value];
    if (!bed) return;
    const notes = [];
    ["box_x", "box_y", "box_z"].forEach((k, i) => {
      el(k).max = bed[i];
      if (Number(el(k).value) > bed[i]) {
        el(k).value = bed[i];
        notes.push(fields[k][0] + " clamped to " + bed[i] + ".");
      }
    });
    return notes.join(" ");
  }
  async function run() {
    job?.cancel();
    job = null;
    el("cancel").disabled = true;
    document.querySelector("progress").hidden = true;
    el("message").textContent = clampBed() || "";
    if (!form.reportValidity()) return;
    const c = config();
    try {
      validate(c);
    } catch (e) {
      el("message").textContent = e.message;
      return;
    }
    exact.reset();
    const current = packingJob(c);
    job = current;
    const started = performance.now();
    el("cancel").disabled = false;
    document.querySelector("progress").hidden = false;
    status("Packing seed " + c.seed + "…");
    try {
      const result = await current.result;
      const hash = await stoneHash(result);
      if (job !== current) return;
      const s = result.stats;
      snapshot = { config: c, stats: s, sha256: hash };
      history.replaceState(null, "", "#" + encode(c));
      if (!display) {
        try {
          display = preview(el("scene"));
        } catch (e) {
          el("scene").textContent = "3D preview unavailable: " + e.message;
        }
      }
      el("layer").max = Math.floor(c.box_z / c.layer_height);
      el("layer").value = el("layer").max;
      display?.show(c, result);
      layer();
      const pct = (n) => (100 * n).toFixed(2) + "%";
      const rows = {
        Stones: result.r.length,
        "Estimated solid": pct(s.expected_material_fraction),
        "Estimated porosity": pct(1 - s.expected_material_fraction),
        "Target solid": pct(c.target_solid_fraction),
        "Measured fraction": "Awaiting exact mesh",
        "Large stones anchored":
          s.anchored_large_fraction == null
            ? "No large stones"
            : pct(s.anchored_large_fraction),
        "Packing stop": s.stopping_reason,
        "Effective minimum radius": s.effective_r_min.toFixed(3) + " mm",
        Elapsed: ((performance.now() - started) / 1000).toFixed(2) + " s",
      };
      el("stats").replaceChildren();
      for (const [name, value] of Object.entries(rows)) {
        const cell = document.createElement("div"),
          dt = document.createElement("dt"),
          dd = document.createElement("dd");
        dt.textContent = name;
        dd.textContent = value;
        cell.append(dt, dd);
        el("stats").append(cell);
      }
      el("warnings").replaceChildren(
        ...s.warnings.map((w) => {
          const li = document.createElement("li");
          li.textContent = w;
          return li;
        }),
      );
      el("digest").textContent = hash;
      el("share").disabled = el("download").disabled = false;
      el("raise").hidden = !["max_stones", "max_triangles_estimate"].includes(
        s.stopping_reason,
      );
      status("Preview for seed " + c.seed + " · nominal spheres");
      exact.prepare(snapshot, result);
    } catch (e) {
      if (job === current) status(e.message);
    } finally {
      if (job === current) {
        job = null;
        el("cancel").disabled = true;
        document.querySelector("progress").hidden = true;
      }
    }
  }
  el("printer").onchange = () => {
    el("message").textContent = clampBed() || "";
  };
  for (const k of ["box_x", "box_y", "box_z"])
    el(k).onchange = el("printer").onchange;
  el("layer").oninput = layer;
  el("next").onclick = () => {
    el("seed").value = (Number(el("seed").value) + 1) >>> 0;
    run();
  };
  el("random").onclick = () => {
    el("seed").value = crypto.getRandomValues(new Uint32Array(1))[0];
    run();
  };
  el("raise").onclick = () => {
    populate({
      ...snapshot.config,
      max_stones: Math.min(1000000, 2 * snapshot.config.max_stones),
      max_triangles_estimate: Math.min(
        2147483647,
        2 * snapshot.config.max_triangles_estimate,
      ),
    });
    run();
  };
  el("share").onclick = async () => {
    try {
      await navigator.clipboard.writeText(location.href);
      status("Design link copied.");
    } catch {
      status("Copy the design link from the address bar.");
    }
  };
  el("download").onclick = () => {
    const url = URL.createObjectURL(
      new Blob([JSON.stringify(snapshot, null, 2)], {
        type: "application/json",
      }),
    );
    const a = document.createElement("a");
    a.href = url;
    a.download = "config.json";
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  };
  el("cancel").onclick = () => job?.cancel();
  form.onsubmit = (e) => {
    e.preventDefault();
    run();
  };
  function restore() {
    populate(decode(location.hash));
    run();
  }
  window.addEventListener("hashchange", restore);
  restore();
}
