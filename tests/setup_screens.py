"""Interact with the private NSIS build only. Capture the native wizard pages."""
import ctypes as c
from ctypes import wintypes as wt
from hashlib import sha256
from pathlib import Path
import subprocess
import sys
import time
import winreg

from windows import ROOT, u, wait, capture

HERE = ROOT / ".controlled"
SETUP = HERE / "BloodDM-test-setup.exe"
DEST = HERE / "Blood Setup 日本語"
KEY = r"Software\BloodDMSetupTests\Microsoft\Windows\CurrentVersion\Uninstall\BloodDM"
CALLBACK = c.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)


def title(hwnd):
    buf = c.create_unicode_buffer(1024)
    u.SendMessageW(hwnd, 13, len(buf), c.addressof(buf))
    return buf.value.replace("&", "")


def classname(hwnd):
    buf = c.create_unicode_buffer(128)
    u.GetClassNameW(hwnd, buf, len(buf))
    return buf.value


def controls(pid, parent=None):
    found = []
    @CALLBACK
    def callback(hwnd, _):
        owner = wt.DWORD()
        u.GetWindowThreadProcessId(hwnd, c.byref(owner))
        if owner.value == pid and u.IsWindowVisible(hwnd):
            found.append(hwnd)
        return True
    if parent:
        u.EnumChildWindows(parent, callback, 0)
    else:
        u.EnumWindows(callback, 0)
    return found


def find_page(pid, label):
    for hwnd in controls(pid):
        if classname(hwnd) != "#32770":
            continue
        children = controls(pid, hwnd)
        if any(label in title(h) or label == classname(h) for h in children):
            return hwnd, children


def registration():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY) as key:
            return winreg.QueryValueEx(key, "InstallLocation")[0]
    except FileNotFoundError:
        return None


def bounds(hwnd):
    rect = wt.RECT()
    assert u.GetWindowRect(hwnd, c.byref(rect))
    return (rect.left, rect.top, rect.right, rect.bottom)


def upgrade(out):
    """A real upgrade defaults to preserving both choices, independently."""
    before = (DEST/"layout.txt").read_bytes()
    proc = subprocess.Popen([SETUP, "/LANG=en"],cwd=HERE)
    try:
        page, ctrls = wait(lambda: find_page(proc.pid,"Theme"))
        keep = next(h for h in ctrls if title(h) == "Keep my current layout")
        assert u.SendMessageW(keep,0xf0,0,0) == 1
        theme = next(h for h in ctrls if classname(h) == "ComboBox")
        assert u.SendMessageW(theme,0x147,0,0) == 2
        time.sleep(.17)
        capture(out/"setup-upgrade.png",page)
        assert u.SendMessageW(theme,0x14e,1,0) == 1
        u.SendMessageW(u.GetParent(theme),0x111,u.GetDlgCtrlID(theme) | 1 << 16,theme)
        assert u.PostMessageW(u.GetDlgItem(page,1),0xf5,0,0)
        page, ctrls = wait(lambda: find_page(proc.pid,"Google Chrome"))
        for name in ("Google Chrome","Mozilla Firefox"):
            assert u.SendMessageW(next(h for h in ctrls if title(h) == name),0xf0,0,0) == 1
        assert u.PostMessageW(u.GetDlgItem(page,1),0xf5,0,0)
        page, ctrls = wait(lambda: find_page(proc.pid,"Open the browser extension guide"),16)
        time.sleep(.2)
        capture(out/"setup-finish-blood.png",page)
        assert u.PostMessageW(u.GetDlgItem(page,1),0xf5,0,0)
        assert proc.wait(10) == 0
        assert (DEST/"layout.txt").read_bytes() == before
        assert (DEST/"theme.txt").read_text().startswith("blood|")
        assert (DEST/"BloodDM.ico").read_bytes() == (ROOT/"src/assets/red.ico").read_bytes()
    finally:
        if proc.poll() is None:
            proc.terminate()
            proc.wait(8)


def run(out):
    assert not DEST.exists() and not registration(), "Test setup is in use"
    assert SETUP.is_file()
    proc = subprocess.Popen([SETUP], cwd=HERE)
    try:
        dialog, ctrls = wait(lambda: find_page(proc.pid, "ComboBox"), 10)
        box = next(h for h in ctrls if classname(h) == "ComboBox")
        assert u.SendMessageW(box, 0x146, 0, 0) == 12
        english = c.create_unicode_buffer("English")
        assert u.SendMessageW(box, 0x14d, -1, c.addressof(english)) >= 0
        time.sleep(.25)
        capture(out/"setup-language.png", dialog)
        assert u.PostMessageW(u.GetDlgItem(dialog, 1), 0xf5, 0, 0)
        dialog, ctrls = wait(lambda: find_page(proc.pid, "Theme"))
        classic, modern = (next(h for h in ctrls if title(h) == name) for name in ("Classic", "Modern"))
        def checked(h):
            return u.SendMessageW(h, 0xf0, 0, 0) == 1
        assert checked(classic) and not checked(modern)
        assert not any(title(h) == "Keep my current layout" for h in ctrls)
        pictures = [h for h in ctrls if classname(h) == "Static" and
                    u.GetWindowLongW(h, -16) & 31 == 14 and u.SendMessageW(h, 0x173, 0, 0)]
        assert len(pictures) == 2, pictures
        original = [bounds(h) for h in pictures]
        assert original[0][2] < original[1][0]
        time.sleep(.22)
        capture(out/"setup-blood.png", dialog)
        theme = next(h for h in ctrls if classname(h) == "ComboBox")
        assert u.SendMessageW(theme, 0x146, 0, 0) == 2
        assert u.SendMessageW(theme, 0x147, 0, 0) == 1
        blood_icon = u.SendMessageW(dialog, 0x7F, 1, 0)
        assert blood_icon
        # Fresh setup starts on Blood. Leave Neutral selected so the
        # upgrade test can switch back to Blood and verify the shortcut.
        for index in (0, 1, 0):
            assert u.SendMessageW(theme, 0x14e, index, 0) == index
            u.SendMessageW(u.GetParent(theme), 0x111, u.GetDlgCtrlID(theme) | 1 << 16, theme)
            icon = u.SendMessageW(dialog, 0x7F, 1, 0)
            assert icon and (icon == blood_icon) == (index == 1)
            assert all(u.SendMessageW(h,0x173,0,0) for h in pictures)
            assert [bounds(h) for h in pictures] == original, [bounds(h) for h in pictures]
        time.sleep(.17)
        capture(out/"setup-layout.png", dialog)
        for index, target in ((1,modern), (0,classic), (1,modern)):
            u.SendMessageW(pictures[index], 0x201, 1, 0x00080008)
            u.SendMessageW(pictures[index], 0x202, 0, 0x00080008)
            wait(lambda: checked(target))
            assert checked(modern) != checked(classic)
        assert u.PostMessageW(u.GetDlgItem(dialog, 1), 0xf5, 0, 0)
        dialog, ctrls = wait(lambda: find_page(proc.pid, "Google Chrome"))
        for label in ("Google Chrome", "Mozilla Firefox"):
            button = next(h for h in ctrls if title(h) == label)
            assert u.SendMessageW(button, 0xf0, 0, 0) == 0
            u.SendMessageW(button, 0xf5, 0, 0)
            assert u.SendMessageW(button, 0xf0, 0, 0) == 1
        assert u.PostMessageW(u.GetDlgItem(dialog, 3), 0xf5, 0, 0)
        dialog, ctrls = wait(lambda: find_page(proc.pid, "Theme"))
        wait(lambda: checked(next(h for h in ctrls if title(h) == "Modern")))
        theme = next(h for h in ctrls if classname(h) == "ComboBox")
        assert u.SendMessageW(theme, 0x147, 0, 0) == 0
        assert u.PostMessageW(u.GetDlgItem(dialog, 1), 0xf5, 0, 0)
        dialog, ctrls = wait(lambda: find_page(proc.pid, "Google Chrome"))
        assert all(checked(next(h for h in ctrls if title(h) == label))
                   for label in ("Google Chrome", "Mozilla Firefox"))
        time.sleep(.25)
        capture(out/"setup-browsers.png", dialog)
        assert u.PostMessageW(u.GetDlgItem(dialog, 1), 0xf5, 0, 0)
        dialog, ctrls = wait(lambda: find_page(proc.pid, "Open the browser extension guide"), 16)
        run_box = next(h for h in ctrls if title(h).startswith("Run "))
        assert u.SendMessageW(run_box, 0xf0, 0, 0) == 0
        time.sleep(.2)
        capture(out/"setup-finish.png", dialog)
        assert u.PostMessageW(u.GetDlgItem(dialog, 1), 0xf5, 0, 0)
        assert proc.wait(timeout=8) == 0
        assert registration() == str(DEST)
        assert (DEST/"language.txt").read_text() == "en"
        assert (DEST/"layout.txt").read_text().startswith("modern|")
        assert (DEST/"theme.txt").read_text().startswith("neutral|")
        assert (DEST/"BloodDM.ico").read_bytes() == (ROOT/"src/assets/blooddm.ico").read_bytes()
        assert (DEST/"Blood Test.lnk").is_file()
        for item in ("BloodDM.exe", "chrome/manifest.json", "firefox/manifest.json", "docs/browser-install.html"):
            assert sha256((ROOT/"dist"/item).read_bytes()).digest() == sha256((DEST/item).read_bytes()).digest()
        if "--check-guide" in sys.argv:
            subprocess.run(["node",ROOT/"tests/guide.cjs",DEST/"docs/browser-install.html",HERE],
                           cwd=ROOT,timeout=50,check=True)
        upgrade(out)
        print("Interactive setup passed. Verified 12 languages, both layout previews, Back navigation, both checkboxes, guide, app and browser payloads.")
    except BaseException:
        for hwnd in controls(proc.pid):
            print(title(hwnd), [(classname(h), title(h)) for h in controls(proc.pid, hwnd)][:24])
        raise
    finally:
        if proc.poll() is None:
            proc.terminate()
            proc.wait(8)
        if registration() == str(DEST) and (DEST/"Uninstall.exe").is_file():
            subprocess.run([DEST/"Uninstall.exe", "/S"], cwd=HERE, timeout=15, check=True)
            wait(lambda: not registration() and not DEST.exists(), 15)


if __name__ == "__main__":
    run(Path(sys.argv[1]) if len(sys.argv) > 1 and not sys.argv[1].startswith("--") else ROOT / "docs")
