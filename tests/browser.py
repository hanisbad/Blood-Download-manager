"""Use an isolated Chromium profile and temporary current-user Chromium host registration.
Set BLOOD_TEST_MINIMIZED=1 to start Blood and minimize it before the first real click.
"""
import ctypes as c
from ctypes import wintypes as wt
import json
import os
import shutil
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import winreg

from transfers import BODY, Origin, File
from windows import ROOT, wait, window, u, capture, ctrl, choose, click

KEY = r"Software\Chromium\NativeMessagingHosts\org.blooddm.bridge"
ID = "macpeeljecjfhgmoalgpfckgnjemkdfb"


class BrowserFile(File):
    def do_GET(self):
        if self.path == "/favicon.ico":
            icon = (ROOT / "src/assets/icon16.png").read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.send_header("Content-Length", str(len(icon)))
            self.end_headers()
            self.wfile.write(icon)
            return
        if self.path == "/page":
            html = b'''<link rel="icon" href="/favicon.ico"><a download id="auto" href="/bench/sample.bin">Download</a>
                       <a download id="b0" href="/slow/Workshop.mp4">Video</a>
                       <a download id="b1" href="/slow/Photos.zip">Photos</a>
                       <a download id="b2" href="/direct/Itinerary.pdf">Itinerary</a>
                       <a download id="b3" href="/direct/Notes.txt">Notes</a>
                       <a download id="fallback" href="/login/signed-in.bin">Private link</a>
                       <a download id="site" href="/direct/exempt.dat">Exempt host</a>
                       <a download id="type" href="/direct/skip.PDF?download=1">Exempt type</a>
                       <a download id="video-off" href="/direct/browser-video.mp4">Video disabled</a>
                       <a download id="off" href="/direct/browser-only.bin">Disabled</a>'''
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(html)))
            self.end_headers()
            self.wfile.write(html)
            return
        if "BloodDM" in self.headers.get("User-Agent", ""):
            if self.path.startswith("/login/"):
                self.send_error(403)
                return
            return super().do_GET()
        self.send_response(200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Disposition", "attachment")
        self.send_header("Content-Length", str(len(BODY)))
        self.end_headers()
        for i in range(0, len(BODY), 256*1024):
            self.wfile.write(BODY[i:i+256*1024])
            time.sleep(.012)


def main():
    assert not window()
    exe = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT / "dist" / "BloodDM.exe"
    binary = sys.argv[2] if len(sys.argv) > 2 else ""
    extension = Path(sys.argv[3]).resolve() if len(sys.argv) > 3 else ROOT / "chrome"
    with Origin() as server, tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        server.RequestHandlerClass = BrowserFile
        root = Path(tmp)
        host = root / "host.json"
        host.write_text(json.dumps(dict(name="org.blooddm.bridge", description="Blood Download Manager",
                                        path=str(exe), type="stdio", allowed_origins=[f"chrome-extension://{ID}/"])))
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY):
                raise RuntimeError("Test would overwrite an existing Chromium host registration")
        except FileNotFoundError:
            pass
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, KEY) as key:
            winreg.SetValueEx(key, "", 0, winreg.REG_SZ, str(host))
        try:
            screen = Path(sys.argv[4]) if len(sys.argv) > 4 else None
            handles, heights, pictured = set(), {}, False
            minimized = os.environ.get("BLOOD_TEST_MINIMIZED") == "1"
            desktop = None
            prompts = 0
            deadline = time.monotonic() + 75
            with subprocess.Popen(["node", ROOT / "tests" / "browser.cjs", root, server.url,
                                   extension, binary]) as proc:
                while proc.poll() is None:
                    if time.monotonic() > deadline:
                        proc.kill()
                        raise TimeoutError("Extension test did not finish")
                    if minimized and desktop is None and (root / "click-ready").exists():
                        desktop = subprocess.Popen([exe, "--browser-window"], cwd=root,
                                                   env=dict(os.environ, BLOOD_DM_HOME=str(root)))
                        wait(lambda: window() and u.IsWindowVisible(ctrl(204)))
                        click(204)
                        wait(lambda: u.IsWindowVisible(ctrl(132)))
                        click(165)
                        wait(lambda: u.IsIconic(window()))
                        handles.add(window())
                        (root / "minimized").touch()
                    hwnd = window()
                    if hwnd and u.IsWindowVisible(ctrl(204)):
                        click(204)
                        wait(lambda: not u.IsWindowVisible(ctrl(204)))
                    if hwnd and u.IsWindowVisible(ctrl(132)) and not u.IsIconic(hwnd):
                        if u.IsWindowVisible(ctrl(194)):
                            prompts += 1
                            assert u.GetParent(u.GetParent(ctrl(194))) == hwnd
                            if minimized:
                                assert desktop is not None and not u.IsIconic(hwnd)
                                print("Chrome restored a minimized manager and raised Download File Info.")
                            assert not (root / "Downloads" / "sample.bin").exists()
                            choose(remember=True)
                            wait(lambda: not u.IsWindowVisible(ctrl(194)))
                        handles.add(hwnd)
                        count = u.SendMessageW(ctrl(121), 0x18b, 0, 0)
                        box = wt.RECT()
                        u.GetWindowRect(hwnd, c.byref(box))
                        heights.setdefault(count, box.bottom - box.top)
                        if count == 5 and screen and not pictured:
                            time.sleep(.08)
                            if u.IsWindowVisible(ctrl(132)) and not u.IsIconic(hwnd):
                                capture(screen, hwnd)
                                pictured = True
                    time.sleep(.025)
                assert proc.returncode == 0
            assert prompts == 1, prompts
            assert len(handles) == 1 and window() in handles, handles
            assert heights[5] > heights[1] and (not screen or pictured), heights
            wait(lambda: (u.IsWindowVisible(ctrl(301)) or u.IsWindowVisible(ctrl(103))) and not u.IsWindowVisible(ctrl(132)))
            for name in ["sample.bin", "Workshop.mp4", "Photos.zip", "Itinerary.pdf", "Notes.txt"]:
                assert (root / "Downloads" / name).read_bytes() == BODY, name
            if screen:
                for name in ("extension.png", "disabled.png"):
                    shutil.copyfile(root / name, screen.with_name(name))
            print(f"5 x {len(BODY):,} bytes verified. One window grew from {heights[1]} to {heights[5]} px and expanded to full view.")
        finally:
            print("Desktop window", window(), "requests", server.requests[:4])
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY) as key:
                assert winreg.QueryValueEx(key, "")[0] == str(host), "Host changed during test"
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, KEY)
            if window():
                u.PostMessageW(window(), 16, 0, 0)
                wait(lambda: not window(), 18)
            if desktop is not None:
                assert desktop.wait(timeout=5) == 0


if __name__ == "__main__":
    main()
