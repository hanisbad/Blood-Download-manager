# Optimization matrix

This matrix records the 45-item optimization brief and the related algorithm ideas. “Implemented” means the code is on the transfer path. “Measured” means the implementation was exercised by a test in this repository. Features that need user-supplied mirrors, peers, credentials, or operating-system support stay disabled.

| Item | Status | Evidence or boundary |
| --- | --- | --- |
| 1. Continuous adaptive parallelism | Implemented, measured | A bounded controller grows the active worker set from four when progress is below its hysteresis threshold. `tests/transfers.py` and `tests/large_compare.py` pass. |
| 2. Dynamic segment splitting | Partial | Fine-grained tickets let a freed worker claim unfinished work. Recursive splitting of an active range is disabled to avoid duplicate writes. |
| 3. Adaptive segment sizes | Implemented, measured | Ticket quantum scales from 1 MiB to 16 MiB by file size. Large fixtures completed with exact hashes. |
| 4. Endgame acceleration | Gated | Duplicate tail requests are disabled. First-writer-wins hedging needs per-piece hashes and a duplicate-byte budget. |
| 5. Weighted segment allocation | Partial | Equal boundaries plus work stealing are active. Rate-weighted boundaries are not enabled. |
| 6. Predictive scheduling | Partial | Measured progress controls worker growth. A finish-time predictor is not enabled. |
| 7. Stalled connection replacement | Implemented, measured | Network callbacks retry the same journal range up to four times. Drop and truncated-response tests pass. |
| 8. Dynamic range merging | Gated | Merging active ranges would complicate validated offsets and is not needed for the current single-file queue. |
| 9. Single-stream optimization | Implemented, measured | One worker is used when the caller selects limit 1. The transfer benchmark covers this path. |
| 10. Per-server learning | Gated | The profile data model exists, but no persistent origin history is written or used yet. |
| 11. HTTP/2 multiplexing | Platform-dependent | WinHTTP HTTP/2 is offered through `WINHTTP_OPTION_ENABLE_HTTP_PROTOCOL`. The local HTTP/1.1 fixture reports protocol 0. |
| 12. HTTP/3/QUIC | Platform-dependent | WinHTTP HTTP/3 is offered where the OS and server support it. No HTTP/3 claim is made for the local fixture. |
| 13. Protocol benchmarking | Partial, measured | The request path records `WINHTTP_OPTION_HTTP_PROTOCOL_USED` when available. A protocol race is not forced. |
| 14. Connection pooling | Implemented, measured | One WinHTTP session and connection are reused for the multipart transfer. Cross-job pooling is not used. |
| 15. TLS session resumption | Platform-dependent | WinHTTP owns TLS reuse inside the session. It depends on the server and OS. |
| 16. DNS caching | Platform-dependent | Name resolution remains inside WinHTTP. No custom cache is added. |
| 17. IPv4/IPv6 racing | Platform-dependent | WinHTTP IPv6 fast fallback is enabled. The outcome depends on the host resolver. |
| 18. Adaptive receive buffers | Implemented, measured | Per-slot buffers are bounded at 128, 256, or 512 KiB by file size and worker count. |
| 19. Bandwidth-delay-product tuning | Partial | Bounded flight-size helpers are present. Runtime BDP probing is not enabled. |
| 20. Connection prewarming | Gated | The product keeps one active file and does not prewarm a queued URL without an explicit start. |
| 21. Asynchronous disk writes | Blocked by safety boundary | Writes use explicit offsets but remain synchronous. This avoids an untested completion-ring race. |
| 22. Double buffering | Partial | Each active network slot has a reusable receive buffer. A disk write-ahead ring is not enabled. |
| 23. Smarter disk flushing | Implemented, measured | Journal and data flushes run on a two-second checkpoint and on pause, failure, and close. |
| 24. Write coalescing | Implemented, measured | Network callbacks write bounded contiguous blocks at their final offsets. |
| 25. Memory buffer pooling | Implemented, measured | The slot pool is allocated once per transfer and bounded by 32 slots. |
| 26. Adaptive application buffer sizes | Implemented, measured | The same bounded buffer policy is selected from size and width. |
| 27. Reduced memory copying | Partial | Buffers are reused and ranges write directly to their final offsets. WinHTTP still owns one copy. |
| 28. Storage-aware scheduling | Gated | The queue does not yet classify local storage devices. |
| 29. Disk backpressure | Implemented, measured | Synchronous `WriteFile` completion naturally stops a slot before its next read. |
| 30. Parallel integrity verification | Partial, measured | Optional CLI SHA-256 validation uses Windows CNG with bounded reads. It runs after transfer, not in parallel. |
| 31. HTTP 429/rate-limit handling | Implemented, measured | 429 and 503 use `Retry-After` plus bounded exponential delay. `tests/retry.py` passes. |
| 32. Preserve validated ranges | Implemented, measured | The journal retains completed offsets through temporary failures and restarts. |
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
| 44. Concurrent-file downloading | Product policy | The queue intentionally runs one active file so folder prompts, pause, and bandwidth remain predictable. |
| 45. Dynamic bandwidth allocation across jobs | Product policy | There is no cross-file token bucket while only one file is active. |

## Algorithm ideas

| Idea | Status |
| --- | --- |
| A. Information-gain scheduler | Partial. Initial range probing and validator checks are active. |
| B. Shadow concurrency controller | Implemented, measured. It adds workers only after a progress sample. |
| C. Recursive straggler splitting | Gated. No duplicate active range writes. |
| D. Weighted work-stealing tickets | Partial. Freed workers steal equal-size queued tickets. |
| E. Tail insurance | Gated. No speculative duplicate bytes. |
| F. Range braiding | Gated. Ranges are assigned in journal order for simple recovery. |
| G. Bounded write-ahead ring | Gated. Current writes are synchronous and bounded. |
| H. Adaptive disk buffers | Partial. Network receive buffers adapt. Disk completion queues do not. |
| I. Coalesced durability | Implemented, measured. Two-second journals and close-time flushes are active. |
| J. Protocol micro-race | Partial. WinHTTP advertises and reports supported protocol use. |
| K. Verified mirror tournament | Gated. Explicit mirrors and hashes are required. |
| L. Shared bandwidth token bucket | Product policy. Only one active job exists. |
| M. Compact per-origin profile | Gated. The schema is present, persistent learning is not. |
