# Check runs, 2 Jan 2027 (WIB, UTC+7), Debian 13 x86-64 box, Blood 0.0.25

Repo checkouts under /workspace/repos were only read (BDM at 51cacd8, git status clean afterwards). /workspace/research/bdm-https/proto-b-curl was only read. Build checks ran on a copy in _runs/r2/bdm-src. Logs: /workspace/linux-port/specs/_runs/r2/.
The first-frame gate (W2-1) was not run, because it is allowed only on a dedicated runner.
Fixture sha256 (256 MiB): 001744e120fbe603697079891a31b39a8424c5ee04f379102bc91880645a1385

## Wish 1

| Check | Target | Result |
| --- | --- | --- |
| W1-1 wish1_build.sh | copy of main 51cacd8 | FAIL. toolchain 0.0.25; blood test vendor/bloodbridge PASS; blood check src PASS; blood test src FAIL (exit 2); blood build src FAIL (exit 1); 27 undefined Windows symbols; dist/linux/blooddm missing |
| W1-5 libcurl link | proto-b-curl bdm_https_b | PASS. NEEDED: libcurl.so.4 libc.so.6; ldd resolves /lib/x86_64-linux-gnu/libcurl.so.4; no bundled copies |
| W1-5 libcurl link | prototypes bdm-A, bdm-B | FAIL, as expected. NEEDED: libc.so.6 only |
| W1-2 CLI | proto-b-curl, official command | FAIL. The prototype accepts only `--get URL PATH [1-32]` and exits 2 on the 5th (sha256) argument, so all 10 downloads exit 2. Its "PASS" lines for untrusted certificate and existing destination are not meaningful, because the command never ran |
| W1-2 CLI | proto-b-curl through a diagnostic wrapper that drops the sha256 argument, SSL_CERT_FILE set as the check does | FAIL. HTTP 5/5 PASS (166-1061 ms). HTTPS 5/5 FAIL: exit 1, "head failed rc=60" (CURLE_PEER_FAILED_VERIFICATION). Untrusted certificate rejected (exit 1). Existing destination overwritten (exit 0). Wrong checksum: exit 0, 1 leftover file. Limit 33 exit 2 |
| W1-2 CLI | same wrapper, test certificate added to the system bundle through a private bind mount (user namespace) | FAIL overall. HTTP 5/5 PASS. HTTPS 5/5 PASS (304-1151 ms), sha256 ok. Existing destination overwritten. Wrong checksum left the file and exited 0. The untrusted-certificate step fails here only because the bind mount keeps the test certificate trusted; run without the mount, that step rejects it (exit 1) |
| W1-2 CLI | prototype bdm-A | FAIL. HTTP 5/5 PASS; HTTPS 5/5 FAIL (code=-2); destination overwritten; wrong checksum left file; limit 33 exit 1 |
| W1-2 CLI | prototype bdm-B | FAIL. HTTP 5/5 PASS; HTTPS 5/5 FAIL (exit 2); destination overwritten; wrong checksum left file |
| W1-2 CLI | Windows BloodDM.exe under Wine (reference only) | FAIL. HTTP 5/5 PASS; HTTPS 5/5 FAIL ("Connection interrupted", test certificate not trusted by Wine); existing destination kept; wrong checksum exit 1 but 5 leftover files; limit 33 exit 2 |
| W1-3a native messaging, both modes | Windows BloodDM.exe under Wine | PASS. (a) 1000/1000 session pings in 1212 ms; (b) 100/100 separate launches; unknown origin rejected; Firefox caller form accepted |
| W1-3a | prototype bdm-B | FAIL, reply timeout (no host) |
| W1-3b registration | prototype bdm-B | FAIL, usage exit 2 |
| W1-3b registration | Windows BloodDM.exe under Wine | FAIL, as expected: it writes Windows registry entries, not Linux manifests |
| W1-6a binary stdio | Windows BloodDM.exe under Wine | PASS. 10 frames with length byte 0x0a or 0x0d, 11 reply frames; length byte 0x1a answered; raw CR/LF whitespace answered; exit 0 |
| W1-6b concurrent write_at | Windows BloodDM.exe under Wine | PASS. 4 parallel 8-connection downloads and one 32-connection download, sha256 ok |
| W1-6b concurrent write_at | proto-b-curl (wrapper dropping sha256) | PASS. Same 5 downloads, sha256 ok |
| W1-4 Windows suites | not run | no real Windows machine here |

### libcurl trust finding
The proto-b-curl shim sets no CA option, and libcurl 8.14.1 on this box does not read SSL_CERT_FILE, CURL_CA_BUNDLE or SSL_CERT_DIR: strace shows it opens only /etc/ssl/certs/ca-certificates.crt. HTTPS succeeds only when the test certificate is in the system bundle. Decision 2 says SSL_CERT_FILE overrides the system store in tests, so either the shim must pass SSL_CERT_FILE to CURLOPT_CAINFO, or CI must install the test certificate into the system store. Open term T1.

The prototype also opens the destination with O_CREAT|O_TRUNC, so it overwrites an existing file, and it ignores the sha256 argument, so it cannot reject a wrong checksum.

## Wish 2 (GTK4 prototype, informational, not in release gate)

| Check | Result |
| --- | --- |
| W2-2a idle, 30 s | PASS. CPU 0.00%, peak RSS 140.0 MiB (gate), peak PSS 78.9 MiB (info) |
| W2-2b simulated load, 30 s | PASS. CPU 8.36%, peak RSS 143.5 MiB (gate), peak PSS 82.1 MiB (info). Simulated rows, not real downloads |
| W2-2c 10 Hz refresh, default state, 10 s at 100 fps | FAIL as a whole. Bars 1-3 (downloading): worst run 10/10, PASS. Bars 4-6 (paused, complete, complete): worst run 0, FAIL. The prototype has only 3 active rows |
| W2-2c, BDM_IDLE=1 | FAIL, as expected for a still screen: worst run 0 for all six bars. Shows the check rejects a non-updating UI |
| W2-3 actions, 200 | PASS. 200/200, alive, 0 failures |
| W2-4 screenshot vs prototype's earlier shot | PASS. SSIM 0.99785 |
| wish2_load.sh real downloads | FAIL, as expected: the prototype has no native-messaging host |
| W2-1 first frame | not run (dedicated runner only) |
