# Optimization matrix

This matrix records the 45-item optimization brief and the related algorithm ideas. “Implemented” means the code is on the transfer path. “Measured” means the implementation was exercised by a test in this repository. Features that need user-supplied mirrors, peers, credentials, or operating-system support stay disabled.

| Item | Status | Evidence or boundary |
| --- | --- | --- |
| 1. Continuous adaptive parallelism | Implemented, measured | The engine starts with one to eight requests per file. It adds ranges when throughput improves and enough work remains. |
| 2. Dynamic segment splitting | Partial | A free worker can take the second half of a long span at an unwritten section boundary. Each section has one writer. |
| 3. Adaptive segment sizes | Implemented, measured | Files over 64 MiB through 1 GiB use a 4 or 8 MiB target based on file size, measured throughput and setup time. Idle workers can split the last two small sections after a sustained slow sample. Journals retain at most 1,024 sections. |
| 4. Endgame acceleration | Gated | Duplicate tail requests are disabled. First-writer-wins hedging needs per-piece hashes and a duplicate-byte budget. |
| 5. Weighted segment allocation | Partial | Equal boundaries plus work stealing are active. Rate-weighted boundaries are not enabled. |
| 6. Predictive scheduling | Partial | The engine estimates remaining time from bytes received in this session and avoids splitting a nearly finished response. Pending ranges and retries still run. |
| 7. Stalled connection replacement | Implemented, measured | Network callbacks retry the same journal range up to four times. Drop and truncated-response tests pass. |
| 8. Dynamic range merging | Gated | Active ranges retain their validated offsets until each write completes. |
| 9. Single-stream optimization | Implemented, measured | One worker is used when the caller selects limit 1. The transfer benchmark covers this path. |
| 10. Per-server learning | Implemented | Workers remember recent server throughput and throttling in memory. Profiles expire after five minutes of inactivity. |
| 11. HTTP/2 multiplexing | Platform-dependent | WinHTTP HTTP/2 is offered through `WINHTTP_OPTION_ENABLE_HTTP_PROTOCOL`. The local HTTP/1.1 fixture reports protocol 0. |
| 12. HTTP/3/QUIC | Platform-dependent | WinHTTP HTTP/3 is offered where the OS and server support it. No HTTP/3 claim is made for the local fixture. |
| 13. Protocol benchmarking | Partial, measured | The request path records `WINHTTP_OPTION_HTTP_PROTOCOL_USED` when available. A protocol race is not forced. |
| 14. Connection pooling | Implemented, measured | Each I/O worker reuses its WinHTTP session and same-origin connection across jobs. Extra workers retire after 30 seconds idle. |
| 15. TLS session resumption | Platform-dependent | WinHTTP owns TLS reuse inside the session. It depends on the server and OS. |
| 16. DNS caching | Platform-dependent | Name resolution remains inside WinHTTP. No custom cache is added. |
| 17. IPv4/IPv6 racing | Platform-dependent | WinHTTP IPv6 fast fallback is enabled. The outcome depends on the host resolver. |
| 18. Adaptive receive buffers | Implemented, measured | Buffered reads use up to 128, 256, or 512 KiB. Direct reads on a cold origin start at 64 KiB below 32 MiB and grow with measured throughput. |
| 19. Bandwidth-delay-product tuning | Partial | Bounded flight-size helpers are present. Runtime BDP probing is not enabled. |
| 20. Connection prewarming | Gated | Requests start after destination approval or explicit resume. |
| 21. Asynchronous disk writes | Implemented, measured | Known lengths of at least 16 MiB qualify for direct I/O when the speed limit is off. WinHTTP and the destination must support it. Buffered writes remain available for older checkpoints. |
| 22. Double buffering | Partial | The 512 KiB buffers alternate while a write is outstanding. Each lane with a buffer of 1 MiB or more waits for write completion before reuse. |
| 23. Smarter disk flushing | Implemented, measured | Journal and data flushes run on a two-second checkpoint and on pause, failure, and close. |
| 24. Write coalescing | Implemented, measured | Network callbacks write bounded contiguous blocks at their final offsets. |
| 25. Memory buffer pooling | Implemented, measured | The slot pool is allocated once per transfer and bounded by 32 slots. |
| 26. Adaptive application buffer sizes | Implemented, measured | The same bounded buffer policy is selected from size and width. |
| 27. Reduced memory copying | Partial | Buffers are reused and ranges write directly to their final offsets. WinHTTP still owns one copy. |
| 28. Storage-aware scheduling | Gated | The queue does not yet classify local storage devices. |
| 29. Disk backpressure | Implemented, measured | Each slot waits for its prior write before submitting another. |
| 30. Parallel integrity verification | Implemented, measured | When a SHA-256 digest is available, direct transfers hash the contiguous prefix of completed writes in the background. Final verification falls back to a full read if needed. |
| 31. HTTP 429/rate-limit handling | Implemented, measured | 429 and 503 use `Retry-After` plus bounded exponential delay. `tests/retry.py` passes. |
| 32. Preserve validated ranges | Implemented, measured | A strong ETag allows the first missing range to validate a resume. An aligned journal can recover a final write padded to the next 4 KiB boundary. Tests cover extra sectors, changed content and invalid responses. |
| 33. Adaptive timeouts | Partial | WinHTTP timeouts are bounded and consistent. They are not yet learned per origin. |
| 34. Exponential retry backoff with jitter | Implemented, measured | Four retries use capped exponential delays and deterministic small jitter. |
| 35. Automatic network recovery | Implemented, measured | Failed ranges recover without discarding validated ranges. Drop and retry tests pass. |
| 36. Incremental checkpoints | Implemented, measured | `.part.json` journals are checkpointed every two seconds and on error. |
| 37. Damaged-chunk repair with trusted hashes | Partial | Full-file SHA-256 rejection is active. Per-piece trusted hashes are schema-gated and disabled. |
| 38. Concurrent verified mirrors | Gated | Requires explicit user-provided mirrors and matching validators or hashes. |
| 39. Fastest official CDN selection | Gated | No mirror list is invented or queried. |
| 40. Authorized peer-assisted downloads | Gated | No peer traffic is opened by default. |
| 41. Multiple independent network paths | Gated | No proxy, VPN, or second path is selected implicitly. |
| 42. Delta downloads | Gated | No basis file is read without an explicit recipe. |
| 43. Verified content deduplication | Gated | No local file is reused without an explicit trusted hash recipe. |
| 44. Concurrent-file downloading | Implemented, measured | All approved files can start together. See [desktop tests and timings](parallel-downloads.md). |
| 45. Dynamic bandwidth allocation across jobs | Implemented, measured | Active jobs share the cap. Multipart reads wait for their own deadlines while the worker processes other network and disk completions. A new limit applies to newly issued reads. |

## Algorithm ideas

| Idea | Status |
| --- | --- |
| A. Information-gain scheduler | Partial. Initial range probing and validator checks are active. |
| B. Shadow concurrency controller | Implemented, measured. It adds workers only after a progress sample. |
| C. Recursive straggler splitting | Gated. No duplicate active range writes. |
| D. Weighted work-stealing tickets | Partial. Freed workers steal equal-size queued tickets. |
| E. Tail insurance | Gated. No speculative duplicate bytes. |
| F. Range braiding | Gated. Ranges are assigned in journal order for simple recovery. |
| G. Bounded write-ahead ring | Partial. Direct I/O permits one pending write per lane. |
| H. Adaptive disk buffers | Partial. Network receive buffers adapt. Disk completion queues do not. |
| I. Coalesced durability | Implemented, measured. Two-second journals and close-time flushes are active. |
| J. Protocol micro-race | Partial. WinHTTP advertises and reports supported protocol use. |
| K. Verified mirror tournament | Gated. Explicit mirrors and hashes are required. |
| L. Shared bandwidth token bucket | Per-file pacing clocks share a common speed budget. Unused capacity on a slow job is not redistributed until the active set changes. |
| M. Compact per-origin profile | Per-worker history is kept in memory only. |
