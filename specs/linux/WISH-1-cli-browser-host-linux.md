# Wish 1: BDM's command line and browser host work on Linux

Repository: https://github.com/hanisbad/Blood-Download-manager, branch main at 51cacd8 (read-only checkout /workspace/repos/Blood-Download-manager).
Toolchain: Blood 0.0.25, pinned with BLOOD_TOOLCHAIN=0.0.25. BloodBridge is vendored at vendor/bloodbridge and is covered here only as part of BDM.
Updated: Saturday 2 Jan 2027, about 20:45 WIB (UTC+7), with the Researcher's decisions and the libcurl add-on (reply ask-bduejh).

Wish as given: "BDM's command line and browser host work on Linux."

Repo layout (decision 10): Linux binary `dist/linux/blooddm`; specs in `specs/linux/`; checks in `tests/linux/`; CI in `.github/workflows/linux.yml`. The files under `/workspace/linux-port/specs/repo-layout/` mirror that layout and can be copied into the repo root.

## 1. What the code does today (facts from main 51cacd8)

- BDM is a Windows x64 app written in Blood. build.ps1 runs blood test, check and lint in src/, builds dist/BloodDM.exe, then builds the C++ torrent module BloodPeer.dll through vcpkg and Visual Studio, and packages release zips and the NSIS installer.
- The command line is src/main.blood: `--get URL PATH [1-32] [sha256]`. Exit codes: 0 success, 1 transfer or integrity failure, 2 invalid arguments. README: "Failed command-line downloads discard temporary files." transfer.blood returns .Storage if the destination already exists, so an existing file is never replaced.
- The browser host is the same executable. main.blood enters native-message mode when the arguments match bridge.allowed for host org.blooddm.bridge (Chromium id macpeeljecjfhgmoalgpfckgnjemkdfb, Firefox id blooddm@example.invalid). The vendored wire.blood uses Windows GetStdHandle/ReadFile/WriteFile for stdin/stdout and caps a request frame at 64 KiB. Request ids longer than 64 characters make the host exit 2 (observed under Wine).
- --connect-chrome / --disconnect-chrome / --connect-firefox / --disconnect-firefox are handled in src/connect.blood through the Windows registry. It leaves a registration that points elsewhere untouched.
- Profile folder: BLOOD_DM_HOME if set, otherwise %LOCALAPPDATA%\Blood Download Manager (src/bridge.blood).
- Networking is WinHTTP (src/winhttp.blood, src/async.blood). Disk access uses Win32 calls (src/storage.blood).
- On this Linux box, Blood 0.0.25 reports that src type-checks, but linking fails on Windows symbols.

## 2. Scope and non-goals

In scope: building on Linux x86-64, the --get command line, the native-messaging host, the --connect/--disconnect flags, plus keeping Windows unchanged.

Non-goals for Wish 1: the Linux desktop window (Wish 2), the torrent module, the NSIS installer, auto-update, macOS. Snap and Flatpak browsers are out of scope for v1 (known limit, decision 5).

## 3. Decisions applied

| # | Decision | Where applied |
| --- | --- | --- |
| 2 | HTTPS is required in the first release. Trust comes from the system store (/etc/ssl/certs). | W1-2 |
| 4 | Native messaging has two checks: 1,000 frames in one session, and 100 separate launches with one message each. One failure fails either. | W1-3a |
| 5 | --connect-chrome covers Google Chrome, Chromium, Microsoft Edge and Brave native installs. --connect-firefox covers Firefox. | W1-3b |
| 6 | Windows keeps passing everything it runs today, GUI suites included. | W1-4 |
| 10 | Binary dist/linux/blooddm; specs specs/linux; checks tests/linux; CI .github/workflows/linux.yml. | all |
| add-on | Linux HTTPS engine is the system libcurl through a C shim. libcurl is a system dependency and must not be bundled. Windows keeps WinHTTP. | W1-5, W1-2 note |
| add-on | windows-latest confirms Research's Wine results: binary-mode stdio and concurrent write_at. | W1-6 |

## 4. Assumptions

- A1. Target is Linux x86-64 on ubuntu-latest. Other distros are not required until the owner says so.
- A3. HTTPS trust in tests. Decision 2 says SSL_CERT_FILE overrides the system store in tests. Measured on this box: the libcurl prototype (libcurl 8.14.1, OpenSSL 3.5.10) ignores SSL_CERT_FILE, CURL_CA_BUNDLE and SSL_CERT_DIR; strace shows it opens only /etc/ssl/certs/ca-certificates.crt. It accepts the test certificate only when that certificate is in the system bundle. So either (i) the C shim passes SSL_CERT_FILE to CURLOPT_CAINFO when it is set, or (ii) CI adds the test certificate to the system store (sudo cp to /usr/local/share/ca-certificates and update-ca-certificates) before W1-2. Option (ii) needs a CI step that generates the certificate before the check, which the current script does internally. This needs a decision (see open terms). The check itself stays library-agnostic.
- A5. The Linux profile folder follows XDG when BLOOD_DM_HOME is unset. Not tested by Wish 1 checks, which set BLOOD_DM_HOME.

## 5. Acceptance criteria

Every check runs once. Flake policy: one failure fails the criterion. There are no retries and no reruns to get a pass.

### W1-1 Build and unit tests on ubuntu-latest
Given a clean checkout and Blood 0.0.25, when these run from the repo root: blood test vendor/bloodbridge, blood check src, blood test src, blood build src, then each exits 0, and dist/linux/blooddm exists and is executable.
Script: tests/linux/wish1_build.sh. It fails if blood --version does not contain 0.0.25. If the build writes src/blooddm, the script copies it to dist/linux/blooddm.

### W1-2 CLI downloads
Given dist/linux/blooddm, a deterministic 256 MiB fixture (268,435,456 bytes; sha256 001744e120fbe603697079891a31b39a8424c5ee04f379102bc91880645a1385), and the local origin in tests/linux/lib/range_server.py (Python 3 standard library, threaded, supports Range, answers 206),
when `blooddm --get URL PATH 8 <sha256>` runs 5 times over http://127.0.0.1 and 5 times over https://127.0.0.1, each time to a new path,
then every run exits 0, and every output file has the fixture's size and sha256.

TLS: a fresh self-signed RSA-2048 certificate, CN=localhost, SAN DNS:localhost and IP:127.0.0.1, 2-day validity, made with openssl for each run. The test certificate is trusted through SSL_CERT_FILE (see A3 for the libcurl caveat).

Engine: Linux uses system libcurl through a C shim (add-on). The checks test behaviour only, not which library is used.

Must-fix contract checks in the same script (the prototypes failed these):
- W1-2b: HTTPS with the certificate not trusted must fail (non-zero exit) and leave no output file.
- W1-2c (must-fix): if PATH already exists, the command must not exit 0 and must not change the file.
- W1-2d (must-fix): a wrong sha256 must exit 1 and leave neither PATH nor .blooddm-* files.
- W1-2e: connection count 33 must exit 2.
- HTTPS itself is must-fix: all 5 HTTPS runs must pass.
Script: tests/linux/wish1_cli_download.sh.

### W1-3a Native-messaging host
Given the Linux binary started with argv chrome-extension://macpeeljecjfhgmoalgpfckgnjemkdfb/ and BLOOD_DM_HOME set to a temp folder:
- (a) Session (Chrome connectNative): the client sends a bridge.session handshake, then 1,000 ping requests on the same stdin pipe (4-byte little-endian length + JSON). Each reply arrives within 10 s, has ok true and the matching id; the host exits 0 when stdin closes; stderr is empty.
- (b) One-shot (sendNativeMessage): 100 separate launches, each given one ping frame and then EOF. Each launch replies with ok true and the matching id and exits 0.
One failure in (a) or (b) fails W1-3a.
Also: an unknown Chromium origin gets no successful reply, and the Firefox caller form gets a successful ping.
Script: tests/linux/wish1_native_messaging.mjs (MODE=both by default).

### W1-3b Linux browser manifests
Given a throwaway HOME, when --connect-chrome runs, it exits 0 and writes org.blooddm.bridge.json in each of:
- Google Chrome: $HOME/.config/google-chrome/NativeMessagingHosts/
- Chromium: $HOME/.config/chromium/NativeMessagingHosts/
- Microsoft Edge: $HOME/.config/microsoft-edge/NativeMessagingHosts/
- Brave: $HOME/.config/BraveSoftware/Brave-Browser/NativeMessagingHosts/

Each manifest is valid JSON with name "org.blooddm.bridge", type "stdio", an absolute path that resolves to the BDM executable and is executable, a non-empty description, and allowed_origins exactly ["chrome-extension://macpeeljecjfhgmoalgpfckgnjemkdfb/"].
When --connect-firefox runs, it exits 0 and $HOME/.mozilla/native-messaging-hosts/org.blooddm.bridge.json is valid with the same rules and allowed_extensions exactly ["blooddm@example.invalid"].
Also: a second connect keeps valid manifests; disconnect removes BDM's manifests and a repeated disconnect exits 0; a manifest at the same path that points to another executable is left byte-for-byte unchanged; nothing is written under XDG_CONFIG_HOME.
Known limit: Snap and Flatpak browsers are out of scope for v1.
Script: tests/linux/wish1_registration.sh.

### W1-4 Windows unchanged
On windows-latest, all of these exit 0:
- pwsh -File ./build.ps1 (blood test, check, lint; BloodDM.exe; BloodPeer.dll; packages and installer).
- node locales/generate.mjs --check and node --test tests/extensions.cjs.
- pwsh -File ./tests/controlled.ps1, which runs its 26 default suites in order: transfers, retry, large_paths, handoff_race, handoff_visibility, queue_speed, parallel, stalls, desktop, folders, download_info, resize, repaint, scaling, checksummed, files, limits, layout, queue_tools, waves, appearance, layout_shots, host, languages_live, classic_live, phases. These include the GUI suites (desktop, resize, repaint, scaling, layout, appearance, download_info and others).
- Other suites in tests/: host.py, registration.py, updates.py, startup.py, prompt_latency.py, drag_files.py, recovery.py, release.py, speed_paths.py.
- pwsh -File ./installer/test.ps1 (private NSIS namespace).

Suites in tests/ that need third-party products or manual lab setup are listed but not added to CI, because nothing shows they run today without those products: browser.py and browser.cjs, chrome_menu.*, chrome_setup.cjs, firefox_live.py, guide.cjs, extension_benchmark.* (Playwright, Selenium, Chrome for Testing or Firefox); compare.py and large_compare.py (installed IDM); engine_race.py and prepare_lab.py (MDM lab server); torrent.py (libtorrent); installed.py and setup_switch.py and setup_screens.py (private installer build); batch_speed.py, timed_download.py, updates.py --live (benchmarks or live network). windows.py, video_fixture.py and isolated.c are helpers. If the owner counts any of these as "runs today", add them.

### W1-5 Linux binary links the system libcurl (add-on)
- readelf -d dist/linux/blooddm lists libcurl.so.4 in NEEDED.
- ldd dist/linux/blooddm resolves libcurl.so.4 to a system directory (/lib, /usr/lib).
- No libcurl, libssl or libcrypto copy exists under dist/linux/.
- No RPATH/RUNPATH points at the binary's own folder.
CI installs libcurl4t64, libcurl4-openssl-dev and binutils on ubuntu-latest.
Script: tests/linux/wish1_libcurl_link.sh.

### W1-6 Real-Windows confirmation (windows-latest, add-on)
- W1-6a Binary-mode stdio: native-messaging frames are not altered by CRLF translation or text-mode EOF. The check sends ping frames whose length byte is 0x0a, 0x0d or 0x1a, and a frame containing raw CR/LF JSON whitespace, to dist/BloodDM.exe. Every reply must be a well-formed frame with the matching id and ok true, with no truncated or trailing bytes, and the host exits 0. Script: tests/linux/windows_binary_stdio.mjs.
- W1-6b Concurrent write_at: 4 downloads of the 256 MiB fixture run at the same time, each with 8 connections, plus one download with 32 connections. Every output must have the fixture's sha256 and size. Script: tests/linux/windows_write_at.py. The same script also runs on Linux in wish1-linux.

## 6. Invariants

- I1. A finished CLI download is byte-identical to the origin file (sha256 match).
- I2. An existing destination file is never overwritten or truncated.
- I3. A failed CLI download leaves no output file and no .blooddm-* staging files.
- I4. The host answers only the packaged extension identities.
- I5. Registration never overwrites or deletes a manifest owned by another install.
- I6. Exit codes keep the Windows meaning: 0, 1, 2.
- I7. Windows behaviour and files stay unchanged, and Windows keeps WinHTTP.
- I8. The Linux binary depends on the system libcurl and ships no copy of it.

## 7. Edge cases

- Destination paths with spaces, non-ASCII characters, and a leading dash.
- Relative destination paths, and PATH in a folder that does not exist or is not writable.
- Disk full during write (ENOSPC) must exit 1 and clean up.
- Server drops mid-transfer, and a server that ignores Range.
- HTTPS with an expired, wrong-host or self-signed certificate must fail.
- libcurl missing at run time: the binary fails to start with the loader's message. Packaging must declare the libcurl dependency.
- HOME unset or not absolute during registration; manifest directory missing (must be created); manifest directory not writable (must exit non-zero).
- Two hosts running at the same time.
- Frame length bytes 0x0a, 0x0d and 0x1a must survive (binary stdio).
- Request frame over 64 KiB: keep BDM's own cap unless the owner decides otherwise.

## 8. Checks and where they run

| Criterion | Script | CI job |
| --- | --- | --- |
| W1-1 | tests/linux/wish1_build.sh | wish1-linux |
| W1-2, W1-2b..e | tests/linux/wish1_cli_download.sh | wish1-linux |
| W1-3a (a) and (b) | tests/linux/wish1_native_messaging.mjs | wish1-linux |
| W1-3b | tests/linux/wish1_registration.sh | wish1-linux |
| W1-5 | tests/linux/wish1_libcurl_link.sh | wish1-linux |
| W1-6b on Linux | tests/linux/windows_write_at.py | wish1-linux |
| W1-4 | build.ps1, locales, extensions, controlled.ps1, other suites, installer/test.ps1 | windows-unchanged |
| W1-6a, W1-6b | tests/linux/windows_binary_stdio.mjs, tests/linux/windows_write_at.py | windows-unchanged |

## 9. Open terms

- T1. HTTPS test trust with libcurl: make the shim honour SSL_CERT_FILE, or install the test certificate into the system store in CI (A3).
- T2. Which of the third-party Windows suites in W1-4 count as "runs today".
- T3. Should the Linux host keep the 64 KiB request cap of the vendored wire?
- Carried from Wish 2: toolkit choice and whether the desktop ships in the first release (owner).
