# Blood Download Manager performance

## 0.5.0 compared with 0.4.0

The final Windows x64 binaries ran the same 25,166,141-byte file five times per build and condition. The harness alternated launch order, opened a fresh local port for each run and deleted each file after verifying SHA-256. Timing starts at process launch and uses the timestamp just before the first successful file check. Both builds used the same limit of 32 concurrent requests. [Raw timings and verification results](speed-0.5.json) cover all 20 downloads.

| Local HTTP condition | 0.4 median | 0.5 median | Change in throughput |
| --- | ---: | ---: | ---: |
| 4 MiB/s per response, no shared ceiling | 15.013 MiB/s | 39.092 MiB/s | +160.4% (2.60×) |
| Uncapped | 266.442 MiB/s | 235.815 MiB/s | −11.5% |

On the limited server the new controller grew from four to 24 simultaneous responses. The old version peaked at four. Each extra response had its own allowance, so this result only applies when the server and connection have spare capacity. The short uncapped runs took 79–110 ms. There the new build took roughly 12 ms longer at the median. Different local loads can move those results substantially.

The returning-user test measured an empty, responsive, visible window across 11 launches after one warm-up. The [0.5 median](startup-0.5.txt) was 93.35 ms, 43.35 ms over the 50 ms target. Its median working set was 17.63 MiB with 6.36 MiB private. The [0.4 median](startup-0.4-recheck.txt) on the same machine was 91.77 ms. The 0.5 executable is 1,293,824 bytes.

To reproduce, extract each release into a separate directory. The previous executable matched the one in the 0.4.0 Windows archive by SHA-256.

```powershell
py tests/compare.py --blood dist/BloodDM.exe --previous old/BloodDM.exe --blood-only --runs 5 --profile both --cap 32 --output speed.json
py tests/startup.py dist/BloodDM.exe 11
py tests/startup.py old/BloodDM.exe 11
```

### Release verification

The final build passed eight Blood tests, `blood check`, and lint with zero findings. The Python checks used Windows, Python 3.14.2, Node 26.13.1, Playwright 1.66.1 and Chrome for Testing 161.0.8219.4. Browser tests used an isolated profile with temporary native messaging registration. In the five-file handoff, all 125,830,705 bytes matched. The popup grew from 463 to 623 physical pixels. Saved exclusions, the disabled switch, fallback to Chrome and removal of the test registration passed.

The 10 MB/s cap yielded 9.40 MB/s with ranges and 9.80 MB/s on a single stream. Removing a live cap completed the transfer in 0.24 s. Ten 1,027-byte queued files finished in a median 0.199 s over three runs. These measurements include UI and scheduling overhead.

The desktop checks covered real HTTP transfers, pause and resume after exit, stale validators, folder prompts, session reset, batch validation, retry, SHA-256 mismatch and duplicate handling. The queue timer checks simulated expiration with a Windows timer message. The Files test used seeded history. Real local downloads drove the wave and fill checks. The full and compact reference checks used 125% Windows scaling.

## Historical 0.4.0 comparison with IDM

The following measurements used the earlier build. No direct 0.5 versus IDM run was performed.

Blood 0.4.0 was compared with the official IDM 6.43 build 21 trial on Windows 11 x64. The tests used deterministic local HTTP fixtures, verified every output with SHA-256, and deleted each output immediately after verification. These are reproducible local measurements. They do not predict the capacity of a public server or a shared internet connection.

### 24 MiB head-to-head

The fixture was 25,166,141 bytes. Each result below is the median of three runs with a fresh local port per run.

| Local HTTP condition | Blood time | IDM time | Blood MiB/s | IDM MiB/s | Throughput ratio | Blood time saved |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 4 MiB/s per response, server limited to 4 active responses | 1.573 s | 1.859 s | 15.26 | 12.91 | 1.18× | 15.4% |
| 4 MiB/s per response, default client settings | 1.596 s | 1.702 s | 15.04 | 14.10 | 1.07× | 6.2% |
| Uncapped local HTTP | 0.087 s | 0.379 s | 275.27 | 63.31 | 4.35× | 77.0% |

Blood used four peak response bodies in these runs. IDM used four when the server was limited and eight in the default-client run. The benchmark has no shared bandwidth ceiling, so extra response allowances can change the result.

### Verified large fixtures

`tests/large_compare.py` generates a deterministic repeating pattern and streams it from the origin. It never keeps the full fixture in memory. The Blood 0.4.0 build and IDM were both verified on 1 GiB. The 5 GiB and 10 GiB cases were run with Blood after the IDM trial was removed.

| Fixture | Blood | IDM | Notes |
| --- | ---: | ---: | --- |
| 1 GiB, uncapped | 3.256 s, 314.46 MiB/s | 5.814 s, 176.12 MiB/s | SHA-256 passed. Blood peak 4 requests, IDM peak 8. |
| 5 GiB, uncapped | 26.398 s, 193.96 MiB/s | — | Blood only. SHA-256 passed. |
| 10 GiB, uncapped | 60.837 s, 168.32 MiB/s | — | Blood only. SHA-256 passed. |

The 1 GiB IDM process measurement reports 18.49 MiB peak working set. IDM's helper process CPU time was not exposed consistently by the Windows process snapshot, so the CPU comparison is omitted. Blood's corresponding snapshot was 19.06 MiB peak working set and 1,796 ms CPU time. The 5 and 10 GiB cases were not run against IDM.

The final packaged executable was rechecked after packaging at 4.280 s and 239.23 MiB/s, with 18.93 MiB peak working set, four peak requests, and a passing SHA-256. Local server scheduling varied between runs, so this recheck is reported separately from the paired sample above.

## Recovery and integrity

`tests/retry.py` verified a 429 with `Retry-After: 1`, a 503 during a range transfer, and a deliberate SHA-256 mismatch. All successful outputs matched the expected digest. The mismatch returned an error and left no staging file. `tests/transfers.py` also covers redirects, unknown lengths, changed validators, interrupted responses, restart recovery and duplicate names.

### Reproducing the 0.4.0 comparison

Use the 0.4.0 executable and the signed IDM trial to repeat the 24 MiB comparison.

```powershell
py tests/compare.py --blood dist/BloodDM.exe --idm "C:\Program Files (x86)\Internet Download Manager\IDMan.exe" --runs 3 --profile both --cap 32
py tests/compare.py --blood dist/BloodDM.exe --idm "C:\Program Files (x86)\Internet Download Manager\IDMan.exe" --runs 3 --profile bench --cap 32 --streams 4
```

For the larger fixtures, choose the size in GiB.

```powershell
py tests/large_compare.py --blood dist/BloodDM.exe --idm "C:\Program Files (x86)\Internet Download Manager\IDMan.exe" --size-gib 1
py tests/large_compare.py --blood dist/BloodDM.exe --blood-only --size-gib 5
py tests/large_compare.py --blood dist/BloodDM.exe --blood-only --size-gib 10
```

Add `--latency-ms 100` or `--slow-tail` to the large harness for a high-latency or slow-tail fixture. The harness removes each verified output. If a run times out, it reports the unverified case and leaves no claim of completion.

## Release checks

`py tests/transfers.py --bench 3` covers one, eight, sixteen and thirty-two connection limits on capped and uncapped fixtures. `py tests/startup.py` measures visible-window launch, memory and queue startup. The UI, folder prompt, browser handoff, restart, stale validator and byte-integrity tests remain in the `tests` directory.

See [the optimization matrix](optimization-matrix.md) for the status of all 45 requested optimizations and the additional scheduler ideas. HTTP/2 and HTTP/3 are offered through WinHTTP where the operating system and server support them. The local HTTP/1.1 fixture reports protocol 0, so the benchmark does not claim HTTP/2 or HTTP/3 throughput.
