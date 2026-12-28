"""Live right-click test. Requires a visible Chrome for Testing window, Playwright, FFmpeg and pwsh."""
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
import winreg

from browser import ID, KEY
from transfers import File, Origin
from video_fixture import make_video, serve_video
from windows import ROOT, choose, ctrl, u, wait, window


class Clip(File):
    def do_GET(self):
        if serve_video(self):
            return
        token = re.fullmatch(r"/video/(blood-menu-[a-f0-9]{16})", self.path)
        if not token:
            self.send_error(404)
            return
        body = (f'<!doctype html><title>{token[1]}</title>'
                '<video muted src="/manual.webm" preload="auto" controls></video>').encode()
        self.send_response(200)
        self.send_header("Content-Type","text/html")
        self.send_header("Content-Length",str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def run(exe, chrome, extension):
    assert not window()
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY):
            raise RuntimeError("An existing Chromium host registration would conflict with this test")
    except FileNotFoundError:
        pass
    with Origin() as server, tempfile.TemporaryDirectory(prefix="blood-chrome-menu-") as tmp:
        server.RequestHandlerClass = Clip
        server.video = make_video()
        root = Path(tmp)
        host = root/"test-host.json"
        downloads = root/"Downloads"
        downloads.mkdir()
        (root/"queue.json").write_text(json.dumps(dict(chosen=True, neutral=True, classic=True,
                                                       folder=str(downloads))))
        host.write_text(json.dumps(dict(name="org.blooddm.bridge",description="Blood Download Manager",
                                      path=str(exe),type="stdio",allowed_origins=[f"chrome-extension://{ID}/"])))
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, KEY) as key:
            winreg.SetValueEx(key, "", 0, winreg.REG_SZ, str(host))
        try:
            with subprocess.Popen(["node", ROOT/"tests"/"chrome_menu.cjs", root, server.url, extension, chrome]) as proc:
                deadline = time.monotonic() + 60
                prompts = 0
                while proc.poll() is None:
                    if time.monotonic() > deadline:
                        proc.kill()
                        raise TimeoutError("Chrome menu test did not finish")
                    if window() and u.IsWindowVisible(ctrl(194)):
                        prompts += 1
                        choose(downloads)
                        wait(lambda: not u.IsWindowVisible(ctrl(194)))
                    time.sleep(.03)
                assert proc.returncode == 0
            assert prompts == 1
            assert (downloads/"manual.webm").read_bytes() == server.video
            assert len(list(downloads.iterdir())) == 1
            print("Chrome right-click saved an exact copy of the playable clip after one folder prompt.")
        finally:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY) as key:
                assert winreg.QueryValueEx(key, "")[0] == str(host)
                assert winreg.QueryInfoKey(key)[:2] == (0,1)
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, KEY)
            if window():
                u.PostMessageW(window(),16,0,0)
                wait(lambda: not window(),18)


if __name__ == "__main__":
    run(*(Path(arg).resolve() for arg in sys.argv[1:]))
