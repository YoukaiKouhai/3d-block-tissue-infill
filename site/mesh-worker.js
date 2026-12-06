import { runtime } from "./runtime.js";
import { geometry } from "./geometry.js";
import { binarySTL } from "./stl.js";
self.onmessage = async ({ data: { config, result } }) => {
  try {
    const md = await runtime(),
      packed = geometry(md, config, result, (message) =>
        postMessage({ message }),
      );
    const stl = binarySTL(packed.mesh);
    postMessage(
      { ...packed, stl },
      [packed.mesh, packed.bare].flatMap((g) => [
        g.vertProperties.buffer,
        g.triVerts.buffer,
      ]),
    );
  } catch (e) {
    postMessage({ error: String(e) });
  }
};
