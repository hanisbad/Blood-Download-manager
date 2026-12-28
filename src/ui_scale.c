// The window procedure, layout and owner-draw callbacks all run on one UI
// thread. A DPI change updates both coordinate systems before WM_SIZE runs.
#include <windows.h>

static int ui_dpi;

int bdm_dpi(void) {
    return ui_dpi ? ui_dpi : (int)GetDpiForSystem();
}

void bdm_set_dpi(int dpi) {
    ui_dpi = dpi;
}
