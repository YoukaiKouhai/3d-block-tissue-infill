export function packingJob(config) {
  const worker = new Worker(import.meta.env.BASE_URL + "web/worker.mjs", {
    type: "module",
  });
  let rejectJob;
  const result = new Promise((resolve, reject) => {
    rejectJob = reject;
    worker.onmessage = ({ data }) =>
      data.error ? reject(Error(data.error)) : resolve(data.result);
    worker.onerror = (e) =>
      reject(Error(e.message || "Packing worker failed."));
    worker.postMessage({ id: 1, config });
  }).finally(() => worker.terminate());
  return {
    result,
    cancel() {
      worker.terminate();
      rejectJob(new DOMException("Packing cancelled.", "AbortError"));
    },
  };
}
export async function stoneHash(stones) {
  const view = new DataView(new ArrayBuffer(38 * stones.r.length));
  for (let i = 0; i < stones.r.length; i++) {
    let off = 38 * i;
    for (const key of ["x", "y", "z", "r"]) {
      view.setFloat64(off, stones[key][i], true);
      off += 8;
    }
    view.setInt32(off, stones.parent_id[i], true);
    view.setUint8(off + 4, stones.anchored_flag[i]);
    view.setUint8(off + 5, stones.wall_flags[i]);
  }
  const bytes = new Uint8Array(
    await crypto.subtle.digest("SHA-256", view.buffer),
  );
  return Array.from(bytes, (v) => v.toString(16).padStart(2, "0")).join("");
}
