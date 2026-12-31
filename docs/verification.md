# Blood 0.6.0 controlled Windows test

28 December 2026 · Windows x64 build 26300 · 120 DPI (125%) · unsigned local beta

## Repaint checks

Run `pwsh -NoProfile -Command "& ./tests/controlled.ps1 -Suites scaling,repaint,resize,download_info"` on an interactive Windows desktop. The repaint test samples the live listbox while another thread requests 24 redraws and changes the window height. It checks the focus outline, row separators, empty Classic grid and footer after switching layouts. It also moves the selection with the mouse and keyboard and checks that Tab clears the outline. A screenshot taken through PrintWindow alone can miss intermediate frames.

The scaling test sends Windows DPI changes from 100% to 250% to an isolated copy of the app. It checks the minimum size and a 3840 × 2160 window, tests a column drag across restart, then posts 120 pointer moves over one second without waiting for individual paints. It measures how long the caption and footer take to reach the final position and samples a stationary row separator during motion. These are simulated DPI changes on a single display. The test leaves desktop settings and the system pointer alone.

The checks passed at 125% scaling in Classic and Modern. The dialog test also verifies that the final character of the initial Save As path is visible. The following measurements and executable hash describe the prior build.

## Earlier download dialog and resize update

The [Download File Info window](browser-folder.png) is a separate native window. On Windows at 125% scaling, the integrated desktop tests exercised all eight edges and corners in Classic, Modern and Compact using targeted window messages. They checked live layout before release, minimum size, Escape, lost capture, signed coordinates, maximize and restore. The dialog tests covered Tab, Enter, Escape, choosing a category, editing a filename, rejecting a device name, keeping a description, Download Later and resuming a byte-verified transfer. A burst during editing preserved the path and note. Closing that prompt advanced to the next file.

The updated desktop executable has SHA-256 `68ca7bd1a4baa3597d28031302d9afdf5fdda1fd9986b1878b10a87867f6f58c`. Blood ran 19 unit tests, check and lint. The graphical regression suite passed the eight-edge resize test, 100% through 250% scaling checks, 3840 × 2160 layout checks, and continuous pointer streams. The tests used isolated profiles and a local HTTP server. They do not measure Internet speed.

Use `pwsh -NoProfile -Command "& ./tests/controlled.ps1 -Suites resize,download_info,handoff_visibility,folders"` to repeat the focused native checks. Set `$env:BLOOD_TEST_MINIMIZED='1'` for the Chromium command below to exercise a running, minimized manager. The speed-limit test records time from input to status separately from the time between the first HTTP GET and final file creation.

## Earlier 0.6.0 baseline

The remaining results, including the timings and executable hashes in `verified-0.6.0.json`, describe the earlier build before the dialog and resize changes. The release archive hashes are in `SHA256SUMS`.

The desktop passed 18 unit tests, Blood check and lint, and all 20 suites in `tests/controlled.ps1`. Both browser builds passed the 16 shared Node tests and separate live handoff tests. The app and the browser packages used in the live tests came from the portable ZIP. Setup used the same payload and an isolated installation directory and registry namespace. No public release or store submission was performed.

| Check | Observed result |
| --- | --- |
| Destination | A new download waited for a folder. Invalid paths, Cancel, an unchecked choice, a remembered choice, duplicate names, pending jobs and a restart all passed. No second Start button is needed. |
| Background window | With another normal window in front, the same Blood window came forward from Settings and from normal, maximized, minimized and compact states. The first file used a one-time choice. The second selected the session option. Later files started automatically. A rejected handoff left Settings open, and the next accepted handoff recovered after storage became writable. A separate live Firefox test restored the minimized window. |
| Chrome for Testing 161.0.8219.4 | A browser click started the app. One folder selection covered five files of 25,166,141 bytes each. Every byte matched. The single popup grew from 463 to 623 px. Site and file exceptions, disabled handoff, video on/off, failed-link fallback, the favicon, switching between the cat and Blood icons and all 12 popup languages passed. |
| Firefox Nightly 162.0.1 | A temporary add-on launched the app from a closed state. A ZIP went to Blood. An MP4 stayed in Firefox with video disabled and the next MP4 went to Blood once enabled. An excluded PDF and a rejected link stayed in Firefox. All five outputs matched. Indonesian, Arabic and English were checked live. |
| Video context menus | Both browsers hid **Download video with Blood** while capture was off. With capture on, the real right-click command on a playable silent WebM saved a byte-identical file. The Firefox driver used Escape to dismiss a menu that can stay open after a command in headless mode. |
| HTTP | Tests exercised mixed and missing range support, retries, stale validators, wrong digests, cancellation, interrupted reads, session restart, live rate changes and preserving existing files. A 256 MiB plus 3,691 byte transfer reused 7,340,032 bytes after a restart with a different connection limit. A 512 MiB plus 151 byte file stopped during SHA-256 verification resumed with zero additional network bytes when its checksum was supplied. A one-byte mutation failed verification and Retry recovered a clean file. |
| Torrents | A local libtorrent seed served a .torrent, a magnet with peer metadata and a multi-file transfer. Stop, restart, resumption from staged pieces, final publication and content checks passed. |
| Desktop | Both styles completed a real download via Add URL, Stop, Preview in a narrow window and Resume. Tests also covered first use, dark and light, neutral mode, settings persistence, folder and category filters, sort order, scheduler, deletion and animation states. Native captures checked all eight layout, theme and brightness combinations. Classic keeps the site icon in Source while retaining the file-type icon in File Name. |
| Languages | The generator checked 243 desktop and 30 extension messages per language for 12 languages. The live desktop test switched all 12 with the destination prompt open, checked the saved language on restart and verified fallback to English. |
| Setup | Verified 12 languages and four browser combinations across the installation matrix. Checked invalid options, a locked app, foreign registrations, silent upgrades, a portable switch and restoration, and uninstall. The interactive wizard and installed offline guide passed with seven screenshots and navigation at 1156, 788 and 360 px. |
| Installed app | An Indonesian first run used the default Blood theme, restored from minimized on an incoming request and saved to a Unicode path. After changing to English and upgrading the install with a German default, the app stayed in English and preserved the Blood theme. The test changed layouts in View, changed themes and checked the window and shortcut icons after upgrades. Uninstall preserved the profile and both files, then removed the temporary data. |

The setup choices use the Classic and Modern views with the same sample history. The red drop and cat captures show an active local transfer. The desktop screenshots show six fixture history entries plus a real 24 MiB plus 317 byte local transfer. The [red view](classic-blood-idm.png) and [neutral view](classic-neutral-idm.png) are 1156 × 580. The [narrow red](classic-blood-narrow.png) and [narrow neutral](classic-neutral-narrow.png) views are 788 × 450. The [installation guide](browser-install.html) uses real wizard, browser and folder-prompt captures.

## Performance

A local HTTP server repeated a deterministic 1 MiB block to produce 1,073,741,824 bytes. Each run started a new Blood process with an expected SHA-256 digest, no rate limit and a 32-request maximum. The timer includes startup, writing the file, Blood’s digest check and an independent full-file read and SHA-256 verification by Python. It excludes generating the expected digest. Each output was removed after verification.

| Run | Elapsed | Effective rate | Peak concurrent requests | SHA-256 |
| --- | ---: | ---: | ---: | --- |
| 1 | 2.850 s | 359.29 MiB/s | 8 | Matched |
| 2 | 3.451 s | 296.74 MiB/s | 8 | Matched |
| 3 | 2.997 s | 341.64 MiB/s | 8 | Matched |

The six-run packaged-build median was **3.0957 s** or **331.12 MiB/s**. This measures loopback, storage and verification together. No IDM or MDM run was part of this measurement. A paired local comparison measured 1.853 s median app completion for Blood versus 2.031 s for the earlier Blood build across six alternating runs, an 8.8% reduction on this fixture. It does not establish an advantage over IDM or MDM. The server, network and disk can dominate Internet downloads.

For startup, each executable received one warm-up followed by 16 alternating launches with an empty, preconfigured classic queue. Measurement ended when a visible app window with the expected controls answered a synchronous Windows message. Memory was sampled about 190 ms later.

| Build | Median startup | p95 | Median working set | Median private memory |
| --- | ---: | ---: | ---: | ---: |
| Earlier local desktop build | 133.42 ms | 248.07 ms | 23.03 MiB | 7.17 MiB |
| Packaged 0.6.0 | 129.59 ms | 255.92 ms | 18.05 MiB | 6.39 MiB |

The packaged build used about 21.6% less working-set memory and 10.0% less private memory in this rerun. Startup remained above the 50 ms goal. The earlier binary is identified in [the measurement record](verified-0.6.0.json), which also contains individual startup samples.

## Reproduce

Run the following from the extracted **source** tree in PowerShell 7 with the app built as described in the README. Run the desktop suites sequentially on an interactive Windows desktop. They use a separate window class, local servers and temporary profiles. Close any other test window first. The browser tests refuse to take over existing Chromium or Mozilla host registrations. Use a fresh Windows test account if needed.

```powershell
node locales/generate.mjs --check
Push-Location src
blood check
blood test
blood lint
Pop-Location
node --test tests/extensions.cjs
pwsh -NoProfile -File tests/controlled.ps1
py -B tests/large_compare.py --blood-only --blood dist/BloodDM.exe --size-gib 1 --runs 6 --report .controlled/measurements.json
py -B tests/startup.py dist/BloodDM.exe 16
uv run --no-project --python 3.13 --with libtorrent==2.1.3 -- python -B tests/torrent.py dist/BloodDM.exe
py -B tests/release.py
```

An optional final argument to `tests/startup.py` supplies a second executable for a paired comparison. Use `--previous path\to\older.exe` with `tests/large_compare.py` to alternate builds. Older executables are identified by hash in the measurement record and excluded from the archives. BloodPeer.dll was rebuilt from source and exercised against a local peer. The desktop was built with Blood 0.0.25 and Clang. PowerShell 7.7.1, Python 3.14.2, Pillow 13.0.0, Node 26.13.1 and NSIS 3.13 were used here.

The browser and wizard checks also use Playwright 1.66.1 with its full Chromium and Firefox binaries, Selenium 4.55.0, geckodriver 0.37.1 and FFmpeg 9.1 with libvpx. Set these up in a disposable environment. Put geckodriver and FFmpeg on PATH. The Chrome context-menu test needs a visible desktop. Firefox uses a temporary test profile and the privileged WebDriver context for the browser’s own menu. These tests do not need the browser’s saved sessions or cookies.

```powershell
New-Item -ItemType Directory -Force .controlled | Out-Null
$chrome = node -p "require('playwright').chromium.executablePath()"
$firefox = node -p "require('playwright').firefox.executablePath()"
$gecko = (Get-Command geckodriver).Source
py -B tests/browser.py dist/BloodDM.exe "$chrome" dist/chrome .controlled/browser.png
py -B tests/chrome_menu.py dist/BloodDM.exe "$chrome" dist/chrome
py -B tests/firefox_live.py dist/BloodDM.exe "$firefox" "$gecko" --extension dist/firefox --out .controlled --video-menu
pwsh -NoProfile -File installer/test.ps1
py -B tests/setup_screens.py .controlled --check-guide
py -B tests/setup_switch.py
py -B tests/installed.py
```

## Handoff, queue and recovery checks

After building BloodDM, run these from the repository root on Windows with MinGW GCC, Python, Blood and Clang on PATH. The helper creates a separate desktop for each suite and leaves the input desktop alone.

```powershell
New-Item -ItemType Directory -Force .verify | Out-Null
gcc -municode tests/isolated.c -o .verify/isolated.exe -luser32
if ($LASTEXITCODE) { throw 'Private desktop helper build failed' }
$python = py -c "import sys; print(sys.executable)"
foreach ($suite in 'host','handoff_race','queue_tools','large_paths','checksummed') {
    & .\.verify\isolated.exe $python -X utf8 -B "tests/$suite.py" .\dist\BloodDM.exe
    if ($LASTEXITCODE) { throw "Failed $suite" }
}
$env:BLOOD_CC = 'clang'
& .\.verify\isolated.exe $python -X utf8 -B tests/recovery.py
if ($LASTEXITCODE) { throw 'Failed recovery' }
```

- `handoff_race.py` relays requests between temporary profiles of the supplied executable. It delays the claim or reply, drops a reply and holds an unrelated lock. Each case checks the saved queue and reopens the app.
- `host.py`, `queue_tools.py` and `torrent.py` block queue replacement to check rollback and retention. The torrent suite needs the separate libtorrent environment described above.
- `recovery.py` builds a temporary copy with a test adapter that rejects aligned writes after the first successful block. It checks the next HTTP requests and every output byte for full, unvalidated range and validated range responses. This requires a local volume that supports direct I/O.

## Scope and open checks

- The native Windows installer and app are unsigned. The interactive tests used the private installer build, which redirects the registry and install directory, creates only a private test shortcut and defaults the launch checkbox to off. The public installer was built and hashed. It was not installed into the personal Windows profile.
- Chrome requires loading the unpacked extension. Firefox uses a [temporary extension](https://extensionworkshop.com/documentation/develop/temporary-installation-in-firefox/) that must be reloaded after restart. Browser tests used automated test builds and a local server. Store signing, managed browsers and public sites with custom authentication remain outside these checks.
- Capture covers direct HTTP(S) file URLs. Streaming playlists, encrypted players and sites requiring a browser session are outside its scope. The browser can finish very small files before handoff. Windows can restrict foreground changes in other sessions, for elevated windows or in exclusive full-screen apps.
- The screenshots were taken at 125% Windows scaling. The scaling test simulates 100% through 250% and 3840 × 2160 geometry, while physical multi-monitor transitions still need testing. High contrast and screen-reader navigation still need testing. The translations need native review. Some diagnostics remain in English. Guide text is localized across all 12 languages, with English screenshots, and the desktop stays left-to-right. The browser popup supports Arabic right-to-left layout.
