// First vertical slice, in a real browser against the real API:
// Google sign-in, session restore, authenticated requests, token refresh, error states, logout.
//   node e2e/slice.mjs dev|prod
import assert from "node:assert/strict";
import path from "node:path";
import { axe, launch, onboard, outDir, Runner } from "./harness.mjs";
import { startStack } from "./stack.mjs";

const mode = process.argv[2] ?? "dev";
const stack = await startStack({ mode });
const browser = await launch();
const run = new Runner(`slice-${mode}`);
const shot = (page, name) => page.screenshot({ path: path.join(outDir, `${mode}-${name}.png`), fullPage: true });

const consoleErrors = [];
async function newPage(ctx) {
  const page = await ctx.newPage();
  page.on("response", (r) => { if (r.url().includes("/api/") && r.status() >= 400) console.log(`    [${r.status()}] ${r.request().method()} ${r.url().replace(O, "")}`); });
  page.on("pageerror", (e) => consoleErrors.push(`pageerror: ${e.message}`));
  page.on("console", (m) => m.type() === "error" && consoleErrors.push(`console: ${m.text()}`));
  return page;
}
const newCtx = (viewport = { width: 1280, height: 860 }) => browser.newContext({ ignoreHTTPSErrors: true, viewport });
const O = stack.origin;
const waitUrl = (page, re, ms = 15000) => page.waitForURL(re, { timeout: ms });

try {
  const ctx = await newCtx();
  const page = await newPage(ctx);
  console.log(`\nSlice checks (${mode}, ${O})`);

  await run.check("anonymous visit to /today is redirected to /login", async () => {
    await page.goto(`${O}/today`);
    await waitUrl(page, /\/login$/);
    await page.getByRole("heading", { name: "Welcome back" }).waitFor();
  });
  await run.check("login page has no serious accessibility violations", async () => axe(page, "login"));
  await shot(page, "login");

  await run.check("wrong password shows a clear error and stays on the page", async () => {
    await page.getByLabel("Email").fill("nobody@example.com");
    await page.getByLabel("Password", { exact: true }).fill("not-the-password-1");
    await page.getByRole("button", { name: "Sign in" }).click();
    await page.getByRole("alert").filter({ hasText: "don't match" }).waitFor();
    assert.match(page.url(), /\/login$/);
  });

  await run.check("Google: redirect to the provider carries PKCE S256, state, nonce; state cookie is HttpOnly", async () => {
    await page.getByRole("button", { name: "Continue with Google" }).click();
    await page.waitForURL(/localhost:9099\/authorize/);
    const u = new URL(page.url());
    assert.equal(u.searchParams.get("response_type"), "code");
    assert.equal(u.searchParams.get("code_challenge_method"), "S256");
    for (const p of ["state", "nonce", "code_challenge"]) assert.ok(u.searchParams.get(p), `missing ${p}`);
    assert.equal(u.searchParams.get("redirect_uri"), `${O}/auth/google/callback`);
    const cookie = (await ctx.cookies()).find((c) => c.name === "nutribot_oauth_state");
    assert.ok(cookie, "state cookie not set");
    assert.equal(cookie.httpOnly, true);
    assert.equal(cookie.secure, mode === "prod");
    assert.equal(cookie.sameSite, "Lax");
    assert.equal(cookie.path, "/api/v1/auth/google");
    return `cookie secure=${cookie.secure} httpOnly=${cookie.httpOnly} sameSite=${cookie.sameSite}`;
  });

  await run.check("Google: choosing an account lands on /today signed in (authenticated request works)", async () => {
    await page.getByRole("button", { name: /Alice Example/ }).click();
    await onboard(page); // a brand-new account has no profile: it is sent to onboarding first
    await page.getByRole("heading", { name: "Hello, Alice." }).waitFor();
    await page.getByTestId("today-calories").waitFor();
    const url = page.url();
    assert.ok(!url.includes("code="), "one-time code left in the address bar");
  });

  await run.check("tokens: refresh token stored, access token not in storage, no token in cookies", async () => {
    const info = await page.evaluate(() => ({
      keys: Object.keys(localStorage),
      session: Object.keys(sessionStorage),
      cookie: document.cookie,
    }));
    assert.deepEqual(info.keys, ["nutribot.refresh"]);
    assert.equal(info.session.length, 0);
    assert.ok(!/token|nutribot/i.test(info.cookie), `readable cookie: ${info.cookie}`);
    const cookies = await ctx.cookies();
    assert.ok(!cookies.some((c) => c.name === "nutribot_oauth_state"), "state cookie should be deleted after use");
  });
  await run.check("today page: no serious accessibility violations", async () => axe(page, "today"));
  await shot(page, "today");

  await run.check("reload restores the session from the refresh token", async () => {
    await page.reload();
    await page.getByRole("heading", { name: "Hello, Alice." }).waitFor();
  });

  await run.check("an expired access token is renewed transparently and the request retried", async () => {
    await page.goto(`${O}/you`);
    await page.getByLabel(/^Name/).waitFor();
    await page.waitForTimeout(500); // boot is over: any refresh from here on is the transparent one
    const refreshCalls = [];
    page.on("request", (r) => r.url().includes("/auth/refresh") && refreshCalls.push(r.url()));
    let served401 = 0;
    await page.route("**/api/v1/users/me", async (route) => {
      if (route.request().method() === "PATCH" && served401 === 0) {
        served401 += 1;
        return route.fulfill({ status: 401, contentType: "application/json", body: JSON.stringify({ error: { code: "TOKEN_EXPIRED", message: "expired", details: null, request_id: "x" } }) });
      }
      return route.continue();
    });
    await page.getByLabel(/^Name/).fill("Alice Renewed");
    await page.getByRole("button", { name: "Save name" }).click();
    await page.getByText("Name saved").waitFor();
    await page.unroute("**/api/v1/users/me");
    assert.equal(served401, 1, "the 401 was never served");
    assert.equal(refreshCalls.length, 1, `expected exactly one refresh, saw ${refreshCalls.length}`);
    assert.match(page.url(), /\/you$/, "user was bounced out");
    return "PATCH got 401, one refresh, retried, saved, still signed in";
  });

  await run.check("network failure shows an error state with Try again, and recovers", async () => {
    await page.getByRole("link", { name: "You" }).first().click().catch(() => {});
    await page.goto(`${O}/you`);
    await page.getByRole("heading", { name: "You", level: 1 }).waitFor();
    await page.route("**/api/v1/dashboard*", (r) => r.abort("failed"));
    await page.getByRole("link", { name: "Today", exact: true }).first().click();
    await page.getByRole("alert").filter({ hasText: "Can't reach NutriBot" }).waitFor({ timeout: 20000 });
    await shot(page, "error-state");
    await page.unroute("**/api/v1/dashboard*");
    await page.getByRole("button", { name: "Try again" }).click();
    await page.getByTestId("today-calories").waitFor();
  });

  await run.check("account: name can be changed (authenticated PATCH) and persists", async () => {
    await page.goto(`${O}/you`);
    await page.getByLabel(/^Name/).fill("Alice Q Example");
    await page.getByRole("button", { name: "Save name" }).click();
    await page.getByText("Name saved").waitFor();
    await page.reload();
    assert.equal(await page.getByLabel(/^Name/).inputValue(), "Alice Q Example");
  });
  await run.check("You page: no serious accessibility violations", async () => axe(page, "you"));
  await shot(page, "you");

  await run.check("sign out: back at /login, refresh token gone, history cannot re-enter, old token dead", async () => {
    const refresh = await page.evaluate(() => localStorage.getItem("nutribot.refresh"));
    await page.getByRole("button", { name: "Sign out" }).first().click();
    await waitUrl(page, /\/login$/);
    assert.equal(await page.evaluate(() => localStorage.getItem("nutribot.refresh")), null);
    await page.goBack().catch(() => {});
    await page.waitForTimeout(500);
    assert.match(page.url(), /\/login/);
    const res = await ctx.request.post(`${O}/api/v1/auth/refresh`, { data: { refresh_token: refresh } });
    assert.equal(res.status(), 401, "revoked refresh token was accepted by the API");
  });

  await run.check("Google: second sign-in reuses the same account (no duplicate)", async () => {
    await page.goto(`${O}/login`);
    await page.getByRole("button", { name: "Continue with Google" }).click();
    await page.getByRole("button", { name: /Alice Example/ }).click();
    await waitUrl(page, /\/today$/);
    await page.goto(`${O}/you`);
    assert.equal(await page.getByLabel(/^Name/).inputValue(), "Alice Q Example", "different account was created");
  });
  await page.getByRole("button", { name: "Sign out" }).first().click();
  await waitUrl(page, /\/login$/);

  await run.check("Google: cancelling shows a friendly message and a way back", async () => {
    await page.getByRole("button", { name: "Continue with Google" }).click();
    await page.getByRole("button", { name: "Cancel" }).click();
    await page.getByRole("heading", { name: "Google sign-in didn't finish" }).waitFor();
    await page.getByText("cancelled").waitFor();
    assert.ok(!page.url().includes("error="), "error param left in address");
    await page.getByRole("link", { name: "Back to sign in" }).click();
    await waitUrl(page, /\/login$/);
  });

  await run.check("Google: unverified Google email is refused with a clear message", async () => {
    await page.getByRole("button", { name: "Continue with Google" }).click();
    await page.getByRole("button", { name: /Una Verified/ }).click();
    await page.getByText("isn't verified").waitFor();
    await page.getByRole("link", { name: "Back to sign in" }).click();
  });

  await run.check("Google: a forged/replayed callback is rejected (state mismatch)", async () => {
    await page.goto(`${O}/auth/google/callback?code=forged-code-123&state=forged-state-456`);
    await page.getByText(/expired|different browser/).waitFor();
  });

  await run.check("sign out everywhere ends the other device's session on its next request", async () => {
    const a = await newCtx();
    const b = await newCtx();
    const pa = await newPage(a);
    const pb = await newPage(b);
    for (const p of [pa, pb]) {
      await p.goto(`${O}/login`);
      await p.getByRole("button", { name: "Continue with Google" }).click();
      await p.getByRole("button", { name: /Alice Example/ }).click();
      await waitUrl(p, /\/today$/); // Alice already has a profile by now
    }
    await pb.goto(`${O}/you`);
    await pb.getByRole("heading", { name: "You", level: 1 }).waitFor();
    await pa.goto(`${O}/you`);
    await pa.getByRole("button", { name: "Sign out everywhere" }).click();
    await pa.getByRole("dialog").getByRole("button", { name: "Sign out everywhere", exact: true }).click();
    await waitUrl(pa, /\/login$/);
    // Device B still thinks it is signed in; its next authenticated request finds out.
    await pb.getByLabel(/^Name/).fill("Changed on B");
    await pb.getByRole("button", { name: "Save name" }).click();
    await waitUrl(pb, /\/login$/);
    await pb.getByText("Your session ended").waitFor();
    await a.close();
    await b.close();
  });

  await run.check("email/password: register → signed in → can reach the app", async () => {
    await page.goto(`${O}/register`);
    await page.getByLabel("Name").fill("Ravi Kumar");
    await page.getByLabel("Email").fill("ravi@example.com");
    await page.getByLabel("Password", { exact: true }).fill("a long enough password");
    await page.getByRole("button", { name: "Create account" }).click();
    await waitUrl(page, /\/welcome$/); // new account: onboarding comes first
  });
  await run.check("onboarding has its own sign out", async () => {
    await page.getByRole("button", { name: "Sign out" }).click();
    await waitUrl(page, /\/login$/);
  });

  await run.check("sign-in lockout: repeated wrong passwords are throttled with a clear message", async () => {
    for (let i = 0; i < 5; i += 1) {
      await page.getByLabel("Email").fill("ravi@example.com");
      await page.getByLabel("Password", { exact: true }).fill(`wrong-password-${i}`);
      await page.getByRole("button", { name: "Sign in" }).click();
      await page.getByRole("alert").first().waitFor();
      if (i < 3) await page.waitForTimeout(150);
    }
    await page.getByRole("alert").filter({ hasText: /Too many|try again in/i }).waitFor();
  });

  await run.check("API responses carry the security headers (and HSTS in production)", async () => {
    const res = await ctx.request.get(`${O}/api/v1/users/me`);
    const h = res.headers();
    assert.equal(h["x-content-type-options"], "nosniff");
    assert.equal(h["cache-control"], "no-store");
    assert.ok(h["content-security-policy"]?.includes("default-src 'none'"));
    if (mode === "prod") assert.match(h["strict-transport-security"] ?? "", /max-age=/);
    assert.equal(h.server, undefined, "server header leaked");
  });

  await run.check("no unexpected browser console errors or page exceptions", async () => {
    const unexpected = consoleErrors.filter(
      (e) => !/Failed to load resource|net::ERR_FAILED|401|429|403|409|422|google|ERR_ABORTED|status of/i.test(e),
    );
    assert.deepEqual(unexpected, []);
  });

  await ctx.close();
} finally {
  const failed = run.summary();
  await browser.close();
  if (failed) console.log("\nLogs (tail):", JSON.stringify(Object.fromEntries(Object.entries(stack.logs()).map(([k, v]) => [k, v.slice(-1500)])), null, 1));
  await stack.stop();
  process.exit(failed ? 1 : 0);
}
