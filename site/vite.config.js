import { cpSync, mkdirSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { defineConfig } from "vite";
const local = (path) => fileURLToPath(new URL(path, import.meta.url));
mkdirSync(local("./.public"), { recursive: true });
cpSync(local("../web"), local("./.public/web"), { recursive: true });
export default defineConfig({
  base: "/3d-block-tissue-infill/",
  publicDir: ".public",
});
