# Wish 2: The Linux desktop app works

> **NOT IN RELEASE GATE UNTIL OWNER DECIDES.** The owner has not chosen between GTK4 and Blood's own UI, and has not decided whether the desktop app ships in the first release (decision 1). The CI jobs for Wish 2 use continue-on-error: true.

Repository: https://github.com/hanisbad/Blood-Download-manager, main at 51cacd8.
Wish as given: "The Linux desktop app works."
This spec is toolkit-agnostic.
Updated: Saturday 2 Jan 2027, about 20:45 WIB (UTC+7), with the Researcher's decisions.

Repo layout (decision 10): Linux binary `dist/linux/blooddm`; specs `specs/linux/`; checks `tests/linux/`; CI `.github/workflows/linux.yml`.

## 1. Context (facts)

- The Windows desktop is Win32 plus GDI/GDI+ drawing (src/windows.blood, src/drawing.blood).
- The GTK4 prototype is at /workspace/linux-ui-proto/proto-b-gtk4/. It draws a fixed Classic list of 6 rows and updates them every 100 ms unless BDM_IDLE is set. In its default state only rows 1-3 are downloading; row 4 is paused and rows 5-6 are complete. It has no add URL, sort, save dialog or download engine.

## 2. Measurement rules

Display: Xvfb, screen 1920x1080x24, started with xvfb-run -a. GDK_BACKEND=x11.
Profile: each launch gets a fresh temp folder in BLOOD_DM_HOME.
Flake policy: one failure fails. No retries.

### W2-1 First frame, median under 150 ms over 5 runs
Measured from outside the app (decision 9): time from immediately before exec until the first captured screen frame in which the app window shows real content. The screen is recorded with ffmpeg x11grab; a root-background colour change just before launch is the sync marker.
Pass: median of 5 launches < 150 ms.
**This gate runs ONLY on a dedicated CI runner** (job wish2-first-frame-dedicated, labels [self-hosted, bdm-dedicated]). It never runs on a shared machine or on the shared agent box. Numbers from the shared box are informational only.
Script: tests/linux/wish2_measure.py first-frame --runs 5 --limit 150.

### W2-2 CPU and memory
CPU% = (change in utime+stime of the app and its children) / wall time x 100, from /proc. 100% = one core.
Memory (decision 3): peak **RSS** must stay under 150 MiB, because RSS is the number users see. PSS is printed for information only. wish2_measure.py defaults to --memory rss.
- W2-2a Idle: 5 s warm-up, then 60 s sampling. Pass: CPU < 0.5% and peak RSS < 150 MiB.
- W2-2b Load: 6 real downloads from the local origin, handed over through the native-messaging host, all transferring during 60 s of sampling. Pass: CPU < 10%, peak RSS < 150 MiB, staged bytes grew, app alive.
- W2-2c 10 Hz refresh, proven from the screen recording (decision 7): record the screen at 100 fps for 10 s while the 6 downloads run. Split time into 100 ms windows. A window counts as changed for a bar if any sampled frame in it differs from the last frame of the previous window. Each of the 6 progress bars must change pixels in at least 9 of any 10 consecutive windows. The six bar rectangles are given in BDM_PROGRESS_RECTS ("x,y,w,h;..." six times), window-relative or absolute.
Scripts: tests/linux/wish2_measure.py resources, tests/linux/wish2_load.sh, tests/linux/wish2_refresh.py.

### W2-3 200+ scripted UI actions, 0 crashes, 0 toolkit criticals
Actions are sent with xdotool from a JSON plan (tests/linux/plans/). The plan must cover pause/resume, add URL, sort, resize and the save dialog, at least 200 actions.
- GTK4: run with G_DEBUG=fatal-criticals and scan stderr for CRITICAL lines.
- Blood's own UI: TODO, tied to decision 1. The equivalent of a GTK critical is defined only if the owner picks Blood UI (decision 8).
- Any toolkit: segfault, panic, abort or sanitizer lines fail the run.
Script: tests/linux/wish2_actions.py.

### W2-4 Golden screenshot of the Classic view, SSIM >= 0.98
The owner approves the golden Classic screenshot once, taken from the first Linux build that passes every other WISH-2 check (decision 9). Until specs/linux/golden/classic-linux.png exists, CI skips this step.
Script: tests/linux/wish2_measure.py screenshot / compare.

## 3. CI

- wish2-linux-desktop: ubuntu-latest, continue-on-error: true. Runs W2-2a, W2-2b/c, W2-3, W2-4. Does not run W2-1.
- wish2-first-frame-dedicated: dedicated runner only, continue-on-error: true. Runs W2-1.

## 4. Results on the GTK4 prototype (shared box, informational)

See RUN-RESULTS.md.
