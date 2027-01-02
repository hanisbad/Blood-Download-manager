#!/usr/bin/env python3
"""Wish 2 measurement harness (toolkit-agnostic), driven from outside the app.

Subcommands:
  first-frame  --runs 5         median time from exec to first painted frame
  resources    --mode idle|load --seconds N   CPU% and memory (RSS gate, PSS info)
  screenshot   --out FILE       capture the app window
  actions      --count 200      scripted UI actions with crash/critical checks
  compare      A B              SSIM between two PNGs

Environment:
  BDM_LINUX_BIN   path to the Linux desktop binary (required)
  BDM_PROFILE_ENV name of the env var that isolates the profile (default BLOOD_DM_HOME)
  BDM_WINDOW_TITLE_RE  regex for the main window title (default "Blood Download Manager")
  BDM_PAUSE_XY    "x,y" click point of the Pause/Resume toolbar button, window-relative
  BDM_TOOLKIT     gtk | blood-ui | other  (selects the critical-message patterns)

Must run inside an X server (e.g. xvfb-run -a -s "-screen 0 1920x1080x24").
Exit 0 = pass, 1 = fail. No retries.
"""
import argparse, json, os, re, signal, statistics, subprocess, sys, tempfile, time

CLK = os.sysconf("SC_CLK_TCK")

def env_bin():
    b = os.environ.get("BDM_LINUX_BIN")
    if not b or not os.path.isfile(b):
        sys.exit("BDM_LINUX_BIN must point to the Linux desktop binary")
    return os.path.abspath(b)

def launch(extra_env=None):
    profile_var = os.environ.get("BDM_PROFILE_ENV", "BLOOD_DM_HOME")
    profile = tempfile.mkdtemp(prefix="bdm-wish2-")
    env = dict(os.environ, **{profile_var: profile})
    env.setdefault("GDK_BACKEND", "x11")
    if extra_env:
        env.update(extra_env)
    err = open(os.path.join(profile, "stderr.log"), "wb")
    t0 = time.monotonic()
    p = subprocess.Popen([env_bin()], env=env, stdout=subprocess.DEVNULL, stderr=err, start_new_session=True)
    return p, t0, profile

def stop(p):
    if p.poll() is None:
        try:
            os.killpg(p.pid, signal.SIGTERM)
            p.wait(timeout=5)
        except Exception:
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except Exception:
                pass
            p.wait()

def find_window(pid, timeout):
    title = os.environ.get("BDM_WINDOW_TITLE_RE", "Blood Download Manager")
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        out = subprocess.run(["xdotool", "search", "--all", "--pid", str(pid), "--name", title],
                             capture_output=True, text=True).stdout.split()
        if not out:
            out = subprocess.run(["xdotool", "search", "--name", title], capture_output=True, text=True).stdout.split()
        for wid in out:
            info = subprocess.run(["xwininfo", "-id", wid], capture_output=True, text=True).stdout
            if "Map State: IsViewable" in info:
                return wid
        time.sleep(0.002)
    return None

def grab(wid):
    from PIL import Image
    import io
    raw = subprocess.run(["import", "-window", wid, "png:-"], capture_output=True).stdout
    if not raw:
        return None
    return Image.open(io.BytesIO(raw)).convert("RGB")

def painted(img):
    if img is None:
        return False
    colors = img.getcolors(maxcolors=1 << 20)
    return colors is not None and len(colors) >= 8

def descendants(pid):
    kids = {}
    for d in os.listdir("/proc"):
        if not d.isdigit():
            continue
        try:
            stat = open(f"/proc/{d}/stat").read()
            ppid = int(stat[stat.rfind(")") + 2:].split()[1])
            kids.setdefault(ppid, []).append(int(d))
        except Exception:
            pass
    out, stack = [], [pid]
    while stack:
        x = stack.pop()
        out.append(x)
        stack.extend(kids.get(x, []))
    return out

def cpu_ticks(pid):
    total = 0
    for p in descendants(pid):
        try:
            stat = open(f"/proc/{p}/stat").read()
            f = stat[stat.rfind(")") + 2:].split()
            total += int(f[11]) + int(f[12])
        except Exception:
            pass
    return total

def mem_kb(pid):
    pss = rss = 0
    for p in descendants(pid):
        try:
            for line in open(f"/proc/{p}/smaps_rollup"):
                if line.startswith("Pss:"):
                    pss += int(line.split()[1])
                elif line.startswith("Rss:"):
                    rss += int(line.split()[1])
        except Exception:
            pass
    return pss, rss

def critical_patterns():
    tk = os.environ.get("BDM_TOOLKIT", "other")
    pats = [r"Segmentation fault", r"panicked", r"Aborted", r"AddressSanitizer"]
    if tk == "gtk":
        pats += [r"\b(Gtk|GLib|GLib-GObject|GLib-GIO|Gdk|GdkPixbuf|Pango|GStreamer)-?(CRITICAL|ERROR)\b", r"CRITICAL \*\*"]
    elif tk == "blood-ui":
        # ASSUMPTION: Blood's UI library reports faults on stderr with these words. Confirm with owner/Researcher.
        pats += [r"(?i)\b(ui|render|gpu)\b.*\b(error|fatal)\b"]
    return [re.compile(p) for p in pats]

def scan_stderr(profile):
    try:
        text = open(os.path.join(profile, "stderr.log"), "rb").read().decode("utf8", "replace")
    except FileNotFoundError:
        return []
    return [line for line in text.splitlines() if any(p.search(line) for p in critical_patterns())]

def _pts(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries", "frame=pts_time",
                          "-of", "csv=p=0", path], capture_output=True, text=True).stdout.split()
    return [float(x.rstrip(",")) for x in out if x.strip()]

def first_frame_once(fps=60):
    """External, toolkit-agnostic first-frame time.

    t0 = monotonic clock immediately before exec of the app.
    A sync marker is made by turning the X root background from black to white
    immediately before exec (tm). The screen is recorded with ffmpeg x11grab.
    first frame = first recorded frame in which the app's window rectangle
    contains >= 8 distinct gray levels (i.e. real content, not an empty surface).
    Result = (pts[first] - pts[marker]) + (tm - t0), in ms.
    Resolution is one frame period (about 16.7 ms at 60 fps).
    """
    import numpy as np
    subprocess.run(["xsetroot", "-solid", "black"], check=True)
    out = tempfile.mktemp(suffix=".mkv")
    rec = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-f", "x11grab", "-framerate", str(fps),
                            "-video_size", os.environ.get("BDM_SCREEN", "1920x1080"), "-i", os.environ["DISPLAY"],
                            "-fps_mode", "passthrough", "-y", out],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.PIPE)
    time.sleep(0.8)
    tm = time.monotonic()
    subprocess.run(["xsetroot", "-solid", "white"], check=True)
    p, t0, profile = launch()
    try:
        wid = find_window(p.pid, 10)
        if wid is None:
            return None, "no viewable window within 10 s"
        time.sleep(1.5)
        geo = subprocess.run(["xwininfo", "-id", wid], capture_output=True, text=True).stdout
        def val(k):
            for line in geo.splitlines():
                if k in line:
                    return int(line.split()[-1])
        x, y = val("Absolute upper-left X"), val("Absolute upper-left Y")
        w, h = val("Width:"), val("Height:")
        if p.poll() is not None:
            return None, "app exited early with %s" % p.returncode
    finally:
        stop(p)
    time.sleep(0.3)
    rec.stdin.write(b"q"); rec.stdin.flush(); rec.wait(timeout=10)
    W, H = [int(v) for v in os.environ.get("BDM_SCREEN", "1920x1080").split("x")]
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", out, "-fps_mode", "passthrough",
                          "-f", "rawvideo", "-pix_fmt", "gray", "-"], capture_output=True).stdout
    pts = _pts(out)
    os.unlink(out)
    n = min(len(raw) // (W * H), len(pts))
    frames = np.frombuffer(raw[:n * W * H], dtype=np.uint8).reshape(n, H, W)
    marker = first = None
    for i in range(n):
        if marker is None and frames[i, H - 80:H - 10, W - 120:W - 10].mean() > 200:
            marker = i
        if marker is not None:
            crop = frames[i, max(y, 0):min(y + h, H), max(x, 0):min(x + w, W)]
            if crop.size and len(np.unique(crop)) >= 8:
                first = i
                break
    subprocess.run(["xsetroot", "-solid", "black"])
    if marker is None or first is None:
        return None, "marker or painted frame not found (marker=%s, first=%s)" % (marker, first)
    return (pts[first] - pts[marker]) * 1000 + (tm - t0) * 1000, None

def cmd_first_frame(a):
    results = []
    for i in range(a.runs):
        ms, err = first_frame_once()
        if ms is None:
            print("run %d: %s" % (i + 1, err)); return 1
        results.append(ms)
        print("run %d: first painted frame %.1f ms" % (i + 1, ms))
    med = statistics.median(results)
    print("median first painted frame: %.1f ms over %d runs (limit %s ms)" % (med, a.runs, a.limit))
    return 0 if med < a.limit else 1

def cmd_resources(a):
    extra = {"BDM_IDLE": "1"} if (a.mode == "idle" and a.proto_idle_flag) else None
    p, t0, profile = launch(extra)
    try:
        wid = find_window(p.pid, 10)
        if wid is None:
            print("no viewable window"); return 1
        time.sleep(a.warmup)
        c0, w0 = cpu_ticks(p.pid), time.monotonic()
        samples = []
        end = w0 + a.seconds
        while time.monotonic() < end:
            time.sleep(1)
            samples.append(mem_kb(p.pid))
        c1, w1 = cpu_ticks(p.pid), time.monotonic()
        cpu = (c1 - c0) / CLK / (w1 - w0) * 100
        pss = max(s[0] for s in samples) / 1024
        rss = max(s[1] for s in samples) / 1024
        alive = p.poll() is None
        print(f"mode={a.mode} window={w1-w0:.1f}s cpu={cpu:.2f}% (100% = one core) peak_rss={rss:.1f} MiB (gate) peak_pss={pss:.1f} MiB (info) alive={alive}")
        bad = scan_stderr(profile)
        if bad:
            print("critical/fault lines:", bad[:5])
        ok = alive and not bad and cpu < a.cpu_limit and (pss if a.memory == "pss" else rss) < a.mem_limit
        return 0 if ok else 1
    finally:
        stop(p)

def cmd_screenshot(a):
    p, t0, profile = launch()
    try:
        wid = find_window(p.pid, 10)
        if wid is None:
            print("no viewable window"); return 1
        time.sleep(a.settle)
        img = grab(wid)
        if img is None:
            print("capture failed"); return 1
        img.save(a.out)
        print(f"saved {a.out} {img.size}")
        return 0
    finally:
        stop(p)

def ssim(a_img, b_img):
    import numpy as np
    from PIL import Image
    A = np.asarray(a_img.convert("L"), dtype=np.float64)
    B = np.asarray(b_img.convert("L"), dtype=np.float64)
    if A.shape != B.shape:
        return None
    # Wang et al. 2004 SSIM, 11x11 Gaussian window sigma 1.5, K1=0.01 K2=0.03, L=255.
    r = 5
    x = np.arange(-r, r + 1)
    g = np.exp(-(x ** 2) / (2 * 1.5 ** 2)); g /= g.sum()
    def filt(M):
        P = np.pad(M, r, mode="reflect")
        T = np.apply_along_axis(lambda m: np.convolve(m, g, mode="valid"), 0, P)
        return np.apply_along_axis(lambda m: np.convolve(m, g, mode="valid"), 1, T)
    C1, C2 = (0.01 * 255) ** 2, (0.03 * 255) ** 2
    muA, muB = filt(A), filt(B)
    sA = filt(A * A) - muA ** 2
    sB = filt(B * B) - muB ** 2
    sAB = filt(A * B) - muA * muB
    S = ((2 * muA * muB + C1) * (2 * sAB + C2)) / ((muA ** 2 + muB ** 2 + C1) * (sA + sB + C2))
    return float(S[r:-r, r:-r].mean())

def cmd_compare(a):
    from PIL import Image
    v = ssim(Image.open(a.a), Image.open(a.b))
    if v is None:
        print("size mismatch"); return 1
    print(f"SSIM={v:.5f} (limit >= {a.limit})")
    return 0 if v >= a.limit else 1

def cmd_actions(a):
    p, t0, profile = launch()
    try:
        wid = find_window(p.pid, 10)
        if wid is None:
            print("no viewable window"); return 1
        time.sleep(1)
        px, py = [int(v) for v in os.environ.get("BDM_PAUSE_XY", "137,50").split(",")]
        done = 0
        script = a.script
        for i in range(a.count):
            if p.poll() is not None:
                print(f"app exited after {done} actions with code {p.returncode}"); return 1
            step = script[i % len(script)] if script else "pause"
            if step == "pause":
                subprocess.run(["xdotool", "mousemove", "--window", wid, str(px), str(py), "click", "1"])
            elif step == "resize":
                w, h = (1100, 520) if (i // len(script)) % 2 == 0 else (980, 440)
                subprocess.run(["xdotool", "windowsize", wid, str(w), str(h)])
            elif step == "sort":
                subprocess.run(["xdotool", "key", "--window", wid, "ctrl+s"])  # placeholder binding; see spec
            done += 1
            time.sleep(a.gap)
        time.sleep(0.5)
        alive = p.poll() is None
        bad = scan_stderr(profile)
        print(f"actions={done} alive={alive} exit={p.returncode} critical_lines={len(bad)}")
        for line in bad[:5]:
            print("  ", line)
        return 0 if alive and not bad and done == a.count else 1
    finally:
        stop(p)

def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("first-frame"); f.add_argument("--runs", type=int, default=5); f.add_argument("--limit", type=float, default=150)
    r = sub.add_parser("resources"); r.add_argument("--mode", choices=["idle", "load"], default="idle")
    r.add_argument("--seconds", type=float, default=60); r.add_argument("--warmup", type=float, default=5)
    r.add_argument("--cpu-limit", type=float, default=0.5); r.add_argument("--mem-limit", type=float, default=150)
    r.add_argument("--memory", choices=["pss", "rss"], default="rss")  # decision 3: RSS is the gate; PSS printed for information
    r.add_argument("--proto-idle-flag", action="store_true", help="prototype only: set BDM_IDLE=1 for idle mode")
    s = sub.add_parser("screenshot"); s.add_argument("--out", required=True); s.add_argument("--settle", type=float, default=1.5)
    c = sub.add_parser("compare"); c.add_argument("a"); c.add_argument("b"); c.add_argument("--limit", type=float, default=0.98)
    x = sub.add_parser("actions"); x.add_argument("--count", type=int, default=200); x.add_argument("--gap", type=float, default=0.1)
    x.add_argument("--script", nargs="*", default=None)
    a = ap.parse_args()
    fn = {"first-frame": cmd_first_frame, "resources": cmd_resources, "screenshot": cmd_screenshot,
          "compare": cmd_compare, "actions": cmd_actions}[a.cmd]
    sys.exit(fn(a))

if __name__ == "__main__":
    main()
