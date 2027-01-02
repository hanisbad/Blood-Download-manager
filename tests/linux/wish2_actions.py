#!/usr/bin/env python3
"""Wish 2 / W2-3: scripted UI actions, toolkit-agnostic.

Reads an action plan (JSON) so the same runner works for GTK4 or Blood's UI.
Each step is an external X11 event (click, key, resize) plus an optional
post-condition checked from outside the app:
  - "alive": process still running
  - "shot_changes": window capture differs from before the step
  - "shot_same": window capture is unchanged
  - "window_size": [w, h]

Plan format:
{"steps": [{"do": "click", "x": 137, "y": 50, "expect": "shot_changes"},
           {"do": "key", "key": "ctrl+n", "expect": "shot_changes"},
           {"do": "resize", "w": 1100, "h": 520, "expect": "window_size"}],
 "repeat": 20}

Pass = every step ran, every post-condition held, app alive at the end,
exit not caused by a signal, and no toolkit critical/fault line on stderr.
Toolkit criticals: BDM_TOOLKIT=gtk checks GTK/GLib/Gdk/Pango CRITICAL lines
(G_DEBUG=fatal-criticals is also set, so a GTK critical aborts the process).
BDM_TOOLKIT=blood-ui checks the Blood UI fault patterns listed in the spec.
"""
import argparse, json, os, signal, subprocess, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wish2_measure as m

def shot(wid):
    img = m.grab(wid)
    return img.tobytes() if img else None

def size(wid):
    geo = subprocess.run(["xwininfo", "-id", wid], capture_output=True, text=True).stdout
    w = h = None
    for line in geo.splitlines():
        if "Width:" in line: w = int(line.split()[-1])
        if "Height:" in line: h = int(line.split()[-1])
    return [w, h]

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", required=True)
    ap.add_argument("--count", type=int, default=200)
    ap.add_argument("--gap", type=float, default=0.15)
    a = ap.parse_args()
    plan = json.load(open(a.plan))
    steps = plan["steps"]
    if os.environ.get("BDM_TOOLKIT") == "gtk":
        os.environ["G_DEBUG"] = "fatal-criticals"
    p, t0, profile = m.launch()
    failures = []
    done = 0
    try:
        wid = m.find_window(p.pid, 10)
        if wid is None:
            print("FAIL: no viewable window"); return 1
        time.sleep(1.5)
        while done < a.count:
            st = steps[done % len(steps)]
            if p.poll() is not None:
                failures.append(f"app exited after {done} actions, code {p.returncode}"); break
            before = shot(wid)
            if st["do"] == "click":
                subprocess.run(["xdotool", "mousemove", "--window", wid, str(st["x"]), str(st["y"]), "click", "1"])
            elif st["do"] == "key":
                subprocess.run(["xdotool", "key", "--window", wid, st["key"]])
            elif st["do"] == "type":
                subprocess.run(["xdotool", "type", "--window", wid, st["text"]])
            elif st["do"] == "resize":
                subprocess.run(["xdotool", "windowsize", wid, str(st["w"]), str(st["h"])])
            else:
                failures.append(f"unknown step {st['do']}"); break
            time.sleep(a.gap)
            done += 1
            exp = st.get("expect")
            after = shot(wid)
            if exp == "shot_changes" and before == after:
                failures.append(f"action {done} ({st['do']}): screen did not change")
            elif exp == "shot_same" and before != after:
                failures.append(f"action {done} ({st['do']}): screen changed unexpectedly")
            elif exp == "window_size" and size(wid) != [st["w"], st["h"]]:
                failures.append(f"action {done}: window size {size(wid)} != {[st['w'], st['h']]}")
            if len(failures) >= 10:
                break
        time.sleep(0.5)
        alive = p.poll() is None
        if not alive:
            failures.append(f"app not alive at end, code {p.returncode}")
        bad = m.scan_stderr(profile)
        for line in bad[:5]:
            failures.append("stderr: " + line)
        print(f"actions={done}/{a.count} alive={alive} failures={len(failures)}")
        for f in failures[:15]:
            print("  FAIL:", f)
        return 0 if not failures and done == a.count else 1
    finally:
        m.stop(p)

if __name__ == "__main__":
    sys.exit(main())
