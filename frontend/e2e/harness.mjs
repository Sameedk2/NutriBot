// Tiny test harness: named checks, real Chromium, every result recorded so the report can say
// exactly what ran and what it observed.
import { readdirSync, readFileSync, writeFileSync, mkdirSync } from "node:fs";
import path from "node:path";
import { chromium } from "playwright-core";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
export const outDir = path.join(here, "out");
mkdirSync(outDir, { recursive: true });

function chromePath() {
  const root = process.env.PLAYWRIGHT_BROWSERS_PATH ?? "/opt/pw-browsers";
  const dir = readdirSync(root).find((d) => d.startsWith("chromium-"));
  return path.join(root, dir, "chrome-linux", "chrome");
}

export async function launch() {
  return chromium.launch({ executablePath: chromePath(), args: ["--no-sandbox"] });
}

export class Runner {
  constructor(name) {
    this.name = name;
    this.results = [];
  }
  async check(title, fn) {
    const started = Date.now();
    try {
      const note = await fn();
      this.results.push({ title, ok: true, note: note ?? "", ms: Date.now() - started });
      console.log(`  ✓ ${title}${note ? `  (${note})` : ""}`);
    } catch (error) {
      this.results.push({ title, ok: false, error: String(error?.message ?? error).split("\n")[0], ms: Date.now() - started });
      console.log(`  ✗ ${title}\n      ${String(error?.message ?? error).split("\n").slice(0, 3).join("\n      ")}`);
    }
  }
  summary() {
    const failed = this.results.filter((r) => !r.ok);
    writeFileSync(path.join(outDir, `${this.name}.json`), JSON.stringify(this.results, null, 2));
    console.log(`\n${this.name}: ${this.results.length - failed.length}/${this.results.length} checks passed`);
    return failed.length;
  }
}

export function axeSource() {
  return readFileSync(path.resolve(here, "../node_modules/axe-core/axe.min.js"), "utf8");
}

/** Run axe-core in the page; returns serious/critical violations (and moderate ones as notes). */
export async function axe(page, label) {
  await page.waitForTimeout(1600); // let entrance animations finish: axe reads mid-fade colours otherwise
  await page.evaluate(axeSource());
  const result = await page.evaluate(async () => {
    const r = await axe.run(document, { runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "best-practice"] } });
    return r.violations.map((v) => ({ id: v.id, impact: v.impact, help: v.help, nodes: v.nodes.slice(0, 3).map((n) => n.target.join(" ") + " " + (n.any[0]?.message ?? "")) }));
  });
  const bad = result.filter((v) => v.impact === "serious" || v.impact === "critical" || v.impact === "moderate");
  if (bad.length) throw new Error(`axe (${label}): ` + bad.map((v) => `${v.id}[${v.impact}] ${v.nodes.join(" | ")}`).join("; "));
  return `axe clean${result.length ? `, ${result.length} minor` : ""}`;
}

/** Complete the onboarding form as a real person would. Leaves the page on /today. */
export async function onboard(page, { goal = "Lose fat", weight = "78", target = "72" } = {}) {
  await page.waitForURL(/\/welcome$/, { timeout: 15000 });
  await page.getByRole("heading", { name: /Welcome/ }).waitFor();
  await page.getByRole("radio", { name: "Female" }).check();
  await page.getByLabel("Date of birth").fill("1992-04-10");
  await page.getByLabel("Height").fill("165");
  await page.getByLabel("Weight", { exact: true }).fill(weight);
  await page.getByLabel(/^Target weight/).fill(target);
  await page.getByRole("radio", { name: goal }).check();
  await page.getByLabel("How active are you?").selectOption("moderate");
  await page.getByLabel("Time zone").selectOption("Asia/Kolkata");
  await page.getByRole("region", { name: "Your recommended targets" }).or(page.getByLabel("Your recommended targets")).getByText("kcal").first().waitFor();
  await page.getByRole("button", { name: "Set my targets" }).click();
  await page.waitForURL(/\/today$/, { timeout: 15000 });
}
