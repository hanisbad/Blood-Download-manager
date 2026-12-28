# MDM comparison and engine notes

This report compares the current Blood build with the official Mister Download Manager 0.6.1 portable x64 build. MDM was taken from the [v0.6.1 release](https://github.com/anefzaoui/misterdownloadmanager/releases/tag/v0.6.1). The source revision inspected for its benchmark harness was `d891c222688a5488372048307d20342723438534`. Blood does not copy MDM code.

## Local 1 GiB comparison

Both clients downloaded the same deterministic 1,073,741,824-byte response from the unmodified MDM lab server. Each output was independently SHA-256 checked and deleted after the check. The lab used a fresh loopback server per run, alternating client order. The default row omits Blood's optional connection argument, so both clients use their own defaults. The timer includes client startup and final publication.

| Profile | Blood median | MDM median | Blood throughput | MDM throughput | Blood speed ratio |
| --- | ---: | ---: | ---: | ---: | ---: |
| Defaults, 3 measured pairs | 893 ms | 1,705 ms | 1,146.56 MiB/s | 600.69 MiB/s | 1.91x |
| Both capped at 8, 4 measured pairs | 805 ms | 2,008 ms | 1,272.38 MiB/s | 509.94 MiB/s | 2.49x |
| Warm desktop apps, 3 measured pairs | 887 ms | 1,985 ms | 1,154.73 MiB/s | 515.86 MiB/s | 2.24x |

These are loopback measurements. They show what this machine and this local server did, not a guaranteed internet speed. A public host, server rate limit, TLS setup, disk and ISP can dominate the result.

## What changed in the transfer engine

- WinHTTP asynchronous reads and overlapped file writes share one completion port. Large eligible files use page-aligned direct I/O and sparse preallocation.
- Ranged work is disjoint from the first request. A worker can steal only an unclaimed ticket boundary, so resumed files do not redownload completed bytes.
- The first lanes ramp from measured throughput. Retry responses and server backoff reduce the active ceiling instead of creating a retry storm.
- A broken response records the productive prefix. When an origin repeatedly closes at the same boundary, Blood requests that learned boundary and recovers without restarting the whole range.
- Validators and independent SHA-256 checks gate publication. The destination is flushed, marked, and atomically moved only after the digest passes.
- HTTP downloads, the Chrome native handoff, and the optional libtorrent peer module share the same queue and destination rules.

## Repeated disconnect recovery

The recovery test used a 256 MiB response that closed every request after 2 MiB. Four paired runs gave a median of 324 ms for the current engine and 4,584 ms for the previous build, a 14.1x throughput ratio. The previous build failed a 64 MiB response that closed every 256 KiB request. The current build completed that case and verified the SHA-256. This scenario is diagnostic and is not part of the MDM feature claim.

## Peer and torrent verification

`tests/torrent.py` runs a private loopback libtorrent swarm. It passed a `.torrent`, a live peer, pause and restart from the saved source snapshot, magnet metadata exchange, a multi-file torrent and clean staging. The test keeps DHT, UPnP, NAT-PMP, LSD and non-loopback interfaces disabled.

## Reproduce

Prepare the exact local lab copy and build it with Rust stable.

```powershell
py -B tests/prepare_lab.py
cargo +stable build --release --manifest-path .verify/lab/Cargo.toml --bin labserver
```

Run a default comparison.

```powershell
py -B tests/engine_race.py `
  --lab .verify/lab/target/release/labserver.exe `
  --mdm .verify/mdm/MisterDownloadManager-0.6.1-portable/misterdownloadmanager.exe `
  --blood dist/BloodDM.exe --connections 0 --runs 3 --warmups 1 `
  --output .verify/recheck.json
```

The saved JSON files in this folder are sanitized measurements. Temporary payloads are removed by the harness after their SHA-256 check.
