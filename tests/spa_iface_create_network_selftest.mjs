/* Exercise the API module the create sheet uses, without talking to a node. */
import assert from "node:assert/strict";
import { spa } from "./spa_env.mjs";

const { api, setUnauthorizedHandler } = await spa("store.js");
const NativeFetch = globalThis.fetch;
try {
  setUnauthorizedHandler(() => ({ loggedOut: true }));
  globalThis.fetch = async () => ({ status: 401, json() { throw new Error("should not read auth body"); } });
  assert.deepEqual(await api.ifaceCreate({}), { loggedOut: true });

  globalThis.fetch = async () => ({ status: 401, json: async () => ({ ok: false }) });
  assert.deepEqual(await api.login({}), { ok: false });

  globalThis.fetch = async () => ({ status: 502, json: async () => { throw new SyntaxError("HTML"); } });
  await assert.rejects(api.ifaceCreate({}), /Request failed/);

  // The TCP connection delivered headers immediately, then stopped sending.
  globalThis.fetch = async (_url, { signal }) => ({
    status: 200,
    json: () => new Promise((_resolve, reject) => {
      signal.addEventListener("abort", () => reject(signal.reason), { once: true });
    }),
  });
  const result = await Promise.race([
    api.post("/api/iface/create", {}, 20).then(() => "OK", e => e.message),
    new Promise(resolve => setTimeout(() => resolve("stuck"), 250)),
  ]);
  assert.match(result, /didn't respond in time/);

  globalThis.fetch = async () => ({ status: 200, json: async () => ({ ok: true, queued: true }) });
  assert.deepEqual(await api.ifaceCreate({}), { ok: true, queued: true });
} finally {
  globalThis.fetch = NativeFetch;
}
console.log("PASS: auth, proxy error, stalled body timeout, and accepted interface response");
