"""Check updates against a loopback fixture or, with --live, the real release API."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import threading
import time
import tempfile

from windows import ROOT, click, close, command, ctrl, launch, text, u, wait, window


def check(exe):
    version = re.search(r'version:\s*"([0-9.]+)"', (ROOT / "src/package.blood").read_text()).group(1)
    with tempfile.TemporaryDirectory() as tmp:
        home = Path(tmp)
        (home / "queue.json").write_text(json.dumps(dict(folder=tmp, chosen=True, jobs=[])))
        proc = launch(exe, home)
        try:
            stamp = home / "last-update-check.txt"
            assert not stamp.exists()
            command(149)
            wait(lambda: stamp.exists() and u.IsWindowVisible(ctrl(381)), 20)
            print(text(380), text(383), flush=True)
            assert version in text(383)
            if text(380) == "Update available":
                assert text(381) == "Open GitHub"
                click(382)
            else:
                assert "up to date" in text(380)
                click(381)
            wait(lambda: not u.IsWindowVisible(ctrl(381)))
            assert int(stamp.read_text()) > 0
            assert not json.loads((home / "queue.json").read_text())["jobs"]
        finally:
            close(proc)


class Release(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_GET(self):
        if self.path != "/repos/hanisbad/Blood-Download-manager/releases/latest":
            self.send_error(404)
            return
        self.server.calls += 1
        if self.server.calls > 2:
            self.send_error(503)
            return
        version = "v0.10.0" if self.server.calls == 1 else "v0.6.0"
        body = json.dumps(dict(tag_name=version, draft=False, prerelease=False,
                               assets=[], body="notes")).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def fixture():
    # Compile an isolated copy so installed builds never need a URL override.
    with ThreadingHTTPServer(("127.0.0.1", 0), Release) as api, tempfile.TemporaryDirectory() as tmp:
        api.calls = 0
        home = Path(tmp)
        src = shutil.copytree(ROOT / "src", home / "src")
        module = src / "updates.blood"
        source = module.read_text("utf8")
        github = 'secure: true, host: "api.github.com", port: 443,'
        assert source.count(github) == 1
        local = f'secure: false, host: "127.0.0.1", port: {api.server_port},'
        module.write_text(source.replace(github, local), "utf8")
        exe = home / "Test.exe"
        subprocess.run(["blood", "build", "-o", exe], cwd=src, check=True)
        (home / "queue.json").write_text(json.dumps(dict(folder=tmp, chosen=True, jobs=[])))
        threading.Thread(target=api.serve_forever, daemon=True).start()
        proc = launch(exe, home)
        try:
            assert u.PostMessageW(window(), 0x113, 9, 0)
            wait(lambda: u.IsWindowVisible(ctrl(381)))
            assert text(380) == "Update available" and "0.10.0" in text(383)
            assert text(381) == "Open GitHub"
            click(382)
            wait(lambda: not u.IsWindowVisible(ctrl(381)))
            assert int((home / "last-update-check.txt").read_text()) > 0
            close(proc)
            proc = launch(exe, home)
            assert u.PostMessageW(window(), 0x113, 9, 0)
            time.sleep(.4)
            assert api.calls == 1
            command(149)
            wait(lambda: u.IsWindowVisible(ctrl(381)))
            assert "up to date" in text(380) and "0.6.0" in text(383)
            click(381)
            wait(lambda: not u.IsWindowVisible(ctrl(381)))
            stamp = home / "last-update-check.txt"
            stamp.unlink()
            command(149)
            wait(lambda: u.IsWindowVisible(ctrl(381)))
            assert "Could not check" in text(380)
            click(381)
            assert api.calls == 3
            assert not stamp.exists()
            close(proc)
            proc = launch(exe, home)
            assert u.PostMessageW(window(), 0x113, 9, 0)
            wait(lambda: api.calls == 4)
            assert not stamp.exists()
            print("Automatic notice, daily cooldown, manual check and retry after HTTP error passed.")
        finally:
            if proc.poll() is None:
                close(proc)
            api.shutdown()


if __name__ == "__main__":
    if sys.argv[1:2] == ["--live"]:
        check(Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else ROOT / "dist" / "BloodDM.exe")
    else:
        fixture()
