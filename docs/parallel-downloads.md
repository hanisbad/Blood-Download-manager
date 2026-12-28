# Parallel downloads in 0.6.1

The old desktop queue gave all connections to one file and waited for it to finish. Now every approved job can start independently. Each job owns its stop flag, progress, rate and file state. The UI collects completions by job ID, so pausing or removing a file leaves the others running.

The app has no fixed simultaneous file limit. Windows resources, available bandwidth, disk speed and server limits still apply. When multiple files use one server, they share the initial range requests. Each file gets at least one request. The engine can add ranges as other files finish. Near the end of a transfer it avoids splitting an existing range if the remaining time is shorter than the estimated setup time, bounded to 50–500 ms. Retries and previously unclaimed ranges still run.

## Windows measurements

The test used Classic with a fresh profile for each run, the same local HTTP server and deterministic data, a remembered destination per job and no speed cap. Timing starts at **Start Queue** with the app already open and ends when all rows show **Finished**. The test then compares each file byte for byte. It alternates build order across three runs per workload. Times are in milliseconds. Lower is better.

| Workload | 0.6.0 samples | 0.6.1 samples | Old median | New median |
| --- | --- | --- | ---: | ---: |
| 12 × 1 MiB, 125 ms delay per response, one connection per file | 1769, 2077, 1769 | 395, 361, 272 | 1769 | 361 |
| 20 × 1,027 bytes | 894, 706, 688 | 163, 159, 163 | 706 | 163 |
| 8 × 8 MiB | 398, 541, 359 | 350, 382, 164 | 398 | 350 |
| 1 × 64 MiB | 170, 320, 147 | 134, 145, 147 | 170 | 145 |

The last three cases used the default maximum of 32 connections per file. The eight-file runs went from 69–92 requests to eight. A separate nine-run check of the 64 MiB file gave medians of 182 ms and 178 ms. Single-file timings varied substantially. These are local measurements and do not predict Internet throughput.

The separate concurrency test held the responses open until all 40 files had started. It checked a failed URL, pausing and removing individual rows, closing, restarting and resuming. It verified the remaining 39 files and checked that the removed file was absent.

## Reproduce on Windows

Use Python 3.11 or later and the Blood toolchain from the build instructions. Run in PowerShell with Blood and Clang on PATH. Run the desktop tests sequentially. Replace the baseline path with an extracted 0.6.0 executable.

```powershell
python -X utf8 tests/batch_speed.py C:\baseline\BloodDM.exe dist\BloodDM.exe
python -X utf8 tests/batch_speed.py --single --repeat 9 C:\baseline\BloodDM.exe dist\BloodDM.exe
python -X utf8 tests/parallel.py dist\BloodDM.exe 40
python -X utf8 tests/limits.py dist\BloodDM.exe
python -X utf8 tests/download_info.py dist\BloodDM.exe
python -X utf8 tests/updates.py
```

The update test compiles an isolated copy that checks a local test server. Use `python -X utf8 tests/updates.py --live` for the opt-in GitHub check. The shell drag test, `python -X utf8 tests/drag_files.py`, needs an interactive desktop. It briefly moves the pointer between the isolated app and a temporary drop target.

### Executable SHA-256

- 0.6.0 — `68ca7bd1a4baa3597d28031302d9afdf5fdda1fd9986b1878b10a87867f6f58c`
- 0.6.1 — `1b5bd7aba0aa563c740e747d68c273a967d093efa9a611d2356620ab9998d2ea`
