#!/usr/bin/env python3
"""W2-2c: prove 10 Hz progress updates from a screen recording (toolkit-agnostic).

Records the X screen with ffmpeg x11grab at 100 fps for --seconds (default 10).
For each progress-bar rectangle, a 100 ms window "changed" if any sampled frame
inside it differs from the last sampled frame of the previous window.
Rule (decision 7): each of the 6 progress bars must change pixels in at least 9 of
any 10 consecutive 100 ms windows, across the whole recording.

--rects "x,y,w,h;x,y,w,h;..." gives the six rectangles in absolute screen pixels.
Find them once per UI build from a screenshot; record them in the spec/plan.
With --pid PID the app window position is added as an offset instead, and rects
are window-relative.

Must run inside Xvfb while the 6 downloads are active. Exit 0 = pass. No retries.
"""
import argparse, os, subprocess, sys, tempfile
import numpy as np

def window_origin(pid):
    title = os.environ.get("BDM_WINDOW_TITLE_RE", "Blood Download Manager")
    ids = subprocess.run(["xdotool", "search", "--name", title], capture_output=True, text=True).stdout.split()
    for wid in ids:
        geo = subprocess.run(["xwininfo", "-id", wid], capture_output=True, text=True).stdout
        vals = {}
        for line in geo.splitlines():
            for k in ("Absolute upper-left X", "Absolute upper-left Y"):
                if k in line:
                    vals[k] = int(line.split()[-1])
        if len(vals) == 2:
            return vals["Absolute upper-left X"], vals["Absolute upper-left Y"]
    return None

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seconds", type=float, default=10)
    ap.add_argument("--rects", required=True)
    ap.add_argument("--window-relative", action="store_true")
    ap.add_argument("--fps", type=int, default=100)
    ap.add_argument("--min-changed", type=int, default=9)
    ap.add_argument("--save")
    a = ap.parse_args()
    rects = [tuple(int(v) for v in r.split(",")) for r in a.rects.split(";") if r.strip()]
    if len(rects) != 6:
        print("FAIL: need exactly 6 rectangles, got", len(rects)); return 1
    ox = oy = 0
    if a.window_relative:
        o = window_origin(None)
        if o is None:
            print("FAIL: app window not found"); return 1
        ox, oy = o
    screen = os.environ.get("BDM_SCREEN", "1920x1080")
    W, H = [int(v) for v in screen.split("x")]
    out = a.save or tempfile.mktemp(suffix=".mkv")
    subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "x11grab", "-framerate", str(a.fps), "-video_size", screen,
                    "-i", os.environ["DISPLAY"], "-t", str(a.seconds), "-fps_mode", "passthrough", "-y", out], check=True)
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", out, "-fps_mode", "passthrough", "-f", "rawvideo",
                          "-pix_fmt", "gray", "-"], capture_output=True).stdout
    n = len(raw) // (W * H)
    frames = np.frombuffer(raw[:n * W * H], dtype=np.uint8).reshape(n, H, W)
    per_window = max(1, a.fps // 10)
    windows = n // per_window
    print("frames=%d windows=%d (100 ms each)" % (n, windows))
    if windows < 10:
        print("FAIL: fewer than 10 windows recorded"); return 1
    ok = True
    for idx, (x, y, w, h) in enumerate(rects):
        x0, y0 = x + ox, y + oy
        changed = []
        prev = frames[per_window - 1, y0:y0 + h, x0:x0 + w]
        for k in range(1, windows):
            seg = frames[k * per_window:(k + 1) * per_window, y0:y0 + h, x0:x0 + w]
            diff = any(not np.array_equal(f, prev) for f in seg)
            changed.append(diff)
            prev = seg[-1]
        worst = min(sum(changed[i:i + 10]) for i in range(0, len(changed) - 9))
        status = "PASS" if worst >= a.min_changed else "FAIL"
        if worst < a.min_changed:
            ok = False
        print("bar %d rect=%s changed_windows=%d/%d worst_10_window_run=%d %s" % (idx + 1, (x, y, w, h), sum(changed), len(changed), worst, status))
    print("W2-2c 10 HZ REFRESH: " + ("PASS" if ok else "FAIL"))
    return 0 if ok else 1

if __name__ == "__main__":
    sys.exit(main())
