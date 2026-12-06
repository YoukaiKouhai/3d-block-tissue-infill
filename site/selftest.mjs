import { chromium } from "playwright";
import { preview } from "vite";
const server = await preview({ preview: { host: "127.0.0.1", port: 0 } });
try {
  const browser = await chromium.launch(
    process.env.CHROME_CHANNEL ? { channel: process.env.CHROME_CHANNEL } : {},
  );
  try {
    const page = await browser.newPage();
    const url =
      process.env.STUDIO_URL ||
      "http://127.0.0.1:" +
        server.httpServer.address().port +
        "/3d-block-tissue-infill/";
    const wasm = await page.request.get(url + "web/dist/tissue_core.wasm");
    if (wasm.headers()["content-type"]?.split(";")[0] !== "application/wasm")
      throw Error("Incorrect WASM MIME type");
    await page.goto(url + "?selftest");
    await page.waitForSelector('[data-passed="true"]', { timeout: 180000 });
    console.log(await page.locator("#status").innerText());
    await page.goto(url);
    await page.waitForSelector("#digest:not(:empty)", { state: "attached" });
    const expected =
      "98e24782856918aa2ee89b5111a52cead7cb5fe92916b60f86a45febe9dd2e93";
    const actual = await page.locator("#digest").textContent();
    if (actual !== expected)
      throw Error(
        "Default preview differs from the native Python binding: " + actual,
      );
    await page.locator("#scene canvas").waitFor();
    console.log("Default preview", actual);
    await page.locator("#layer").fill("2");
    if (!(await page.locator("#cut").innerText()).includes("0.40 mm"))
      throw Error("Layer control failed");
    await page.waitForSelector("#exportSTL:enabled", { timeout: 90000 });
    await page.locator("#hideWalls").check();
    const file = page.waitForEvent("download");
    await page.locator("#exportSTL").click();
    if (!(await file).suggestedFilename().endsWith("_seed42.stl"))
      throw Error("STL download failed");
    console.log(await page.locator("#meshStatus").textContent());
    await page.locator("#sliceNow").click();
    await page.waitForSelector("#gcode:enabled", { timeout: 90000 });
    if (
      !(await page.locator("#sliceReport").innerText()).includes(
        "Self-check passed",
      )
    )
      throw Error("Missing slice verification");
    await page.locator("#pathLayer").fill("2");
    const output = page.waitForEvent("download");
    await page.locator("#gcode").click();
    const downloaded = await output;
    if (
      !downloaded.suggestedFilename().endsWith("_seed42.gcode") ||
      (await downloaded.failure())
    )
      throw Error("G-code export failed");
    console.log(await page.locator("#sliceReport").innerText());
    await page.locator("#printer").selectOption("x1c");
    if (await page.locator("#gcode").isVisible())
      throw Error("Bambu G-code must be hidden");
  } finally {
    await browser.close();
  }
} finally {
  await server.close();
}
