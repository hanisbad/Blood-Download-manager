#!/usr/bin/env node
// Wish 1 / W1-3a: BDM native-messaging host answers 1,000 frames in a row.
//
// Usage: BDM_BIN=dist/linux/blooddm node tests/linux/wish1_native_messaging.mjs
// Optional: MODE=both|session|oneshot (default both).
// Decision 4: (a) 1000 pings in one long-lived session (connectNative),
// (b) 100 separate launches with one ping each (sendNativeMessage). One failure fails either.
//
// Frame format: 4-byte little-endian length + UTF-8 JSON (browser native messaging).
// Caller argument: chrome-extension://macpeeljecjfhgmoalgpfckgnjemkdfb/ (from BDM src/connect.blood).
// Exit 0 = pass, 1 = fail. No retries.
import { spawn } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

const BIN = process.env.BDM_BIN;
const SESSION_FRAMES = Number(process.env.SESSION_FRAMES || 1000);
const LAUNCHES = Number(process.env.LAUNCHES || 100);
const MODE = process.env.MODE || "both";
const ORIGIN = process.env.CALLER_ORIGIN || "chrome-extension://macpeeljecjfhgmoalgpfckgnjemkdfb/";
const FIREFOX_ID = "blooddm@example.invalid";
if (!BIN || !fs.existsSync(BIN)) { console.error("FAIL: set BDM_BIN"); process.exit(2); }

const profile = fs.mkdtempSync(path.join(os.tmpdir(), "bdm-wish1-nm-"));
const env = { ...process.env, BLOOD_DM_HOME: profile };

function frame(obj) {
  const body = Buffer.from(JSON.stringify(obj), "utf8");
  const hdr = Buffer.alloc(4);
  hdr.writeUInt32LE(body.length, 0);
  return Buffer.concat([hdr, body]);
}

function reader(stream) {
  let acc = Buffer.alloc(0);
  const queue = [], waiters = [];
  stream.on("data", (c) => {
    acc = Buffer.concat([acc, c]);
    while (acc.length >= 4) {
      const n = acc.readUInt32LE(0);
      if (acc.length < 4 + n) break;
      let msg;
      try { msg = JSON.parse(acc.subarray(4, 4 + n).toString("utf8")); } catch { msg = { parse_error: true }; }
      acc = acc.subarray(4 + n);
      if (waiters.length) waiters.shift()(msg); else queue.push(msg);
    }
  });
  return () => queue.length ? Promise.resolve(queue.shift()) : new Promise((res, rej) => {
    const t = setTimeout(() => rej(new Error("reply timeout")), 10000);
    waiters.push((m) => { clearTimeout(t); res(m); });
  });
}

function start(args) {
  const child = spawn(BIN, args, { env, stdio: ["pipe", "pipe", "pipe"] });
  const errs = [];
  child.stderr.on("data", (c) => errs.push(c));
  child.stdin.on("error", () => {}); // EPIPE when the host exits early is reported as a failed reply
  child.next = reader(child.stdout);
  child.errs = errs;
  child.closed = new Promise((r) => child.on("close", (code, sig) => r({ code, sig })));
  return child;
}

const ping = (id) => ({ v: 1, id, op: "ping", idempotency_key: "k_" + id, payload: {} });
let failures = 0;
const fail = (m) => { failures++; console.log("FAIL:", m); };

async function maybeReply(child) {
  try { return await Promise.race([child.next(), child.closed.then(() => null)]); } catch { return null; }
}

try {
  if (MODE === "session" || MODE === "both") {
    const child = start([ORIGIN]);
    child.stdin.write(frame({ v: 1, id: "hello", op: "bridge.session", idempotency_key: "k_hello", payload: {} }));
    const hello = await child.next();
    if (!hello || hello.ok !== true) fail("(a) session handshake: " + JSON.stringify(hello));
    const t0 = performance.now();
    let done = 0;
    for (let i = 0; i < SESSION_FRAMES; i++) {
      const id = "p" + i;
      child.stdin.write(frame(ping(id)));
      const reply = await child.next();
      if (!reply || reply.id !== id) { fail("(a) frame " + i + ": reply " + JSON.stringify(reply)); break; }
      if (reply.ok !== true) { fail("(a) frame " + i + ": not ok: " + JSON.stringify(reply)); break; }
      done++;
    }
    child.stdin.end();
    const { code, sig } = await child.closed;
    if (code !== 0) fail("(a) host exit code " + code + " signal " + sig);
    if (Buffer.concat(child.errs).length) fail("(a) host wrote to stderr: " + Buffer.concat(child.errs).toString().slice(0, 300));
    console.log("(a) session: " + done + "/" + SESSION_FRAMES + " ping frames in " + (performance.now() - t0).toFixed(0) + " ms");
  }
  if (MODE === "oneshot" || MODE === "both") {
    let done = 0;
    for (let i = 0; i < LAUNCHES; i++) {
      const child = start([ORIGIN]);
      child.stdin.end(frame(ping("o" + i)));
      const reply = await maybeReply(child);
      const { code } = await child.closed;
      if (!reply || reply.id !== "o" + i || reply.ok !== true || code !== 0) { fail("(b) one-shot launch " + i + ": " + JSON.stringify(reply) + " exit " + code); break; }
      done++;
    }
    console.log("(b) one-shot: " + done + "/" + LAUNCHES + " separate launches");
  }

  // Caller rejection: an unknown extension origin must get no successful reply.
  {
    const child = start(["chrome-extension://aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa/"]);
    child.stdin.end(frame(ping("evil")));
    const reply = await maybeReply(child);
    await child.closed;
    if (reply && reply.ok === true) fail("unknown caller origin received a successful ping");
    else console.log("PASS unknown caller origin rejected");
  }
  // Firefox caller form: manifest path + extension id.
  {
    const child = start(["/home/user/.mozilla/native-messaging-hosts/org.blooddm.bridge.json", FIREFOX_ID]);
    child.stdin.end(frame(ping("ff")));
    const reply = await maybeReply(child);
    await child.closed;
    if (!reply || reply.ok !== true) fail("Firefox caller form was not accepted: " + JSON.stringify(reply));
    else console.log("PASS Firefox caller form accepted");
  }
} catch (e) {
  fail(String((e && e.message) || e));
} finally {
  fs.rmSync(profile, { recursive: true, force: true });
}
console.log(failures ? "WISH1 NATIVE MESSAGING: FAIL" : "WISH1 NATIVE MESSAGING: PASS");
process.exit(failures ? 1 : 0);
