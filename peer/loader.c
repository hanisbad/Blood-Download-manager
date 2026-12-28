// Optional peer runtime. HTTP startup never loads libtorrent. Resolve a
// versioned entry point next to this executable, never in the current folder.
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include "abi.h"

static INIT_ONCE once = INIT_ONCE_STATIC_INIT;
static PeerFn run;

static BOOL CALLBACK resolve_peer(PINIT_ONCE init, PVOID param, PVOID* ctx) {
    (void)init; (void)param; (void)ctx;
    wchar_t path[32768];
    DWORD len = GetModuleFileNameW(NULL, path, ARRAYSIZE(path));
    if (!len || len >= ARRAYSIZE(path)) return FALSE;
    while (len && path[len-1] != L'\\') --len;
    const wchar_t dll[] = L"BloodPeer.dll";
    if (!len || len + ARRAYSIZE(dll) > ARRAYSIZE(path)) return FALSE;
    for (unsigned i = 0; i < ARRAYSIZE(dll); ++i) path[len+i] = dll[i];
    HMODULE mod = LoadLibraryExW(path, NULL, LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR | LOAD_LIBRARY_SEARCH_SYSTEM32);
    if (!mod) return FALSE;
    run = (PeerFn)GetProcAddress(mod, "blood_peer_v1");
    if (!run) FreeLibrary(mod);
    return run != NULL;
}

uint32_t bdm_peer(PEER_ARGS) {
    if (!InitOnceExecuteOnce(&once, resolve_peer, NULL, NULL)) return Missing;
    return run(operation, io, source, stage, dest, expected, name, id);
}
