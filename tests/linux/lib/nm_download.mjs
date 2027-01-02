#!/usr/bin/env node
// Send N download requests to the BDM native-messaging host, one host process each.
// Usage: node nm_download.mjs HOST_BIN PORT DOWNLOAD_DIR N
// Each request uses the BloodBridge envelope {v:1,id,op:"download",payload:{url,name,size}}.
// The desktop is expected to save the job; whether it asks for a folder depends on
// session settings (README: a new job waits for a destination unless remembered).
// ASSUMPTION: with BLOOD_DM_HOME set, the default folder is <BLOOD_DM_HOME>/Downloads
// (src/app.blood uses local_path(profile, "Downloads") when BLOOD_DM_HOME is set).
import { spawn } from "node:child_process";

const [bin, port, dir, nStr] = process.argv.slice(2);
const N = Number(nStr || 6);
const ORIGIN = "chrome-extension://macpeeljecjfhgmoalgpfckgnjemkdfb/";

function frame(o) {
  const b = Buffer.from(JSON.stringify(o));
  const h = Buffer.alloc(4); h.writeUInt32LE(b.length, 0);
  return Buffer.concat([h, b]);
}

function once(i) {
  return new Promise((resolve) => {
    const name = "load-" + i + ".bin";
    const req = { v: 1, id: "load" + i, op: "download", idempotency_key: "k_load_" + i,
      payload: { url: "http://127.0.0.1:" + port + "/" + name, name, size: 64 * 1024 * 1024 } };
    const c = spawn(bin, [ORIGIN], { stdio: ["pipe", "pipe", "pipe"] });
    let out = Buffer.alloc(0);
    c.stdout.on("data", (d) => { out = Buffer.concat([out, d]); });
    c.stdin.on("error", () => {});
    c.stdin.end(frame(req));
    const timer = setTimeout(() => { c.kill("SIGKILL"); resolve({ i, ok: false, why: "timeout" }); }, 20000);
    c.on("close", (code) => {
      clearTimeout(timer);
      let reply = null;
      if (out.length >= 4) { try { reply = JSON.parse(out.subarray(4, 4 + out.readUInt32LE(0)).toString()); } catch {} }
      resolve({ i, code, reply });
    });
  });
}

let bad = 0;
for (let i = 1; i <= N; i++) {
  const r = await once(i);
  const accepted = r.reply && ((r.reply.data && r.reply.data.accepted === true) || r.reply.accepted === true);
  console.log("download", i, JSON.stringify(r.reply), "exit", r.code, accepted ? "accepted" : "NOT accepted");
  if (!accepted) bad++;
}
process.exit(bad ? 1 : 0);
