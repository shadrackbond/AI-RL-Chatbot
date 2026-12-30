import assert from "node:assert/strict";
import { afterEach, mock, test } from "node:test";

import { fetchHealth, parseApiBaseUrl } from "../src/lib/api.ts";

afterEach(() => mock.restoreAll());

test("normalises API base URLs and preserves an optional route prefix", () => {
  assert.equal(parseApiBaseUrl("http://localhost:8000/"), "http://localhost:8000");
  assert.equal(parseApiBaseUrl("https://api.example/api/v1/"), "https://api.example/api/v1");
});

test("rejects malformed, non-HTTP and credential-bearing API configuration", () => {
  for (const value of ["", "/api", "ftp://api.example", "https://user:secret@api.example", "https://api.example?token=x", "https://api.example#x"]) {
    assert.throws(() => parseApiBaseUrl(value));
  }
});

test("accepts the FastAPI health contract without sending credentials", async () => {
  const mocked = mock.method(globalThis, "fetch", async () =>
    Response.json({ status: "ok", service: "ccri-chatbot-api" }),
  );
  await fetchHealth(new AbortController().signal);
  const [url, options] = mocked.mock.calls[0].arguments;
  assert.equal(url, "http://localhost:8000/health");
  assert.equal(options.credentials, "omit");
  assert.equal(options.cache, "no-store");
  assert.ok(options.signal instanceof AbortSignal);
});

test("rejects failed HTTP responses", async () => {
  mock.method(globalThis, "fetch", async () => new Response("Unavailable", { status: 503 }));
  await assert.rejects(fetchHealth(new AbortController().signal), /Service unavailable/);
});

test("rejects incompatible responses instead of marking the service online", async () => {
  mock.method(globalThis, "fetch", async () => Response.json({ status: "ok", service: "other" }));
  await assert.rejects(fetchHealth(new AbortController().signal), /Unexpected health response/);
});

test("propagates network failures to the offline state handler", async () => {
  mock.method(globalThis, "fetch", async () => { throw new TypeError("Connection refused"); });
  await assert.rejects(fetchHealth(new AbortController().signal), /Connection refused/);
});
