// Run a Windows test on a private desktop without switching the input desktop.
// Python's subprocess.STARTUPINFO ignores an assigned lpDesktop attribute.
#include <windows.h>
#include <stdio.h>
#include <wchar.h>

int wmain(int argc, wchar_t **argv) {
    if (argc < 2) return 2;
    wchar_t name[80];
    swprintf(name, 80, L"BloodDMTests%lu_%llu", GetCurrentProcessId(), GetTickCount64());
    // Forward the original arguments with their quoting intact.
    wchar_t *cmd = GetCommandLineW();
    if (*cmd == L'"') {
        cmd = wcschr(cmd + 1, L'"');
        if (!cmd) return 2;
        cmd++;
    } else {
        cmd += wcscspn(cmd, L" \t");
    }
    cmd += wcsspn(cmd, L" \t");
    HDESK desktop = CreateDesktopW(name, NULL, NULL, 0, GENERIC_ALL, NULL);
    if (!desktop) return 3;
    STARTUPINFOW startup = { .cb = sizeof(startup), .lpDesktop = name };
    startup.dwFlags = STARTF_USESTDHANDLES;
    startup.hStdInput = GetStdHandle(STD_INPUT_HANDLE);
    startup.hStdOutput = GetStdHandle(STD_OUTPUT_HANDLE);
    startup.hStdError = GetStdHandle(STD_ERROR_HANDLE);
    SetHandleInformation(startup.hStdOutput, HANDLE_FLAG_INHERIT, HANDLE_FLAG_INHERIT);
    SetHandleInformation(startup.hStdError, HANDLE_FLAG_INHERIT, HANDLE_FLAG_INHERIT);
    PROCESS_INFORMATION child;
    DWORD status = 4;
    if (CreateProcessW(argv[1], cmd, NULL, NULL, TRUE, 0, NULL, NULL, &startup, &child)) {
        CloseHandle(child.hThread);
        fwprintf(stderr, L"Test desktop: %ls\n", name);
        if (WaitForSingleObject(child.hProcess, INFINITE) == WAIT_OBJECT_0)
            GetExitCodeProcess(child.hProcess, &status);
        CloseHandle(child.hProcess);
    } else {
        fwprintf(stderr, L"Could not start test process (Windows error %lu)\n", GetLastError());
    }
    CloseDesktop(desktop);
    return (int)status;
}
