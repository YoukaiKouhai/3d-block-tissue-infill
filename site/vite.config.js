import { cpSync, mkdirSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { defineConfig } from "vite";
const local = (path) => fileURLToPath(new URL(path, import.meta.url));
mkdirSync(local("./.public"), { recursive: true });
cpSync(local("../web"), local("./.public/web"), { recursive: true });
mkdirSync(local("./.public/manifold"), { recursive: true });
for (const file of ["manifold.js", "manifold.wasm"])
  cpSync(
    local("./node_modules/manifold-3d/" + file),
    local("./.public/manifold/" + file),
  );
export default defineConfig({
  base: "/3d-block-tissue-infill/",
  publicDir: ".public",
});
