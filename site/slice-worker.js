import { runtime } from "./runtime.js";
import { slice } from "./slicer.js";
self.onmessage = async ({ data: { mesh, config, settings, start, end } }) => {
  try {
    const md = await runtime(),
      result = slice(md, mesh, config, settings, start, end, (layer, count) =>
        postMessage({ layer, count }),
      );
    postMessage(
      result,
      result.paths.map((a) => a.buffer),
    );
  } catch (e) {
    postMessage({ error: String(e) });
  }
};
