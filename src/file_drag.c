// Use the Shell's file object so Explorer and regular CF_HDROP targets both
// receive a real path. No file handles or pointers to UI state cross threads.
#define COBJMACROS
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <shlobj.h>

void bdm_drag_file(HWND list, const wchar_t *path) {
    wchar_t full[32768];
    DWORD len = GetFullPathNameW(path, ARRAYSIZE(full), full, NULL);
    if (!len || len >= ARRAYSIZE(full)) return;
    DWORD attrs = GetFileAttributesW(full);
    if (attrs == INVALID_FILE_ATTRIBUTES || (attrs & FILE_ATTRIBUTE_DIRECTORY)) return;
    if (FAILED(OleInitialize(NULL))) return;
    IShellItem *item = NULL;
    if (SUCCEEDED(SHCreateItemFromParsingName(full, NULL, &IID_IShellItem, (void **)&item))) {
        IDataObject *data = NULL;
        if (SUCCEEDED(IShellItem_BindToHandler(item, NULL, &BHID_DataObject,
                                               &IID_IDataObject, (void **)&data))) {
            DWORD effect = DROPEFFECT_NONE;
            SHDoDragDrop(list, data, NULL, DROPEFFECT_COPY, &effect);
            IDataObject_Release(data);
        }
        IShellItem_Release(item);
    }
    OleUninitialize();
}
