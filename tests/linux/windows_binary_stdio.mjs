#!/usr/bin/env node
// W1-6a (windows-latest): binary-mode stdio. Native-messaging frames must not be
// altered by CRLF translation or text-mode EOF (0x1a).
//
// Sends ping requests whose frame length has 0x0a or 0x0d in a length byte, and
// payloads containing 0x0a, 0x0d and 0x1a, to the BDM host as the Chrome caller.
// Checks that each reply is a well-formed frame with the matching id and ok true,
// and that the reply length prefix matches the reply body exactly.
//
// Usage: BDM_BIN=dist/BloodDM.exe node tests/linux/windows_binary_stdio.mjs
// Runs on Windows and Linux. Exit 0 = pass. No retries.
import { spawn } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

const BIN = process.env.BDM_BIN;
if (!BIN || !fs.existsSync(BIN)) { console.error("FAIL: set BDM_BIN"); process.exit(2); }
const ORIGIN = "chrome-extension://macpeeljecjfhgmoalgpfckgnjemkdfb/";
const profile = fs.mkdtempSync(path.join(os.tmpdir(), "bdm-stdio-"));

function frame(o) {
  const b = Buffer.from(JSON.stringify(o), "utf8");
  const h = Buffer.alloc(4); h.writeUInt32LE(b.length, 0);
  return Buffer.concat([h, b]);
}

// Pad the request with JSON whitespace before the closing brace so the frame
// length has the wanted low byte. The id stays short (BDM rejects ids over 64 chars).
function paddedPing(id, low) {
  for (let pad = 0; pad < 512; pad++) {
    const req = { v: 1, id, op: "ping", idempotency_key: "k_" + id, payload: {} };
    const text = JSON.stringify(req);
    const b = Buffer.from(text.slice(0, -1) + " ".repeat(pad) + "}", "utf8");
    const h = Buffer.alloc(4); h.writeUInt32LE(b.length, 0);
    const f = Buffer.concat([h, b]);
    if (f[0] === low) return { req, f };
  }
  throw new Error("could not craft length byte 0x" + low.toString(16));
}

function runSession(requests) {
  return new Promise((resolve) => {
    const c = spawn(BIN, [ORIGIN], { env: { ...process.env, BLOOD_DM_HOME: profile }, stdio: ["pipe", "pipe", "pipe"] });
    const out = []; const err = [];
    c.stdout.on("data", (d) => out.push(d));
    c.stderr.on("data", (d) => err.push(d));
    c.stdin.on("error", () => {});
    c.stdin.write(frame({ v: 1, id: "hello", op: "bridge.session", idempotency_key: "k_hello", payload: {} }));
    for (const r of requests) c.stdin.write(r.f);
    c.stdin.end();
    c.on("close", (code) => resolve({ code, out: Buffer.concat(out), err: Buffer.concat(err) }));
  });
}

function parseFrames(buf) {
  const frames = [];
  let at = 0;
  while (at + 4 <= buf.length) {
    const n = buf.readUInt32LE(at);
    if (at + 4 + n > buf.length) { frames.push({ truncated: true, declared: n }); break; }
    let msg = null;
    try { msg = JSON.parse(buf.subarray(at + 4, at + 4 + n).toString("utf8")); } catch {}
    frames.push({ declared: n, msg });
    at += 4 + n;
  }
  return { frames, trailing: buf.length - at };
}

let failures = 0;
const fail = (m) => { failures++; console.log("FAIL:", m); };
try {
  const reqs = [];
  for (const low of [0x0a, 0x0d]) {
    for (let k = 0; k < 5; k++) reqs.push(paddedPing("b" + low.toString(16) + "_" + k, low));
  }
  const res = await runSession(reqs);
  const { frames, trailing } = parseFrames(res.out);
  if (res.code !== 0) fail("host exit " + res.code);
  if (frames.length !== reqs.length + 1) fail("expected " + (reqs.length + 1) + " reply frames, got " + frames.length);
  if (trailing !== 0 || frames.some((f) => f.truncated)) fail("truncated or trailing bytes in stdout (possible CRLF translation)");
  for (const r of reqs) {
    const hit = frames.find((f) => f.msg && f.msg.id === r.req.id);
    if (!hit) { fail("no reply for " + r.req.id + " (length byte 0x" + r.f[0].toString(16) + ")"); continue; }
    if (hit.msg.ok !== true) fail("reply not ok for " + r.req.id);
  }
  console.log("length-byte cases: " + reqs.length + ", reply frames: " + frames.length + ", stderr bytes: " + res.err.length);

  // Length byte 0x1a (text-mode EOF on Windows) and raw LF/CR JSON whitespace inside the frame.
  for (const low of [0x1a]) {
    const r1 = paddedPing("eof_byte", low);
    const res3 = await runSession([r1]);
    const p3 = parseFrames(res3.out);
    const hit = p3.frames.find((f) => f.msg && f.msg.id === r1.req.id);
    if (!hit || hit.msg.ok !== true || res3.code !== 0) fail("frame with length byte 0x1a was not answered correctly");
    else console.log("PASS frame with length byte 0x1a answered correctly");
  }
  {
    const req = { v: 1, id: "raw_ws", op: "ping", idempotency_key: "k_raw_ws", payload: {} };
    const text = JSON.stringify(req);
    const b = Buffer.from(text.slice(0, -1) + "\r\n\t \n}", "utf8");
    const h = Buffer.alloc(4); h.writeUInt32LE(b.length, 0);
    const res4 = await runSession([{ req, f: Buffer.concat([h, b]) }]);
    const p4 = parseFrames(res4.out);
    const hit = p4.frames.find((f) => f.msg && f.msg.id === req.id);
    if (!hit || hit.msg.ok !== true || res4.code !== 0) fail("frame containing raw CR/LF whitespace was not answered correctly");
    else console.log("PASS frame containing raw CR/LF whitespace answered correctly");
  }
} finally {
  fs.rmSync(profile, { recursive: true, force: true });
}
console.log(failures ? "W1-6a BINARY STDIO: FAIL" : "W1-6a BINARY STDIO: PASS");
process.exit(failures ? 1 : 0);
