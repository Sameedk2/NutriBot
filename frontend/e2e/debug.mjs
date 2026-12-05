import { launch, outDir } from "./harness.mjs";
import { startStack } from "./stack.mjs";
import path from "node:path";
const stack = await startStack({ mode: "dev" });
const browser = await launch();
const page = await (await browser.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
try {
  await page.goto(stack.origin);
  await page.waitForTimeout(1500);
  for (let i = 0; i < 8; i++) {
    await page.mouse.wheel(0, 500);
    await page.waitForTimeout(400);
    console.log(i, await page.evaluate(() => `${Math.round(scrollY)}/${document.documentElement.scrollHeight} revealed ${document.querySelectorAll("[data-reveal].is-in").length}/${document.querySelectorAll("[data-reveal]").length}`));
  }
  await page.screenshot({ path: path.join(outDir, "debug.png"), fullPage: true });
} finally { await browser.close(); await stack.stop(); }
