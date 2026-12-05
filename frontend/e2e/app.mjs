// The whole product in a real browser against the real API (dev stack, fake Google).
//   node e2e/app.mjs
import assert from "node:assert/strict";
import path from "node:path";
import { axe, launch, outDir, Runner } from "./harness.mjs";
import { startStack } from "./stack.mjs";

const stack = await startStack({ mode: "dev" });
const browser = await launch();
const run = new Runner("app-dev");
const O = stack.origin;
const issues = [];
const VIEWPORTS = [
  { name: "390", width: 390, height: 844 },
  { name: "768", width: 768, height: 1024 },
  { name: "1440", width: 1440, height: 900 },
];

const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, ignoreHTTPSErrors: true });
const page = await ctx.newPage();
page.on("pageerror", (e) => issues.push(`pageerror: ${e.message}`));
page.on("console", (m) => m.type() === "error" && !/Failed to load resource/.test(m.text()) && issues.push(`console: ${m.text()}`));
page.on("response", (r) => {
  if (r.url().includes("/api/") && r.status() >= 500) issues.push(`5xx: ${r.status()} ${r.url()}`);
});

/** Screens at three widths: no horizontal overflow, axe clean at desktop, screenshot for review. */
async function audit(name, { settle = 1700 } = {}) {
  for (const vp of VIEWPORTS) {
    await page.setViewportSize({ width: vp.width, height: vp.height });
    await page.waitForTimeout(vp.name === "1440" ? settle : 600);
    const overflow = await page.evaluate(() => {
      const de = document.documentElement;
      const wide = [...document.querySelectorAll("body *")]
        .filter((el) => el.getBoundingClientRect().right > de.clientWidth + 1 && getComputedStyle(el).position !== "fixed")
        .slice(0, 3)
        .map((el) => `${el.tagName.toLowerCase()}.${String(el.className).slice(0, 30)}`);
      return { over: de.scrollWidth - de.clientWidth, wide };
    });
    assert.ok(overflow.over <= 1, `${name} @${vp.name}: page scrolls sideways by ${overflow.over}px (${overflow.wide.join(", ")})`);
    // Scroll through so below-the-fold sections reveal themselves, as they would for a person.
    await page.evaluate(async () => {
      for (let y = 0; y < document.documentElement.scrollHeight; y += window.innerHeight * 0.6) {
        window.scrollTo({ top: y, behavior: "instant" });
        await new Promise((r) => setTimeout(r, 250));
      }
      window.scrollTo({ top: 0, behavior: "instant" });
      await new Promise((r) => setTimeout(r, 900));
    });
    await page.screenshot({ path: path.join(outDir, `app-${name}-${vp.name}.png`), fullPage: true });
  }
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.waitForTimeout(200);
  return axe(page, name);
}

// Big numbers count up on screen; the screen-reader copy always holds the final value.
const kcalText = async (locator) => {
  const final = locator.first().locator(".sr-only");
  const text = (await final.count()) ? await final.first().textContent() : await locator.first().innerText();
  return Number(text.replace(/[^0-9]/g, ""));
};

try {
  console.log(`\nApp checks (dev, ${O})`);

  await run.check("landing: hero plate is interactive, CTAs lead to register and sign in", async () => {
    await page.goto(O);
    await page.getByRole("heading", { name: "Your plate, counted properly." }).waitFor();
    await page.getByText("Moong dal, cooked").waitFor();
    await page.getByRole("button", { name: "Carbs: show details" }).click();
    await page.getByText("Roti, plain").waitFor();
    assert.equal(await page.getByRole("button", { name: "Carbs: show details" }).getAttribute("aria-pressed"), "true");
    // 1 piece = 40 g of roti at 297 kcal / 100 g = 119 kcal (computed from the library row)
    await page.getByText("119 kcal").waitFor();
    return await audit("landing");
  });
  await run.check("landing: Create your account goes to /register", async () => {
    await page.getByRole("link", { name: "Create your account" }).click();
    await page.waitForURL(/\/register$/);
  });

  await run.check("sign in with Google, then onboarding shows the plate answering live", async () => {
    await page.goto(`${O}/login`);
    await page.getByRole("button", { name: "Continue with Google" }).click();
    await page.getByRole("button", { name: /Alice Example/ }).click();
    await page.waitForURL(/\/welcome$/);
    await page.getByRole("button", { name: "Set my targets" }).waitFor();
    assert.equal(await page.getByRole("button", { name: "Set my targets" }).isDisabled(), true, "submit should wait for answers");
    await page.getByRole("radio", { name: "Female" }).check();
    await page.getByLabel("Date of birth").fill("1992-04-10");
    await page.getByLabel("Height").fill("165");
    await page.getByLabel("Weight", { exact: true }).fill("78");
    await page.getByLabel(/^Target weight/).fill("72");
    await page.getByRole("radio", { name: "Lose fat" }).check();
    await page.getByLabel("How active are you?").selectOption("moderate");
    await page.getByLabel("Time zone").selectOption("Asia/Kolkata");
    const preview = page.getByLabel("Your recommended targets");
    await preview.getByText("Daily energy").waitFor();
    const lose = await kcalText(preview.locator(".preview__big .num"));
    assert.ok(lose > 1000 && lose < 3500, `implausible target ${lose}`);
    await page.getByRole("radio", { name: "Build muscle" }).check();
    await page.waitForFunction((prev) => {
      const el = document.querySelector(".preview__big .num");
      return el && Number(el.textContent.replace(/\D/g, "")) !== prev;
    }, lose);
    const gain = await kcalText(preview.locator(".preview__big .num"));
    assert.ok(gain > lose, `muscle gain (${gain}) should target more energy than fat loss (${lose})`);
    await page.getByRole("radio", { name: "Lose fat" }).check();
    return await audit("welcome");
  });
  await run.check("onboarding: out-of-range height is held back client-side", async () => {
    await page.getByLabel("Height").fill("20");
    assert.equal(await page.getByRole("button", { name: "Set my targets" }).isDisabled(), true);
    await page.getByLabel("Height").fill("165");
    assert.equal(await page.getByRole("button", { name: "Set my targets" }).isDisabled(), false);
  });
  let startingTarget = 0;
  await run.check("onboarding saves and lands on Today with an empty plate", async () => {
    await page.getByRole("button", { name: "Set my targets" }).click();
    await page.waitForURL(/\/today$/);
    await page.getByRole("heading", { name: "Hello, Alice." }).waitFor();
    await page.getByText("Log your first meal").waitFor();
    const left = await kcalText(page.getByTestId("today-calories").locator(".num"));
    startingTarget = left;
    assert.ok(left > 1000, `nothing eaten yet, so what's left should be the whole target (${left})`);
    return `target ${left} kcal`;
  });
  await run.check("today (empty day): layout, a11y, responsive", async () => audit("today-empty"));
  await run.check("revisiting /welcome with a profile goes to Today", async () => {
    await page.goto(`${O}/welcome`);
    await page.waitForURL(/\/today$/);
  });

  // ------------------------------------------------------------------ diary
  await run.check("diary: add a meal by searching foods; totals come from the server", async () => {
    await page.getByRole("link", { name: "Log your first meal" }).click();
    await page.waitForURL(/\/diary\?add=1/);
    const dlg = page.getByRole("dialog", { name: "Log a meal" });
    await dlg.waitFor();
    await dlg.getByLabel("Search foods").fill("moong");
    await dlg.getByRole("button", { name: /Moong Dal \(cooked\)/ }).click();
    await dlg.getByRole("combobox", { name: /Unit for Moong/ }).selectOption("g");
    await dlg.getByLabel(/Amount of Moong/).fill("200");
    await dlg.getByRole("button", { name: "Save meal" }).click();
    await dlg.waitFor({ state: "hidden" });
    await page.getByText("Moong Dal (cooked)").first().waitFor();
    // 200 g at 94 kcal / 100 g
    await page.getByText("188 kcal").first().waitFor();
    assert.ok(!page.url().includes("add=1"), "add flag should be cleared");
  });
  await run.check("diary: second meal with servings (2 rotis = 80 g = 238 kcal)", async () => {
    await page.getByRole("button", { name: "Add to lunch" }).click();
    const dlg = page.getByRole("dialog", { name: "Log a meal" });
    await dlg.getByLabel("Search foods").fill("roti");
    await dlg.getByRole("button", { name: /Roti \/ Chapati \(plain\)/ }).click();
    await dlg.getByLabel(/Amount of Roti/).fill("2");
    await dlg.getByRole("button", { name: "Save meal" }).click();
    await dlg.waitFor({ state: "hidden" });
    await page.getByText("238 kcal").first().waitFor();
    const total = page.locator(".sum__item--big .num");
    await page.waitForFunction(() => document.querySelector(".sum__item--big .num")?.textContent === "426");
    assert.equal(await total.innerText(), "426");
  });
  await run.check("diary: empty food search says so and nothing is saved without a food", async () => {
    await page.getByRole("button", { name: "Add to dinner" }).click();
    const dlg = page.getByRole("dialog", { name: "Log a meal" });
    await dlg.getByLabel("Search foods").fill("zzzzqqqq");
    await dlg.getByText(/Nothing matches/).waitFor();
    await dlg.getByRole("button", { name: "Save meal" }).click();
    await dlg.getByRole("alert").filter({ hasText: "Add at least one food" }).waitFor();
    await page.keyboard.press("Escape");
    await dlg.waitFor({ state: "hidden" });
  });
  await run.check("diary: edit a meal (quantity) and the totals follow", async () => {
    await page.getByRole("button", { name: /^Edit lunch: Roti/ }).click();
    const dlg = page.getByRole("dialog", { name: "Edit meal" });
    await dlg.getByLabel(/Amount of Roti/).fill("60");
    await dlg.getByRole("button", { name: "Save changes" }).click();
    await dlg.waitFor({ state: "hidden" });
    await page.getByText("178 kcal").first().waitFor(); // 60 g * 297 / 100 = 178.2
    await page.waitForFunction(() => document.querySelector(".sum__item--big .num")?.textContent === "366");
  });
  await run.check("diary: water quick-add, custom amount, validation, remove", async () => {
    await page.getByRole("button", { name: "+ 250 ml" }).click();
    await page.getByRole("button", { name: "+ 500 ml" }).click();
    await page.getByText("750 ml").first().waitFor();
    await page.getByLabel("Other amount in millilitres").fill("abc");
    await page.getByRole("button", { name: "Add", exact: true }).last().click();
    await page.getByRole("alert").filter({ hasText: "whole millilitres" }).waitFor();
    await page.getByLabel("Other amount in millilitres").fill("300");
    await page.getByRole("button", { name: "Add", exact: true }).last().click();
    await page.getByText("1.1 L").first().waitFor(); // 1050 ml
    await page.getByRole("button", { name: /^Remove 300 ml/ }).click();
    await page.getByText("750 ml").first().waitFor();
  });
  await run.check("diary: yesterday is empty, can log there, and the next-day button stops at today", async () => {
    await page.getByRole("button", { name: "Previous day" }).click();
    await page.getByText("Yesterday", { exact: true }).first().waitFor();
    await page.getByText("A clean page.").waitFor();
    await page.getByRole("button", { name: "Log a meal" }).click();
    const dlg = page.getByRole("dialog", { name: "Log a meal" });
    await dlg.getByLabel("Search foods").fill("idli");
    await dlg.getByRole("button", { name: /^Idli/ }).first().click();
    await dlg.getByLabel(/Amount of Idli/).fill("3");
    await dlg.getByRole("button", { name: "Save meal" }).click();
    await dlg.waitFor({ state: "hidden" });
    await page.getByText("Idli").first().waitFor();
    await page.getByRole("button", { name: "Next day" }).click();
    await page.waitForFunction(() => document.querySelector('button[aria-label="Next day"]')?.disabled === true, null, { timeout: 10000 });
    await page.getByText("Moong Dal (cooked)").first().waitFor();
  });
  await run.check("diary: full screen audit (responsive + axe)", async () => audit("diary"));
  await run.check("diary: delete a meal asks first, then removes it", async () => {
    await page.getByRole("button", { name: /^Delete lunch: Roti/ }).click();
    const dlg = page.getByRole("dialog", { name: "Delete this meal?" });
    await dlg.getByRole("button", { name: "Keep it" }).click();
    await dlg.waitFor({ state: "hidden" });
    await page.getByText("Roti / Chapati (plain)").first().waitFor();
    await page.getByRole("button", { name: /^Delete lunch: Roti/ }).click();
    await dlg.getByRole("button", { name: "Delete meal" }).click();
    await page.getByText("Meal deleted").waitFor();
    await page.getByText("Roti / Chapati (plain)").waitFor({ state: "detached" });
  });

  // ------------------------------------------------------------------ today with data
  await run.check("today with data: plate, water, week and left-over calories reflect the diary", async () => {
    await page.getByRole("link", { name: "Today", exact: true }).first().click();
    await page.getByRole("heading", { name: "Hello, Alice." }).waitFor();
    await page.waitForFunction(() => /188 eaten/.test(document.body.innerText));
    const left = await kcalText(page.getByTestId("today-calories").locator(".num"));
    assert.equal(left, startingTarget - 188, "left = target - eaten");
    await page.getByText("750 ml of").waitFor();
    assert.match(await page.getByLabel(/Today's plate/).getAttribute("aria-label"), /188 of/);
    await page.getByRole("list", { name: "Calories over the last seven days" }).waitFor();
    return await audit("today");
  });
  await run.check("today: water quick-add changes the water tile", async () => {
    await page.getByRole("button", { name: "+ 250 ml" }).click();
    await page.getByText("1 L of").waitFor();
  });

  // ------------------------------------------------------------------ foods
  await run.check("foods: search, scopes, details", async () => {
    await page.getByRole("link", { name: "Foods", exact: true }).first().click();
    await page.getByRole("heading", { name: "Foods", level: 1 }).waitFor();
    await page.getByText(/\d+ foods?$/).first().waitFor();
    await page.getByLabel("Search").fill("paneer");
    await page.getByText(/Paneer/).first().waitFor();
    await page.getByRole("button", { name: /Paneer \(full-fat\)/ }).click();
    const dlg = page.getByRole("dialog", { name: "Paneer (full-fat)" });
    await dlg.getByText("265 kcal").waitFor();
    await dlg.getByText("From the library").waitFor();
    await page.keyboard.press("Escape");
    await page.getByRole("radio", { name: "My foods" }).check();
    await page.getByText(/No foods match “paneer”/).waitFor();
  });
  await run.check("foods: add your own, with server-side validation shown on the form", async () => {
    await page.getByLabel("Search").fill("");
    await page.getByRole("button", { name: "Add your own food" }).first().click();
    const dlg = page.getByRole("dialog", { name: "Add your own food" });
    await dlg.getByLabel("Name").fill("Test thepla");
    await dlg.getByLabel("Weighs").fill("40");
    await dlg.getByLabel("Energy").fill("330");
    await dlg.getByLabel("Protein").fill("90");
    await dlg.getByLabel("Carbohydrate").fill("90");
    await dlg.getByLabel("Fat", { exact: true }).fill("90");
    await dlg.getByRole("button", { name: "Add food" }).click();
    await dlg.getByRole("alert").first().waitFor(); // macros exceed 100 g
    await dlg.getByLabel("Protein").fill("10");
    await dlg.getByLabel("Carbohydrate").fill("50");
    await dlg.getByLabel("Fat", { exact: true }).fill("10");
    await dlg.getByRole("button", { name: "Add food" }).click();
    await dlg.waitFor({ state: "hidden" });
    await page.getByText("Test thepla").first().waitFor();
    await page.getByText("Yours").first().waitFor();
  });
  await run.check("foods: edit and delete your own food", async () => {
    await page.getByRole("button", { name: /Test thepla/ }).click();
    await page.getByRole("dialog").getByRole("button", { name: "Edit" }).click();
    const dlg = page.getByRole("dialog", { name: "Edit food" });
    await dlg.getByLabel("Name").fill("Test thepla (methi)");
    await dlg.getByRole("button", { name: "Save changes" }).click();
    await dlg.waitFor({ state: "hidden" });
    await page.getByText("Test thepla (methi)").first().waitFor();
    await page.getByRole("button", { name: /Test thepla \(methi\)/ }).click();
    await page.getByRole("dialog").getByRole("button", { name: "Delete" }).click();
    await page.getByRole("dialog", { name: "Delete this food?" }).getByRole("button", { name: "Delete food" }).click();
    await page.getByText("Food deleted").waitFor();
    await page.getByText("No foods of your own yet.").waitFor();
  });
  await run.check("foods: screen audit", async () => {
    await page.getByRole("radio", { name: "Everything" }).check();
    await page.getByText(/\d+ foods/).first().waitFor();
    return await audit("foods");
  });

  // ------------------------------------------------------------------ movement
  await run.check("movement: log an estimated session, then one with entered calories", async () => {
    await page.getByRole("link", { name: "Movement", exact: true }).first().click();
    await page.getByText("No sessions yet.").waitFor();
    await page.getByRole("button", { name: "Log exercise" }).first().click();
    const dlg = page.getByRole("dialog", { name: "Log exercise" });
    await dlg.getByRole("button", { name: "Save session" }).click();
    await dlg.getByText("Choose an activity.").waitFor();
    const options = await dlg.getByLabel("Activity").locator("option").allTextContents();
    assert.ok(options.length > 5, "activity list came from the API");
    const walking = options.find((o) => /walk/i.test(o));
    await dlg.getByLabel("Activity").selectOption({ label: walking });
    await dlg.getByLabel("Duration").fill("30");
    await dlg.getByRole("button", { name: "Save session" }).click();
    await dlg.waitFor({ state: "hidden" });
    await page.getByText("estimated").first().waitFor();
    await page.getByRole("button", { name: "Log exercise" }).first().click();
    await dlg.getByLabel("Activity").selectOption("__custom");
    await dlg.getByLabel("What did you do?").fill("Garden work");
    await dlg.getByLabel("Duration").fill("45");
    await dlg.getByLabel(/^Calories burned/).fill("150");
    await dlg.getByRole("button", { name: "Save session" }).click();
    await dlg.waitFor({ state: "hidden" });
    await page.getByText("Garden work").first().waitFor();
    await page.getByText("entered").first().waitFor();
  });
  await run.check("movement: bad duration is caught on the form; bad calories are rejected by the API with a reason", async () => {
    await page.getByRole("button", { name: "Log exercise" }).first().click();
    const dlg = page.getByRole("dialog", { name: "Log exercise" });
    await dlg.getByLabel("Activity").selectOption("__custom");
    await dlg.getByLabel("What did you do?").fill("Something odd");
    await dlg.getByLabel("Duration").fill("0");
    await dlg.getByRole("button", { name: "Save session" }).click();
    await dlg.getByText("Whole minutes, 1 to 1440.").waitFor(); // client-side check
    await dlg.getByLabel("Duration").fill("20");
    await dlg.getByLabel(/^Calories burned/).fill("-5");
    await dlg.getByRole("button", { name: "Save session" }).click();
    await dlg.getByRole("alert").first().waitFor(); // the API's own validation comes through
    await page.keyboard.press("Escape");
  });
  await run.check("movement: edit duration, delete with confirmation, today's tile follows", async () => {
    await page.getByRole("button", { name: "Edit Garden work" }).click();
    const dlg = page.getByRole("dialog", { name: "Edit session" });
    await dlg.getByLabel("Duration").fill("60");
    await dlg.getByRole("button", { name: "Save changes" }).click();
    await dlg.waitFor({ state: "hidden" });
    await page.getByText(/60 min/).first().waitFor();
    await page.getByRole("button", { name: "Delete Garden work" }).click();
    await page.getByRole("dialog", { name: "Delete this session?" }).getByRole("button", { name: "Delete session" }).click();
    await page.getByText("Session deleted").waitFor();
    return await audit("movement");
  });

  // ------------------------------------------------------------------ weight
  await run.check("weight: empty state, log weigh-ins, chart and stats appear", async () => {
    await page.getByRole("link", { name: "Weight", exact: true }).first().click();
    await page.getByText("Nothing to chart yet.").waitFor();
    await page.getByLabel("Weight", { exact: true }).fill("not a number");
    await page.getByLabel("Weight", { exact: true }).fill("");
    assert.equal(await page.getByRole("button", { name: "Log weight" }).isDisabled(), true);
    await page.getByLabel("Weight", { exact: true }).fill("77.5");
    await page.getByRole("button", { name: "Log weight" }).click();
    await page.getByText("Logged 77.5 kg").waitFor();
    await page.getByRole("group", { name: /Weight from/ }).waitFor();
    await page.locator("input[type=date]").fill(await page.evaluate(() => {
      const d = new Date(Date.now() - 5 * 86400000);
      return d.toISOString().slice(0, 10);
    }));
    await page.getByLabel("Weight", { exact: true }).fill("78.6");
    await page.getByRole("button", { name: "Log weight" }).click();
    await page.getByText("Logged 78.6 kg").waitFor();
    await page.getByText(/to go|past/).first().waitFor();
  });
  await run.check("weight: chart is keyboard-operable and reads out the point", async () => {
    const chart = page.getByRole("group", { name: /Weight from/ });
    await chart.focus();
    await page.keyboard.press("Home");
    await page.getByText(/kg weighed/).first().waitFor();
    const first = await page.locator(".wchart__read").innerText();
    await page.keyboard.press("End");
    const last = await page.locator(".wchart__read").innerText();
    assert.notEqual(first, last, "arrow keys should move along the chart");
  });
  await run.check("weight: implausible jump gets an advisory; edit and delete work", async () => {
    await page.getByLabel("Weight", { exact: true }).fill("95");
    await page.getByRole("button", { name: "Log weight" }).click();
    await page.getByText("Logged 95.0 kg").waitFor();
    await page.getByRole("list", { name: "Notes on that weigh-in" }).waitFor().catch(() => issues.push("note: no advisory shown for a +17 kg jump"));
    await page.getByRole("button", { name: /^Edit 95\.0 kg/ }).click();
    const dlg = page.getByRole("dialog", { name: "Edit weigh-in" });
    await dlg.getByLabel("Weight").fill("77.9");
    await dlg.getByRole("button", { name: "Save" }).click();
    await dlg.waitFor({ state: "hidden" });
    await page.getByRole("button", { name: /^Delete 77\.9 kg/ }).click();
    await page.getByRole("dialog", { name: "Delete this weigh-in?" }).getByRole("button", { name: "Delete", exact: true }).click();
    await page.getByText("Weigh-in deleted").waitFor();
    await page.getByRole("radio", { name: "30 days" }).check();
    await page.getByRole("radio", { name: "6 months" }).check();
    return await audit("weight");
  });

  // ------------------------------------------------------------------ you
  let calc = 0;
  await run.check("you: profile edit recalculates targets", async () => {
    await page.getByRole("link", { name: /Your account/ }).click();
    await page.getByRole("heading", { name: "Daily targets" }).waitFor();
    calc = await kcalText(page.locator(".targets dd").first());
    await page.getByRole("radio", { name: "Build muscle" }).check();
    await page.getByRole("button", { name: "Save profile" }).click();
    await page.getByText(/Profile saved/).waitFor();
    await page.waitForFunction((p) => Number(document.querySelector(".targets dd")?.textContent.replace(/\D/g, "").slice(0, 4)) !== p, calc);
    const after = await kcalText(page.locator(".targets dd").first());
    assert.ok(after > calc, `muscle gain (${after}) should exceed fat loss (${calc})`);
  });
  await run.check("you: set your own targets, see them stick, return to recommended", async () => {
    await page.getByRole("button", { name: "Set my own targets" }).click();
    await page.getByLabel("Energy").fill("1800");
    await page.getByLabel("Protein").fill("110");
    await page.getByLabel("Carbohydrate").fill("200");
    await page.getByLabel("Fat", { exact: true }).fill("55");
    await page.getByRole("button", { name: "Save targets" }).click();
    await page.getByText("These are your own numbers.").waitFor();
    assert.equal(await kcalText(page.locator(".targets dd").first()), 1800);
    // Today's left-over calories now count against 1800.
    await page.getByRole("link", { name: "Today", exact: true }).first().click();
    await page.waitForFunction(() => /188 eaten of 1,800/.test(document.body.innerText));
    await page.getByRole("link", { name: /Your account/ }).click();
    await page.getByRole("button", { name: "Use recommended" }).click();
    await page.getByText("Calculated from your profile.").waitFor();
  });
  await run.check("you: an unsafe manual target is flagged, not silently accepted", async () => {
    await page.getByRole("button", { name: "Set my own targets" }).click();
    await page.getByLabel("Energy").fill("600");
    await page.getByLabel("Protein").fill("40");
    await page.getByLabel("Carbohydrate").fill("60");
    await page.getByLabel("Fat", { exact: true }).fill("20");
    await page.getByRole("button", { name: "Save targets" }).click();
    await page.locator(".form-error, .advice").first().waitFor();
    return await audit("you");
  });

  await run.check("404 page and unknown routes", async () => {
    await page.goto(`${O}/definitely-not-here`);
    await page.getByRole("heading", { level: 1 }).waitFor();
    return await audit("notfound");
  });
  await run.check("signed-in visitors to / go to Today", async () => {
    await page.goto(O);
    await page.waitForURL(/\/today$/);
  });
  await run.check("no unexpected console errors, page exceptions or 5xx during the whole run", async () => {
    assert.deepEqual(issues, []);
  });
} finally {
  const failed = run.summary();
  await browser.close();
  if (failed) console.log("\nLogs:", JSON.stringify(Object.fromEntries(Object.entries(stack.logs()).map(([k, v]) => [k, v.slice(-1200)])), null, 1));
  await stack.stop();
  process.exit(failed ? 1 : 0);
}
