// Run after `uv sync --frozen` in backend/ and `npm run build` in frontend/.
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { once } from "node:events";
import { fileURLToPath } from "node:url";

const frontend = fileURLToPath(new URL("../", import.meta.url));
const backend = fileURLToPath(new URL("../../backend/", import.meta.url));
const apiOrigin = "http://127.0.0.1:8000";
const webOrigin = "http://127.0.0.1:3100";
const children = [];

function start(command, args, cwd, env = {}) {
  const child = spawn(command, args, {
    cwd,
    env: { ...process.env, ...env },
    stdio: ["ignore", "pipe", "pipe"],
  });
  const state = { child, logs: "", error: null };
  child.stdout.on("data", (chunk) => { state.logs += chunk; });
  child.stderr.on("data", (chunk) => { state.logs += chunk; });
  child.on("error", (error) => { state.error = error; });
  children.push(child);
  return state;
}

async function waitFor(url, state) {
  for (let attempt = 0; attempt < 100; attempt++) {
    if (state.error || state.child.exitCode !== null) {
      throw new Error(`Service failed to start: ${state.error ?? state.logs}`);
    }
    try {
      const response = await fetch(url, { signal: AbortSignal.timeout(1_000) });
      if (response.ok) return;
    } catch { /* Retry only during bounded startup. */ }
    await new Promise((resolve) => setTimeout(resolve, 100));
  }
  throw new Error(`Service startup timed out: ${state.logs}`);
}

async function stopAll() {
  await Promise.all(children.map(async (child) => {
    if (child.exitCode !== null || child.signalCode !== null || !child.pid) return;
    const exited = once(child, "exit");
    child.kill("SIGTERM");
    const timer = setTimeout(() => child.kill("SIGKILL"), 2_000);
    try { await exited; } finally { clearTimeout(timer); }
  }));
}

try {
  // Fail rather than accidentally checking an unrelated process on these ports.
  for (const origin of [apiOrigin, webOrigin]) {
    let occupied = false;
    try { await fetch(origin, { signal: AbortSignal.timeout(500) }); occupied = true; } catch {}
    assert.equal(occupied, false, `Stop the existing service at ${origin} before this test.`);
  }

  const python = process.platform === "win32" ? ".venv/Scripts/python.exe" : ".venv/bin/python";
  const api = start(`${backend}${python}`, ["-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000"], backend, {
    CCRI_CORS_ORIGINS: JSON.stringify([webOrigin]),
  });
  const web = start(process.execPath, ["node_modules/next/dist/bin/next", "start", "--hostname", "127.0.0.1", "--port", "3100"], frontend);
  await Promise.all([waitFor(`${apiOrigin}/health`, api), waitFor(webOrigin, web)]);

  const response = await fetch(`${apiOrigin}/health`, { headers: { Origin: webOrigin } });
  assert.equal(response.status, 200);
  assert.deepEqual(await response.json(), { status: "ok", service: "ccri-chatbot-api" });
  assert.equal(response.headers.get("access-control-allow-origin"), webOrigin);

  const denied = await fetch(`${apiOrigin}/health`, {
    method: "OPTIONS",
    headers: { Origin: "https://untrusted.example", "Access-Control-Request-Method": "GET" },
  });
  assert.equal(denied.status, 400);
  assert.equal(denied.headers.get("access-control-allow-origin"), null);

  // Exercise the actual frontend fetch helper against the running FastAPI server.
  process.env.NEXT_PUBLIC_API_BASE_URL = apiOrigin;
  const { fetchHealth } = await import("../src/lib/api.ts");
  await fetchHealth(new AbortController().signal);

  const home = await fetch(webOrigin);
  assert.equal(home.status, 200);
  const html = await home.text();
  assert.ok(html.includes("CCRI Research Assistant"));
  assert.ok(html.includes("Checking connection"));
  assert.equal((await fetch(`${webOrigin}/missing-page`)).status, 404);
  console.log("PASS: frontend and FastAPI start; health, frontend API helper, allowed/denied CORS, home and 404 checks.");
} catch (error) {
  console.error(error);
  process.exitCode = 1;
} finally {
  await stopAll();
}
