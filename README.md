# Blood Download Manager

A free, open-source Windows x64 download manager. Choose Classic for an IDM-style toolbar with categories and a compact queue, or Modern for a paste bar and larger rows. The desktop, command line, HTTP engine and browser host use [Blood](https://blood-lang.org). The optional torrent module uses libtorrent. Chrome and Firefox run local WebExtensions.

![Blood’s classic toolbar and queue during a loopback transfer](docs/classic-blood-idm.png)

The screenshot shows six example history entries and one live local transfer. Its rate is specific to the test server.

## BloodDM vs. IDM and MDM

In our 256 MiB local test, BloodDM 0.6.0 delivered **7.7% higher median throughput than Internet Download Manager (IDM)** and **8.3% higher than Mister Download Manager (MDM)**. At the median, BloodDM saved 0.32 seconds per file against IDM and 0.35 seconds against MDM.

| Windows download manager | Run 1 | Run 2 | Run 3 | Median time | Median rate |
| --- | ---: | ---: | ---: | ---: | ---: |
| **BloodDM 0.6.0** | 4.257 s | 4.213 s | 4.208 s | **4.213 s** | **60.77 MiB/s** |
| IDM 6.43 build 21 | 9.919 s | 4.535 s | 4.533 s | 4.535 s | 56.44 MiB/s |
| MDM 0.6.1 | 4.561 s | 4.558 s | 4.562 s | 4.561 s | 56.13 MiB/s |

We rotated the order each round and ran one manager at a time against the same local HTTP server, capped at 64 MiB/s across all connections. All [nine downloads](docs/benchmark-0.6.0.json) passed SHA-256 verification. The timer included launch and shutdown, which differed by app. Internet speeds will depend on the host, network and disk.

<details>
<summary>How we timed the three managers</summary>

We automated BloodDM's desktop window and started IDM and MDM from the command line. Each run wrote to a fresh folder. BloodDM and MDM each had an eight-connection limit. IDM used its defaults. The server supported byte ranges but supplied no ETag or Last-Modified header. It recorded one GET per run for BloodDM, 9–11 for IDM and 15–17 for MDM.

Timing included closing BloodDM, waiting for MDM's command to finish, or asking IDM to quit and waiting up to five seconds for its process. That wait may have contributed to IDM's 9.919 s first run. We kept all nine results and verified each file after timing it.

We divided 256 MiB by each elapsed time to get the end-to-end rate. The percentage gains compare BloodDM's median rate with each competitor's median rate, using unrounded measurements.

</details>

<details>
<summary>Seven earlier comparisons with IDM and MDM, from 24 MiB to 1 GiB</summary>

These tests used earlier BloodDM builds and different local servers. Compare times within each row. Times are medians for repeated runs. The 1 GiB IDM test was a single pair.

| Compared with | Local test | Runs each | BloodDM | IDM or MDM | BloodDM saved |
| --- | --- | ---: | ---: | ---: | ---: |
| IDM | 24 MiB, 4 MiB/s per response, default settings | 3 | **1.596 s** | 1.702 s | 106 ms |
| IDM | 24 MiB, 4 MiB/s per response, four responses at once | 3 | **1.573 s** | 1.859 s | 286 ms |
| IDM | 24 MiB, uncapped | 3 | **0.087 s** | 0.379 s | 292 ms |
| IDM | 1 GiB, uncapped | 1 | **3.256 s** | 5.814 s | 2.558 s |
| MDM | 1 GiB, default settings | 3 | **0.893 s** | 1.705 s | 812 ms |
| MDM | 1 GiB, both capped at eight connections | 4 | **0.805 s** | 2.008 s | 1.203 s |
| MDM | 1 GiB, both desktop apps already open | 3 | **0.887 s** | 1.985 s | 1.098 s |

The [IDM tests](docs/performance.md#historical-040-comparison-with-idm) paired BloodDM 0.4.0 with IDM 6.43 build 21. The [MDM tests](docs/mdm-benchmark.md#local-1-gib-comparison) compared earlier BloodDM builds with MDM 0.6.1 on MDM's lab server. Both reports include the test conditions, transfer rates and commands.

</details>

## Get started

1. Run `BloodDM-0.6.0-setup-x64.exe` or extract `BloodDM-0.6.0-windows-x64.zip` to a permanent folder and open `BloodDM.exe`. The beta is unsigned. Compare the file with `SHA256SUMS` before installing. If Windows reports a missing `VCRUNTIME140.dll`, install the [Microsoft Visual C++ x64 Redistributable](https://aka.ms/vs/17/release/vc_redist.x64.exe).
2. Choose a language, then click a layout preview. The [Blood preview](docs/setup-blood.png) is the default and uses the red drop. The [Neutral preview](docs/setup-layout.png) switches both previews to the cat. On upgrade, you can keep your current layout and theme independently.
3. Select Chrome, Firefox, both or neither. To finish connecting a browser, follow the [illustrated offline guide](docs/browser-install.html) or [text instructions](docs/browser-install.md). When opening the portable app for the first time, choose **Keep it neutral** or **Show blood visuals**.
4. In Classic choose **Add URL**. In Modern use the paste bar. Paste a direct HTTP or HTTPS link and press **Enter**. In **Download File Info**, edit **Save As** or use **…** to browse. **Start Download** begins the transfer. **Download Later** keeps it paused until you resume it. **Cancel** discards the request.

![The neutral folder prompt with its optional session checkbox](docs/browser-folder.png)

**Use this folder until I exit Blood** starts the waiting downloads and future downloads automatically in that folder. Leave it unchecked to choose for every file. Closing the app expires this permission. Resuming a partial file uses its original location. Name conflicts get a number instead of overwriting files.

## In the desktop app

Use **View → Modern layout** or **View → Classic layout** to switch. **Options → Appearance** in Classic and **Settings → Appearance** in Modern control Neutral mode, light and dark appearance, the mascot, motion, file icons and row density. **View → Language** remembers your choice.

| Layout | Blood | Neutral |
| --- | --- | --- |
| Classic | [Red drop, mixed-color toolbar](docs/layout-classic-blood.png) | [Cat, compact queue](docs/layout-classic-neutral.png) |
| Modern | [Red actions, colored file icons](docs/layout-modern-blood.png) | [Cat, blue water](docs/layout-modern-neutral.png) |

- **Categories** filters the queue by file type, completion state or queue. Click a column heading to sort. Use the filter arrows to narrow results. Drag column boundaries or the category divider to resize. **View → Reset column widths** restores the original widths.
- **Stop**, **Resume**, **Stop All**, **Start Queue** and **Stop Queue** control transfers. Right-click a row for file actions. **Clear done** removes finished history entries and keeps the files. **Clear missing** checks for entries whose files have disappeared. Unavailable folders are skipped.
- **Preview** shows the selected job’s path and transfer details. **View → Files** opens a browser for completed files in Blood’s history. Search by name and filter by type or location. **Show in folder** reveals the file in Explorer.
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

The queue gives one file at a time the available bandwidth. **Settings → Transfers → Speed limit** defaults to **No limits**. Changing the limit applies to a running download. The available bandwidth still depends on your connection and the server. **Connections per file** lets you choose a maximum of 1, 4, 8, 16 or 32 simultaneous requests. The default is 32. A change applies to the next start or resume. The request count can differ from the number of underlying network sockets.

- The first request can complete a file of up to 8 KiB. On a larger file the engine can keep the returned bytes and request the remaining ranges concurrently.
- For eligible files the engine starts with up to four active requests. It checks throughput about every 100 ms. It can double concurrency when there is enough data left and requires a measured gain over 25% to expand again. Retries and an active speed limit suspend expansion. It allocates receive buffers on demand. Writes go straight to their final file offsets.
- The app checks the server's range, length and validator before accepting each part. It retries broken ranges from the last written byte. It uses a strong ETag or a sufficiently old Last-Modified date with [If-Range](https://www.rfc-editor.org/rfc/rfc9110.html#name-if-range). When the file changes, the app starts fresh. Without reliable range support, an interrupted stream starts over.
- Stopping during the final SHA-256 check preserves the complete staged file. Resume verifies it again from the beginning. A locally supplied checksum needs no network request. When a server supplied the checksum, Blood first checks the current version with the server. A failed check leaves the staged bytes unpublished. Retry fetches a clean copy.
- Closing the window pauses the queue. A partial file and a journal named `.blooddm-*.part` and `.blooddm-*.part.json` stay in the destination. Keep both to resume. A completed file is flushed and renamed without replacing an existing destination. The app attempts to mark it as an Internet download on filesystems supporting Windows alternate data streams.
- The queue lives in `%LOCALAPPDATA%\Blood Download Manager\queue.json`. Unfinished links, including any signed query parameters, are stored there in plain text. Completed entries clear the URL. No browser cookies are imported. Treat saved links as private.

See the [download comparisons](#blooddm-vs-idm-and-mdm) for measured times and the [engine details](docs/optimization-matrix.md) for how BloodDM handles different servers.

## Build and test

The Blood package lives in `src/`. Its entry point is `src/main.blood`. The optional C++ torrent module lives in `src/peer/`. Python is used for tests and artwork generation. You can run the app without Python.

Run the following commands from the repository root. For individual `blood check`, `blood test` or `blood lint` commands, switch to `src/` first.

The source archive includes the editable assets, generated Blood modules, browser packages, tests and installer sources. Use Windows x64, PowerShell 7, Blood 0.0.25, LLVM/Clang and a Visual Studio C++ build environment. The first full build downloads the pinned vcpkg source and torrent dependencies and can need significant temporary space. The NSIS setup builder described in `installer/README.md` in the source archive checks the compiler archive before extracting it.

```powershell
node locales/generate.mjs --check
pwsh -NoProfile -File .\build.ps1
.\dist\BloodDM.exe
```

The build runs Blood tests, checks and lint, builds the desktop executable and peer module, and produces the installer, portable ZIP, source ZIP and SHA-256 manifest under `release`. With the desktop and peer binaries already in `dist`, `pwsh -File .\build.ps1 -PackageOnly` restages the assets and rebuilds the installer and archives.

The optional command line accepts a URL, new destination, connection limit from 1 to 32 and an optional SHA-256 digest. Exit codes are 0 for success, 1 for transfer or integrity failure, and 2 for invalid arguments. Failed command-line downloads discard temporary files. Use the desktop queue to resume.

```powershell
.\dist\BloodDM.exe --get "https://www.rfc-editor.org/rfc/rfc9110.txt" ".\rfc9110.txt" 32 | Out-Host
```

Run the [controlled checks](docs/verification.md) from the source tree. For translations see `locales/README.md` in the source archive. To regenerate the desktop artwork, run `uv run --no-project --with resvg-py==0.2.6 src/assets/make_classic.py` and `uv run --no-project --with resvg-py==0.2.6 src/assets/make_icon.py`. The second command also refreshes the icons in both browser folders.

The [MIT license](LICENSE) covers this project. Third-party notices are in `notices`.
