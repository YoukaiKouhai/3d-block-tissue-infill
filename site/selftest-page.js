import cases from "../tests/fixtures/stone_hashes.json";
import { packingJob, stoneHash } from "./worker-client.js";
export async function selftest() {
  const log = document.querySelector("#status");
  log.textContent = "";
  for (const { config, sha256 } of cases) {
    const actual = await stoneHash(await packingJob(config).result);
    log.textContent += config.seed + "  " + actual + "\n";
    if (actual !== sha256) throw Error("Hash mismatch for seed " + config.seed);
  }
  log.dataset.passed = "true";
}
