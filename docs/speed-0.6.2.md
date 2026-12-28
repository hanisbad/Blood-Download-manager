# Download performance in BloodDM 0.6.2

## Where time went

The previous engine could wait over a second to evaluate the first response from a slow server. Version 0.6.2 samples a lone response after 100 ms, or 200 ms when files share a server. It adds requests only when measured progress, remaining work and the per-file and per-server budgets allow it. It avoids opening a connection for a range that is likely to finish first. A single slow connection setup also ages out of the server estimate.

A resume used to make a new request for many small entries in the saved progress file. BloodDM now groups adjacent missing sections into larger requests. Each saved prefix is a hard boundary. The four-file resume test used 12 requests instead of 100, including four one-byte checks of the server's file versions. The test checked the If-Range values and the exact byte intervals for all four files.

For large aligned reads, a five-second stall could hold up an otherwise complete file. BloodDM now compares an outstanding read with other requests for that file. It allows time for the size of the read and the server response delay before retrying. It waits for the old handle to close and any outstanding disk write to finish before reusing the buffer. The replacement budget, server backoff and user speed limit still apply.

Batch imports share a list of reserved names for the destination folder and check each candidate on disk. Resumed jobs start before the queue is saved. When several small downloads finish together, the desktop groups saves and redraws over a short interval. The last completion is processed immediately. Each downloaded file still passes its own checks and disk flush before publication.

## Windows measurements

The numbers below are elapsed milliseconds, with three runs per build in alternating order. Lower is better. Each run used the Classic desktop, a fresh temporary profile, deterministic files on a local HTTP server, no speed limit and the default maximum of 32 requests per file unless specified. The timer ran from **Start Queue** until every row showed **Finished**. The batch naming case timed two submissions, including folder confirmation on the first. It verified both pre-existing files survived, all the new names were unique, and all entries were saved. The tests compared every downloaded file byte for byte outside the timer.

| Workload | 0.6.1 runs | 0.6.2 runs | 0.6.1 median | 0.6.2 median |
| --- | --- | --- | ---: | ---: |
| 32 MiB, 550 ms before headers, 4 MiB/s per request | 5449, 5439, 5551 | 2268, 2265, 2265 | 5449 | 2265 |
| 4 × 16 MiB, 25% saved, 90 ms before headers | 702, 680, 677 | 303, 297, 290 | 680 | 297 |
| 64 MiB, first response stalls after 1 MiB | 5175, 5129, 5076 | 1842, 1608, 1581 | 5129 | 1608 |
| 8 × 8 MiB, 70 ms before headers, 3 MiB/s per request | 1140, 1185, 1244 | 1112, 1128, 1187 | 1185 | 1128 |
| Two batches of 32 × 1,027 bytes, same suggested name | 828, 904, 735 | 730, 629, 607 | 828 | 629 |
| 12 × 1 MiB, 125 ms body delay, one request per file | 216, 275, 255 | 216, 227, 202 | 255 | 216 |
| 20 × 1,027 bytes | 138, 94, 86 | 72, 63, 132 | 94 | 72 |
| 8 × 8 MiB | 535, 206, 128 | 161, 174, 159 | 206 | 161 |
| 1 × 64 MiB | 141, 183, 178 | 158, 105, 176 | 178 | 158 |

For the stall test, the original response paused for five seconds after its first MiB unless the client closed it. Other requests could fetch data at 8 MiB/s each. The first five workloads use the controlled server in `speed_paths.py`. The last four are the same controls used for the [0.6.1 comparison](parallel-downloads.md). Short tests vary with machine load. These measurements show how the desktop handled these workloads and do not predict speeds on a particular Internet connection.

## Reproduce

Use Python 3.11 or later on Windows. Start with the 0.6.1 executable from the previous build and the 0.6.2 executable built with Blood 0.0.25. Run the tests sequentially from the repository root. They use an isolated window class.

```powershell
python -X utf8 tests/speed_paths.py --repeat 3 C:\baseline\BloodDM.exe dist\BloodDM.exe
python -X utf8 tests/batch_speed.py --repeat 3 C:\baseline\BloodDM.exe dist\BloodDM.exe
python -X utf8 tests/parallel.py dist\BloodDM.exe 40
```

### Executable SHA-256

- 0.6.1 — `1b5bd7aba0aa563c740e747d68c273a967d093efa9a611d2356620ab9998d2ea`
- 0.6.2 — `a31a820e0b095ea4b868f54d197cfc6014300b3f605760d8b11fbbfb1f41d1bb`
