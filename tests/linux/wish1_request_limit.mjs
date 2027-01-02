#!/usr/bin/env node
// W1-7: native-messaging request size cap, on Linux and Windows.
// vendor/bloodbridge/wire.blood: MAX_REQUEST = 65536; frame_length rejects n > MAX_REQUEST
// (-> exit 2, no reply). The size is the body length declared in the 4-byte header.
// Usage: BDM_BIN=<BDM binary> node tests/linux/wish1_request_limit.mjs
// Exit 0 = pass. No retries.
import { spawn } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

const BIN = process.env.BDM_BIN;
if (!BIN || !fs.existsSync(BIN)) { console.error("FAIL: set BDM_BIN"); process.exit(2); }
const ORIGIN = process.env.CALLER_ORIGIN || "chrome-extension://macpeeljecjfhgmoalgpfckgnjemkdfb/";
const TIMEOUT = Number(process.env.BDM_CHECK_TIMEOUT_MS || 15000);

function raw(body) {
  const h = Buffer.alloc(4); h.writeUInt32LE(body.length, 0);
  return Buffer.concat([h, body]);
}
function json(o) { return raw(Buffer.from(JSON.stringify(o), "utf8")); }
function sized(id, size) {
  const text = JSON.stringify({ v: 1, id, op: "ping", idempotency_key: "k_" + id, payload: {} });
  const body = Buffer.from(text.slice(0, -1) + " ".repeat(size - Buffer.byteLength(text)) + "}", "utf8");
  if (body.length !== size) throw new Error("bad test frame size");
  return raw(body);
}
const hello = () => json({ v: 1, id: "hello", op: "bridge.session", idempotency_key: "k_hello", payload: {} });

function launch() {
  const profile = fs.mkdtempSync(path.join(os.tmpdir(), "bdm-limit-"));
  const env = { ...process.env, BLOOD_DM_HOME: profile };
  if (process.env.BLOODBRIDGE_DATA_DIR) env.BLOODBRIDGE_DATA_DIR = profile;
  const c = spawn(BIN, [ORIGIN], { env, stdio: ["pipe", "pipe", "pipe"] });
  let buf = Buffer.alloc(0), err = "", closed = false, code = null, sig = null;
  let notify = () => {};
  const frames = [];
  c.stdin.on("error", () => {});
  c.stderr.on("data", d => { err += d.toString(); });
  c.stdout.on("data", d => {
    buf = Buffer.concat([buf, d]);
    while (buf.length >= 4) {
      const n = buf.readUInt32LE(0);
      if (n > 1048576) { frames.push({ invalid: n }); buf = Buffer.alloc(0); break; }
      if (buf.length < 4 + n) break;
      try { frames.push(JSON.parse(buf.subarray(4, 4 + n).toString("utf8"))); }
      catch { frames.push({ invalid: n }); }
      buf = buf.subarray(4 + n);
    }
    notify();
  });
  const done = new Promise(res => {
    c.on("error", e => { err += String(e); closed = true; res(); notify(); });
    c.on("close", (k, s) => { closed = true; code = k; sig = s; res(); notify(); });
  });
  function waitFor(pred) {
    return new Promise(res => {
      const t = setTimeout(() => { notify = () => {}; res(false); }, TIMEOUT);
      notify = () => {
        if (pred()) { clearTimeout(t); notify = () => {}; res(true); }
        else if (closed) { clearTimeout(t); notify = () => {}; res(false); }
      };
      notify();
    });
  }
  return {
    c, frames, done,
    write: b => { if (!closed) c.stdin.write(b); },
    async reply(i, id) {
      await waitFor(() => frames.length > i);
      const f = frames[i];
      if (!f || f.ok !== true || f.id !== id) throw new Error("wanted successful reply for " + id + ", got " + JSON.stringify(f ?? null));
    },
    async handshake() { this.write(hello()); await this.reply(0, "hello"); },
    state: () => ({ closed, code, sig, trailing: buf.length, err: err.slice(0, 300),
                    replies: frames.map(f => f.id ?? f) }),
    async cleanup() {
      if (!closed) { c.kill("SIGKILL"); await Promise.race([done, new Promise(r => setTimeout(r, 1000))]); }
      try { fs.rmSync(profile, { recursive: true, force: true }); } catch {}
    }
  };
}

let failures = 0;
async function run(name, fn) {
  const h = launch();
  try { await fn(h); console.log("PASS " + name); }
  catch (e) { failures++; console.log("FAIL " + name + ": " + e.message + " " + JSON.stringify(h.state())); }
  finally { await h.cleanup(); }
}

async function expectExit(h, want, replies) {
  // Wait for exit while stdin is still open for rejection cases; the caller closes it for success cases.
  const ok = await Promise.race([h.done.then(() => true), new Promise(r => setTimeout(() => r(false), TIMEOUT))]);
  const s = h.state();
  if (!ok) throw new Error("host did not exit within " + TIMEOUT + " ms");
  if (s.code !== want || s.sig) throw new Error("exit code " + s.code + ", want " + want);
  if (s.trailing) throw new Error("trailing bytes on stdout: " + s.trailing);
  if (JSON.stringify(s.replies) !== JSON.stringify(replies)) throw new Error("replies " + JSON.stringify(s.replies) + ", want " + JSON.stringify(replies));
}

await run("one-shot 65536-byte request answered, exit 0", async h => {
  h.write(sized("limit", 65536));
  await h.reply(0, "limit");
  h.c.stdin.end();
  await expectExit(h, 0, ["limit"]);
});

await run("session 65536-byte request answered, later ping answered, exit 0 on EOF", async h => {
  await h.handshake();
  h.write(sized("limit", 65536));
  await h.reply(1, "limit");
  h.write(json({ v: 1, id: "after", op: "ping", idempotency_key: "k_after", payload: {} }));
  await h.reply(2, "after");
  h.c.stdin.end();
  await expectExit(h, 0, ["hello", "limit", "after"]);
});

const headerOnly = () => { const b = Buffer.alloc(4); b.writeUInt32LE(65537, 0); return b; };

for (const session of [false, true]) {
  for (const onlyHeader of [false, true]) {
    const name = (session ? "session" : "first frame") + " 65537-byte request" +
      (onlyHeader ? " (header only)" : " (full frame)") + " rejected: no reply, exit 2";
    await run(name, async h => {
      if (session) await h.handshake();
      // Keep stdin open: the host must reject without waiting for EOF.
      if (onlyHeader) h.write(headerOnly());
      else h.write(Buffer.concat([
        sized("oversized", 65537),
        json({ v: 1, id: "after", op: "ping", idempotency_key: "k_after", payload: {} })
      ]));
      await expectExit(h, 2, session ? ["hello"] : []);
    });
  }
}
console.log(failures ? "W1-7 REQUEST LIMIT: FAIL" : "W1-7 REQUEST LIMIT: PASS");
process.exit(failures ? 1 : 0);
