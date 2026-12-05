# Browser packing and reproducibility

The browser runs the same C++17 solid packer as the Python extension. Serve the contents of `web/` over HTTP(S), keeping `worker.mjs`, `core.mjs` and `dist/tissue_core.{mjs,wasm}` at their relative paths. Serve modules as JavaScript and WASM as application/wasm. This directory is a worker library suitable for a static GitHub Pages application.

```js
const worker = new Worker(new URL("./worker.mjs", import.meta.url), {type: "module"});
worker.onmessage = ({data}) => {
  if (data.error) throw new Error(data.error);
  const {x, y, z, r, parent_id, anchored_flag, wall_flags, stats} = data.result;
  console.log(x.length, stats.stopping_reason, stats.expected_material_fraction);
};
worker.postMessage({id: 1, config: {seed: 42, box_x: 30, box_y: 30, box_z: 30, r_max: 4}});
```

Direct callers can `await pack(config)` from core.mjs. The four geometric columns are Float64Array. Parent IDs are Int32Array, with -1 for a wall root. Anchor and wall bitmasks are Uint8Array. Bits 0 through 5 mean floor, x-min, x-max, y-min, y-max and lid. The wrapper copies the arrays out of WASM memory before returning, then the worker transfers their buffers. All distances are mm. A pack result contains an estimated material fraction; measured target attainment remains null until mesh verification. Match replies by id and terminate an obsolete worker to cancel an in-flight job.

## Build and check

With Emscripten activated (tested with 4.0.20), CMake and Ninja:

```sh
emcmake cmake -S . -B build/wasm -G Ninja -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=OFF
cmake --build build/wasm --target tissue_wasm
```

Copy both files from build/wasm/dist to web/dist. The compiled files are included. [Emscripten CMake build documentation](https://emscripten.org/docs/compiling/Building-Projects.html)

Build the standalone native probes with `cmake -S . -B build/native -DBUILD_TESTING=ON`, then `cmake --build build/native --config Release`. Run `ctest --test-dir build/native -C Release --output-on-failure` and `python -m benchmarks.parity --native PATH_TO_CORE_FIXTURE` with Node on PATH. For an actual browser test, install playwright and Google Chrome and run `python -m benchmarks.check_worker`.

Native C++, the Python extension, Node/WASM and a Chrome module worker matched all three stored SHA-256 fixtures on Windows x64. Other native toolchains should run these checks. Each hash covers the full insertion-ordered sequence of 38-byte little-endian records: four IEEE binary64 values, a signed int32 parent, and one byte each for anchored and wall flags. Use a zero time budget for bit-identical runs. A real-time deadline intentionally makes the stopping point machine-dependent.

The integer stream is PCG-XSH-RR with uint64 wraparound, multiplier 6364136223846793005 and increment 109. Start at zero, advance once, add the uint32 seed, and advance once before the first output. Convert each uint32 to binary64 by multiplying by 2^-32. Seeds 0, 1 and 4294967295 have twenty-word golden vectors. Lattice jitter uses normalized rejection samples in the unit ball. The core is single threaded, visits hash buckets by integer coordinates, and never traverses the hash table to determine placement order. The old Mulberry32 attachment and void algorithms are retained in Python for reproducing older designs.

## Browser budgets and next rendering step

The WASM heap grows up to 512 MiB. Each ranking pass keeps at most 32,768 candidates and regenerates the same lattice from its class seed on the next pass. Default limits are 20,000 stones and four million estimated input triangles. For interactive previews start around 500 stones and 250,000 triangles, report budget stops, and increase after measuring browser memory and frame time. Optional pore analysis budgets its voxel mask and BFS queue together at five bytes per cell (32 MiB default). The future mesher, transferred arrays and GPU buffers need additional memory.

For a fast preview, transfer stone arrays to Three.js and instance low-resolution spheres. For the final material geometry, build the noisy stones and wall frame in a worker with manifold-3d WASM, union and clip to the box, then measure volume and check connectivity. Preserve inward-facing pore shells. Transfer indexed vertex/face buffers once and free intermediate WASM objects. Use a z-up orbit camera and move a clipping plane to layer × layer height for layers 1 through floor(height / layer height). Stencil-cap the plane so cut stones appear solid and pores stay empty. The browser mesh and viewer are planned work. [Manifold](https://github.com/elalish/manifold) · [Three.js clipping example](https://threejs.org/examples/webgl_clipping_stencil.html)
