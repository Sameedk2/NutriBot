// Starts the real stack for browser tests: PostgreSQL DB + API + fake Google + the frontend, in
// either "dev" (vite dev server, APP_ENV=development, http) or "prod" (vite build + preview,
// APP_ENV=production, HTTPS in front like a real deployment).
import { execFileSync, spawn } from "node:child_process";
import { readFileSync } from "node:fs";
import http from "node:http";
import https from "node:https";
import net from "node:net";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const frontend = path.resolve(here, "..");
const backend = path.resolve(frontend, "..");

const wait = (ms) => new Promise((r) => setTimeout(r, ms));
async function waitForPort(port, label, ms = 40000) {
  const end = Date.now() + ms;
  while (Date.now() < end) {
    const ok = await new Promise((res) => {
      const s = net.connect(port, "127.0.0.1", () => (s.destroy(), res(true)));
      s.on("error", () => res(false));
    });
    if (ok) return;
    await wait(250);
  }
  throw new Error(`${label} did not start on :${port}`);
}

const PORTS = [8100, 9099, 5173, 4173, 8443];
/** Free the fixed ports: stray servers from an interrupted run would answer instead of ours. */
export function freePorts() {
  for (const port of PORTS) {
    try { execFileSync("fuser", ["-k", "-9", `${port}/tcp`], { stdio: "ignore" }); } catch { /* nothing was listening */ }
  }
}

function sh(cmd, args, opts = {}) {
  return execFileSync(cmd, args, { stdio: "pipe", ...opts }).toString();
}

export async function startStack({ mode, apiPort = 8100, extraApiEnv = {} }) {
  freePorts();
  await wait(500);
  const children = [];
  const spawnLogged = (name, cmd, args, env, cwd) => {
    const child = spawn(cmd, args, { cwd, env: { ...process.env, ...env }, stdio: ["ignore", "pipe", "pipe"], detached: true });
    child.log = [];
    for (const stream of [child.stdout, child.stderr]) stream.on("data", (d) => child.log.push(String(d)));
    child.name = name;
    children.push(child);
    return child;
  };

  const db = `nutribot_e2e_${mode}`;
  sh("su", ["postgres", "-c", `psql -qc 'DROP DATABASE IF EXISTS ${db} WITH (FORCE)'`]);
  sh("su", ["postgres", "-c", `psql -qc 'CREATE DATABASE ${db} OWNER nutribot'`]);
  sh("redis-cli", ["-n", mode === "prod" ? "11" : "10", "flushdb"]);

  const prod = mode === "prod";
  const webPort = prod ? 4173 : 5173;
  const publicPort = prod ? 8443 : 5173;
  const origin = prod ? `https://localhost:${publicPort}` : `http://localhost:${publicPort}`;
  const googlePort = 9099;

  const apiEnv = {
    DATABASE_URL: `postgresql+asyncpg://nutribot:nutribot@localhost:5432/${db}`,
    REDIS_URL: `redis://localhost:6379/${prod ? 11 : 10}`,
    APP_ENV: prod ? "production" : "development",
    JWT_SECRET_KEY: "e2e-secret-".padEnd(48, "k"),
    ALLOWED_HOSTS: "localhost,127.0.0.1",
    CORS_ORIGINS: "",
    LOG_LEVEL: "WARNING",
    EMAIL_BACKEND: prod ? "smtp" : "console",
    SMTP_HOST: prod ? "localhost" : "",
    EMAIL_DISPATCH_MODE: "celery",
    GOOGLE_CLIENT_ID: "nutribot-e2e.apps.googleusercontent.com",
    GOOGLE_CLIENT_SECRET: "g-secret",
    GOOGLE_REDIRECT_URI: `${origin}/auth/google/callback`,
    GOOGLE_AUTHORIZATION_URL: `http://localhost:${googlePort}/authorize`,
    GOOGLE_TOKEN_URL: `http://localhost:${googlePort}/token`,
    GOOGLE_JWKS_URL: `http://localhost:${googlePort}/certs`,
    RATE_LIMIT_ENABLED: "true",
    LOGIN_MAX_FAILURES: "4",
    API_RATE_LIMIT_PER_MINUTE: "100000",
    FRONTEND_BASE_URL: origin,
    ...extraApiEnv,
  };
  sh("uv", ["run", "alembic", "upgrade", "head"], { cwd: backend, env: { ...process.env, ...apiEnv } });
  sh("uv", ["run", "python", "-m", "scripts.seed_foods"], { cwd: backend, env: { ...process.env, ...apiEnv } });

  spawnLogged("api", "uv", ["run", "uvicorn", "app.main:create_app", "--factory", "--port", String(apiPort), "--no-server-header", "--no-proxy-headers"], apiEnv, backend);
  spawnLogged(
    "google",
    "uv",
    ["run", "python", "tools/fake_google_server.py", "--port", String(googlePort), "--client-id", apiEnv.GOOGLE_CLIENT_ID, "--redirect-uri", apiEnv.GOOGLE_REDIRECT_URI],
    {},
    backend,
  );

  const webEnv = { VITE_API_PROXY: `http://127.0.0.1:${apiPort}` };
  if (prod) {
    sh("npx", ["vite", "build"], { cwd: frontend });
    spawnLogged("web", "npx", ["vite", "preview", "--port", String(webPort), "--strictPort", "--host", "127.0.0.1"], webEnv, frontend);
  } else {
    spawnLogged("web", "npx", ["vite", "--port", String(webPort), "--strictPort", "--host", "127.0.0.1"], webEnv, frontend);
  }

  await waitForPort(apiPort, "api");
  await waitForPort(googlePort, "fake google");
  await waitForPort(webPort, "web");

  let tls;
  if (prod) {
    // TLS terminator in front of the preview server, like the reverse proxy in a real deployment.
    tls = https.createServer(
      { key: readFileSync(path.join(here, "certs/key.pem")), cert: readFileSync(path.join(here, "certs/cert.pem")) },
      (req, res) => {
        const upstream = http.request({ host: "127.0.0.1", port: webPort, path: req.url, method: req.method, headers: { ...req.headers, "x-forwarded-proto": "https" } }, (r) => {
          res.writeHead(r.statusCode ?? 502, r.headers);
          r.pipe(res);
        });
        upstream.on("error", () => res.writeHead(502).end());
        req.pipe(upstream);
      },
    );
    await new Promise((r) => tls.listen(publicPort, "127.0.0.1", r));
  }

  return {
    origin,
    apiPort,
    apiDirect: `http://127.0.0.1:${apiPort}`,
    logs: () => Object.fromEntries(children.map((c) => [c.name, c.log.join("")])),
    async stop() {
      tls?.close();
      const kill = (sig) => { for (const c of children) { try { process.kill(-c.pid, sig); } catch { /* already gone */ } } };
      kill("SIGTERM");
      await wait(800);
      kill("SIGKILL");
      freePorts();
    },
  };
}
