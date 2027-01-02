# Blood Download Manager

A free, open-source Windows x64 download manager. Choose Classic for an IDM-style toolbar with categories and a compact queue, or Modern for a paste bar and larger rows. The desktop, command line, HTTP engine and browser host use [Blood](https://blood-lang.org). The optional torrent module uses libtorrent. Chrome and Firefox run local WebExtensions.

![Blood’s classic toolbar and queue during a loopback transfer](docs/classic-blood-idm.png)

The screenshot shows six example history entries and one live local transfer. Its rate is specific to the test server.

**[Get started](#get-started)** · [1 GiB](#1-gib-downloads) · [256 MiB](#256-mib-downloads-with-all-three-managers) · [24 MiB](#24-mib-downloads-against-idm)

## BloodDM vs. IDM and MDM

### 1 GiB downloads

BloodDM finished **812 ms sooner** than Mister Download Manager (MDM) at default settings. In a separate 1 GiB test against Internet Download Manager (IDM), BloodDM finished **2,558 ms sooner** in a single run.

![Four 1 GiB tests. BloodDM saved 812, 1,203 and 1,098 ms against MDM and 2,558 ms against IDM.](docs/benchmark-1gib.svg)

| Local test | Runs each | BloodDM | Other manager | BloodDM saved |
| --- | ---: | ---: | ---: | ---: |
| Default settings | 3 | **893 ms** | MDM 1,705 ms | **812 ms** |
| Eight connections max per app | 4 | **805 ms** | MDM 2,008 ms | **1,203 ms** |
| Both desktop apps already open | 3 | **887 ms** | MDM 1,985 ms | **1,098 ms** |
| Uncapped | 1 | **3,256 ms** | IDM 5,814 ms | **2,558 ms** |

Compare times **within each row**. The [MDM 0.6.1 tests](docs/mdm-benchmark.md#local-1-gib-comparison) and the [IDM 6.43 build 21 test](docs/performance.md#verified-large-fixtures) used different BloodDM builds, servers and timers. Repeated tests show medians. All files passed SHA-256 verification. These Windows tests used a local HTTP server. Internet speeds depend on the host, connection and disk.

<details>
<summary>1 GiB runs, transfer rates and timing breakdown</summary>

The MDM lab served the same 1,073,741,824 bytes to each app and alternated their order. Times include startup and saving the finished file. The [default](docs/mdm-defaults.json) and [open desktop](docs/mdm-desktop.json) logs include one warm-up per app, excluded below.

| Test | App | Run 1 (ms) | Run 2 (ms) | Run 3 (ms) | Median MiB/s |
| --- | --- | ---: | ---: | ---: | ---: |
| Defaults | BloodDM | 809.540 | 907.630 | 893.105 | 1,146.56 |
| Defaults | MDM | 1,682.518 | 1,859.796 | 1,704.714 | 600.69 |
| Apps open | BloodDM | 886.786 | 932.760 | 806.877 | 1,154.73 |
| Apps open | MDM | 2,206.979 | 1,985.044 | 1,931.150 | 515.86 |

| Test | App | Startup (ms) | Transfer (ms) | Finish (ms) | Requests |
| --- | --- | ---: | ---: | ---: | ---: |
| Defaults | BloodDM | 31.06 | 842 | 20.66 | 10 |
| Defaults | MDM | 58.73 | 1,223 | 412.52 | 13 |
| Apps open | BloodDM | 25.89 | 838 | 22.90 | 11 |
| Apps open | MDM | 38.79 | 1,515 | 480.26 | 12 |

Each phase has its own median, so the columns may not sum to the median total. With eight connections max, BloodDM reached **1,272.38 MiB/s** and MDM reached **509.94 MiB/s**. Only the four-pair summary is available for that setting.

The uncapped test included an independent file check. BloodDM 0.4.0 reached **314.46 MiB/s** with four peak requests and IDM reached **176.12 MiB/s** with eight. Peak working sets were 19.06 MiB and 18.49 MiB, respectively.

</details>

<details>
<summary>Additional 1 GiB, 5 GiB and 10 GiB runs with BloodDM alone</summary>

These runs had no matching IDM or MDM measurement.

| BloodDM test | File | Elapsed time | Rate |
| --- | ---: | ---: | ---: |
| [0.4.0 packaged build](docs/performance.md#verified-large-fixtures) | 1 GiB | 4,280 ms | 239.23 MiB/s |
| [0.6.0 baseline](docs/verified-0.6.0.json), median of 3 | 1 GiB | 3,612.4 ms | 283.46 MiB/s |
| [0.6.0 packaged build](docs/verification.md#performance), median of 6 | 1 GiB | 3,095.7 ms | 331.12 MiB/s |
| [0.4.0 uncapped](docs/performance.md#verified-large-fixtures) | 5 GiB | 26,398 ms | 193.96 MiB/s |
| [0.4.0 uncapped](docs/performance.md#verified-large-fixtures) | 10 GiB | 60,837 ms | 168.32 MiB/s |

The three baseline runs took 3,794, 3,612 and 3,578 ms. The [verification report](docs/verification.md#performance) also records individual runs of 2,850, 3,451 and 2,997 ms and a separate app completion test against an earlier BloodDM build.

</details>

### 256 MiB downloads with all three managers

With a shared **64 MiB/s** limit, BloodDM 0.6.0 saved **323.0 ms** against IDM and **348.6 ms** against MDM at the median. Its median throughput was **7.7% higher than IDM’s** and **8.3% higher than MDM’s**.

![Median times for 256 MiB. BloodDM took 4,212.5 ms, IDM 4,535.5 ms and MDM 4,561.1 ms.](docs/benchmark-256mib.svg)

| Manager | Run 1 (ms) | Run 2 (ms) | Run 3 (ms) | Median (ms) | MiB/s | BloodDM saved |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **BloodDM 0.6.0** | 4,256.6 | 4,212.5 | 4,207.6 | **4,212.5** | 60.77 | — |
| IDM 6.43 build 21 | 9,919.5 | 4,535.5 | 4,532.7 | **4,535.5** | 56.44 | 323.0 ms |
| MDM 0.6.1 | 4,561.1 | 4,558.4 | 4,561.7 | **4,561.1** | 56.13 | 348.6 ms |

We rotated the order each round and ran one app at a time. The timer included launch and shutdown. IDM’s first run may include up to 5,000 ms of waiting for its process to quit. All [nine downloads](docs/benchmark-0.6.0.json) passed SHA-256 verification after timing.

<details>
<summary>256 MiB test settings and request counts</summary>

We automated BloodDM’s Modern desktop window and launched IDM and MDM from the command line. Each run wrote to a fresh folder. BloodDM and MDM each had an eight-connection limit. IDM used its defaults. The server supported byte ranges and supplied neither an ETag nor a Last-Modified header.

| App | GETs in run 1 | Run 2 | Run 3 | Timing ended after |
| --- | ---: | ---: | ---: | --- |
| BloodDM | 1 | 1 | 1 | Closing the desktop window |
| IDM | 11 | 10 | 9 | Requesting exit and waiting up to 5,000 ms |
| MDM | 17 | 17 | 15 | Command exit and file size check |

We divided 256 MiB by each elapsed time in seconds, then compared the unrounded median rates. The chart shows elapsed time, so a shorter bar means a faster download.

</details>

### 24 MiB downloads against IDM

BloodDM 0.4.0 saved **106 ms** at default settings, **286 ms** with four active responses and **292 ms** without a rate limit. Each result is the median of three runs per app against IDM 6.43 build 21.

![Median times for 24 MiB. BloodDM and IDM took 1,596 and 1,702 ms at defaults, 1,573 and 1,859 ms with four responses, and 87 and 379 ms uncapped.](docs/benchmark-24mib.svg)

| Local test | BloodDM | IDM | BloodDM saved | BloodDM MiB/s | IDM MiB/s |
| --- | ---: | ---: | ---: | ---: | ---: |
| Default settings | **1,596 ms** | 1,702 ms | **106 ms** | 15.04 | 14.10 |
| Four active responses max | **1,573 ms** | 1,859 ms | **286 ms** | 15.26 | 12.91 |
| Uncapped | **87 ms** | 379 ms | **292 ms** | 275.27 | 63.31 |

<details>
<summary>All 18 timings for the 24 MiB tests</summary>

The [local server](docs/performance.md#24-mib-head-to-head) sent 25,166,141 bytes per download. In the first two tests each response had its own 4 MiB/s allowance. The server limited the second test to four simultaneous responses. The third test had no rate limit.

| Test | App | Run 1 (ms) | Run 2 (ms) | Run 3 (ms) |
| --- | --- | ---: | ---: | ---: |
| Defaults | BloodDM | 1,608.47 | 1,596.33 | 1,596.19 |
| Defaults | IDM | 1,809.97 | 1,702.37 | 1,619.28 |
| Four responses | BloodDM | 1,591.04 | 1,572.09 | 1,573.09 |
| Four responses | IDM | 1,858.93 | 1,769.40 | 1,912.47 |
| Uncapped | BloodDM | 83.66 | 94.76 | 87.19 |
| Uncapped | IDM | 323.52 | 379.10 | 407.84 |

The [default and uncapped logs](docs/defaults.json) and [four-response log](docs/equal.json) include server timings, request counts and SHA-256 checks for each run.

</details>

## Get started

1. Run [BloodDM-0.6.6-setup-x64.exe](https://github.com/hanisbad/Blood-Download-manager/releases/download/v0.6.6/BloodDM-0.6.6-setup-x64.exe) or extract [BloodDM-0.6.6-windows-x64.zip](https://github.com/hanisbad/Blood-Download-manager/releases/download/v0.6.6/BloodDM-0.6.6-windows-x64.zip) to a permanent folder and open `BloodDM.exe`. The beta is unsigned. Compare the file with [SHA256SUMS](https://github.com/hanisbad/Blood-Download-manager/releases/download/v0.6.6/SHA256SUMS) before installing. If Windows reports a missing `VCRUNTIME140.dll`, install the [Microsoft Visual C++ x64 Redistributable](https://aka.ms/vs/17/release/vc_redist.x64.exe).
2. Choose a language, then click a layout preview. The [Blood preview](docs/setup-blood.png) is the default and uses the red drop. The [Neutral preview](docs/setup-layout.png) switches both previews to the cat. On upgrade, you can keep your current layout and theme independently.
3. Select Chrome, Firefox, both or neither. To finish connecting a browser, follow the [illustrated offline guide](docs/browser-install.html) or [text instructions](docs/browser-install.md). When opening the portable app for the first time, choose **Keep it neutral** or **Show blood visuals**.
4. In Classic choose **Add URL**. In Modern use the paste bar. Paste a direct HTTP or HTTPS link and press **Enter**. In **Download File Info**, edit **Save As** or select **Browse…**. Expand **Details** to see the URL, change the category or add a description. **Start Download** begins the transfer. **Download Later** keeps it paused until you resume it. **Cancel** discards the request.

![The compact Save As prompt with its optional session checkbox](docs/browser-folder.png)

**Use this folder until I exit Blood** starts the waiting downloads and future downloads automatically in that folder. Leave it unchecked to choose for every file. Closing the app expires this permission. Resuming a partial file uses its original location. Name conflicts get a number instead of overwriting files.

## In the desktop app

Use **View → Modern layout** or **View → Classic layout** to switch. **Options → Appearance** in Classic and **Settings → Appearance** in Modern control Neutral mode, light and dark appearance, the mascot, motion, file icons and row density. **View → Language** remembers your choice.

| Layout | Blood | Neutral |
| --- | --- | --- |
| Classic | [Red drop, mixed-color toolbar](docs/layout-classic-blood.png) | [Cat, compact queue](docs/layout-classic-neutral.png) |
| Modern | [Red actions, colored file icons](docs/layout-modern-blood.png) | [Cat, blue water](docs/layout-modern-neutral.png) |

- **Categories** filters the queue by file type, completion state or queue. Click a column heading to sort. Use the filter arrows to narrow results. Drag column boundaries or the category divider to resize. **View → Reset column widths** restores the original widths.
- **Stop**, **Resume**, **Stop All**, **Start Queue** and **Stop Queue** control transfers. Right-click a row for file actions. **Clear done** removes finished history entries and keeps the files. **Clear missing** checks for entries whose files have disappeared. Unavailable folders are skipped.
- **Preview** shows the selected job’s path and transfer details. **View → Files** opens a browser for completed files in Blood’s history. Search by name and filter by type or location. **Show in folder** reveals the file in Explorer. Drag a completed file from Classic, Modern or Files into Explorer or an app that accepts files. The original stays in place.
- **Help → Check for updates** checks this repository’s latest stable GitHub release. A successful check starts a 24-hour wait before the next automatic check. If a check fails, Blood can try again on the next hourly check or when you reopen the app. When an update is available, choose **Open GitHub** to review and download it. Installation stays manual.
- **Add Torrent** accepts magnet links. Its dropdown opens a local `.torrent` file. Keep `BloodPeer.dll` beside the executable. Blood stages files in a separate directory, checks pieces on restart and publishes verified output. The module loads on demand.
- **Scheduler** provides one-shot pause and resume timers for the current session. **Options → Transfers** includes the default destination, connection and rate limits, sound and always-on-top.
- Use **Ctrl+N** or **Ctrl+L** to add a URL, **Ctrl+V** to paste, **Ctrl+B** to add multiple links, **Ctrl+F** to search, **Ctrl+E** for Files and **Ctrl+,** for Options. **Enter** activates the selected row. **Delete** removes it, with confirmation for unfinished transfers. **Esc** dismisses the current prompt or search. Use **Tab** and **Shift+Tab** for keyboard navigation.

## Browser integration

When an eligible download arrives, Blood raises its existing window or opens one compact window. Multiple downloads share that window. A handoff preserves the size and layout of an open manager. Drag an edge or corner to resize. Press Escape during a drag to undo it. A new job waits for your destination unless you have remembered one for this session. The extension checks that Blood can fetch the link independently and only cancels the browser copy after the app has recorded the job.

- **Send downloads to Blood** enables automatic handoff. The right-click menu can send a direct file link manually. **Capture video downloads** is off by default. Enable it to include direct video files and show **Download video with Blood** on a direct video. The extensions do not extract streaming playlists or protected media.
- **Download exceptions** keeps specified websites, subdomains and file extensions in the browser. Private mode and transfers that need credentials remain in the browser. Small Firefox downloads can finish before intervention.
- **Help → Connect Chrome** and **Help → Connect Firefox** register the portable app for the current Windows account. The same choices are under **Options → Tools → Chrome / Firefox**. Reopening a connected popup updates its language and icon from the desktop. A browser restart removes Firefox’s temporary add-on. Repeat the [Firefox step](docs/browser-install.html#firefox) to reload it.
- Setup offers to switch an existing portable registration. Declining keeps the original connection. Uninstalling the new connection restores the prior portable manifest if it is still available. For a portable copy, disconnect before moving it with `BloodDM.exe --disconnect-chrome` or `BloodDM.exe --disconnect-firefox`.
- Chrome uses its [local favicon API](https://developer.chrome.com/docs/extensions/how-to/ui/favicons). The extensions require no access to page contents or cookies. Native messaging is restricted to the packaged extension identities. The browser does not need a local HTTP service.

[English, Spanish, French, German, Brazilian Portuguese, Japanese, Korean, Simplified Chinese, Russian, Turkish, Indonesian and Arabic](locales/languages.json) are available for the desktop, setup and popup. Some diagnostics and technical labels remain in English. The desktop keeps a left-to-right layout. The popup supports right-to-left Arabic. Translation review is welcome.

## Speed and recovery

**Simultaneous files are unlimited by default.** Start another file while a transfer runs, or use **Ctrl+B** to add a batch. Confirm each destination or check **Use this folder until I exit Blood** to start the whole batch in that folder. **Start Queue** resumes paused jobs together. The operating system, disk, server and connection determine how much work can actually run at once. See the [0.6.2 speed tests](docs/speed-0.6.2.md) and [original batch measurements](docs/parallel-downloads.md).

**Settings → Transfers → Speed limit** defaults to **No limits**. A selected limit is shared across active files and adjusts when files start, pause or finish. The available bandwidth still depends on your connection and the server. **Connections per file** lets you choose a maximum of 1, 4, 8, 16 or 32 simultaneous requests. The default is 32. A change applies to the next start or resume. The request count can differ from the number of underlying network sockets.

- The first request can complete a file of up to 8 KiB. On a larger file the engine can keep the returned bytes and request the remaining ranges concurrently.
- For eligible files the engine starts with up to eight active requests. Concurrent files from the same server share the initial range requests, with at least one request per file. When a file starts with one request, the first speed check runs after 100 ms, or 200 ms if files share the server. The engine can expand to eight requests when enough work remains. Further increases require a measured speed gain of over 25%. Retries and an active speed limit suspend expansion. It allocates receive buffers on demand. Writes go straight to their final file offsets.
- The app checks the server's range, length and validator before accepting each part. It retries broken ranges from the last written byte. With a strong ETag and a valid partial file, the first [If-Range](https://www.rfc-editor.org/rfc/rfc9110.html#name-if-range) request can fetch missing bytes immediately. Other resumes check the server first. Adjacent missing sections share requests while saved prefixes stay intact. When the file changes or the server ignores ranges, the app starts fresh.
- Stopping during the final SHA-256 check preserves the complete staged file. Resume verifies it again from the beginning. A locally supplied checksum needs no network request. When a server supplied the checksum, Blood first checks the current version with the server. A failed check leaves the staged bytes unpublished. Retry fetches a clean copy.
- Closing the window pauses the queue. A partial file and a journal named `.blooddm-*.part` and `.blooddm-*.part.json` stay in the destination. Keep both to resume. A completed file is flushed and renamed without replacing an existing destination. The app attempts to mark it as an Internet download on filesystems supporting Windows alternate data streams.
- The queue lives in `%LOCALAPPDATA%\Blood Download Manager\queue.json`. Unfinished links, including any signed query parameters, are stored there in plain text. Completed entries clear the URL. No browser cookies are imported. Treat saved links as private.

See the [download comparisons](#blooddm-vs-idm-and-mdm) for measured times and the [engine details](docs/optimization-matrix.md) for how BloodDM handles different servers.

## Build and test

The Blood workspace contains the desktop package in `src/` and the [BloodBridge 0.8.0](https://github.com/hanisbad/BloodBridge/releases/tag/v0.8.0) native messaging library in `vendor/bloodbridge/`. The desktop entry point is `src/main.blood`. The optional C++ torrent module lives in `src/peer/`. Python is used for tests and artwork generation. You can run the app without Python.

Chrome and Firefox connect directly to `BloodDM.exe`. Their bundled BloodBridge client starts a connection when a download qualifies, reuses up to four connections for overlapping downloads and releases each one after 15 idle seconds. The desktop acknowledges a handoff after saving the queue. Older extensions can still send their original single request. The integration needs no separate host installation or listening socket.

Run the following commands from the repository root. For individual `blood check`, `blood test` or `blood lint` commands, switch to `src/` first.

The source archive includes the editable assets, generated Blood modules, browser packages, tests and installer sources. Use Windows x64, PowerShell 7, Blood 0.0.25, LLVM/Clang and a Visual Studio C++ build environment. The first full build downloads the pinned vcpkg source and torrent dependencies and can need significant temporary space. The NSIS setup builder described in `installer/README.md` in the source archive checks the compiler archive before extracting it.

```powershell
node locales/generate.mjs --check
pwsh -NoProfile -File .\build.ps1
.\dist\BloodDM.exe
```

The build runs Blood tests, checks and lint, builds the desktop executable and peer module, and produces the installer, portable ZIP, source ZIP and SHA-256 manifest under `release`. With the desktop and peer binaries already in `dist`, `pwsh -File .\build.ps1 -PackageOnly` restages the assets and rebuilds the installer and archives.

On Linux x86-64 the same command line and browser host build to `dist/linux/blooddm`. HTTPS uses the system libcurl. `--connect-chrome` writes native-messaging manifests for Chrome, Chromium, Edge and Brave under `$HOME/.config`. `--connect-firefox` writes the Firefox manifest under `$HOME/.mozilla/native-messaging-hosts`. The Linux desktop window is not part of this release.

The optional command line accepts a URL, new destination, connection limit from 1 to 32 and an optional SHA-256 digest. Exit codes are 0 for success, 1 for transfer or integrity failure, and 2 for invalid arguments. Failed command-line downloads discard temporary files. Use the desktop queue to resume.

```powershell
.\dist\BloodDM.exe --get "https://www.rfc-editor.org/rfc/rfc9110.txt" ".\rfc9110.txt" 32 | Out-Host
```

Run the [controlled checks](docs/verification.md) from the source tree. For translations see `locales/README.md` in the source archive. To regenerate the desktop artwork, run `uv run --no-project --with resvg-py==0.2.6 src/assets/make_classic.py` and `uv run --no-project --with resvg-py==0.2.6 src/assets/make_icon.py`. The second command also refreshes the icons in both browser folders.

The [MIT license](LICENSE) covers this project. Third-party notices are in `notices`.
