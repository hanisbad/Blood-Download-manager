// Narrow ABI shared with Blood. Only the worker owns a live session.
#pragma once
#include <stdint.h>
#include <wchar.h>

struct PeerState {
    uint64_t instance, total, done, upload, peers, limit, phase;
};
enum PeerOp { Inspect, Begin, Poll, Publish, Stop, Discard };
enum PeerError {
    OK, Missing, Invalid, Unsafe, Storage, Network, Changed, IoError, Conflict
};
#define PEER_ARGS uint32_t operation, struct PeerState* io, const wchar_t* source, \
    const wchar_t* stage, const wchar_t* dest, const wchar_t* expected, \
    wchar_t* name, wchar_t* id
typedef uint32_t (*PeerFn)(PEER_ARGS);
