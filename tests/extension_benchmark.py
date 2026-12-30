"""Compare the shipped and local extension workers in isolated Windows profiles.

Requires Node + Playwright for Chrome, Selenium + geckodriver for Firefox.
Run on a separate test desktop. Never switches or uses installed host entries.

    gcc -municode tests/isolated.c -o .verify/isolated.exe -luser32
    .verify/isolated.exe (py -c 'import sys; print(sys.executable)') -B tests/extension_benchmark.py --help
"""
import argparse
import ctypes as c
from ctypes import wintypes as wt
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
import time
import uuid
import winreg
import zipfile

from transfers import BODY, File, Origin
from windows import ROOT, choose, ctrl, u, wait, window

HERE = Path(__file__).parent
FF_ID = "blooddm@example.invalid"
CHROME_ID = "macpeeljecjfhgmoalgpfckgnjemkdfb"


def check_desktop(hwnd=None):
    """Refuse to launch on the input desktop, and check each real app window."""
    u.GetThreadDesktop.restype = u.OpenInputDesktop.restype = wt.HANDLE
    u.GetUserObjectInformationW.argtypes = [wt.HANDLE, wt.INT, wt.LPVOID, wt.DWORD, c.POINTER(wt.DWORD)]
    u.CloseDesktop.argtypes = [wt.HANDLE]

    def name(handle):
        buf = c.create_unicode_buffer(256)
        size = wt.DWORD()
        if not u.GetUserObjectInformationW(handle, 2, buf, c.sizeof(buf), c.byref(size)):
            raise c.WinError()
        return buf.value

    desktop = name(u.GetThreadDesktop(c.windll.kernel32.GetCurrentThreadId()))
    active = u.OpenInputDesktop(0, False, 1)
    if not active:
        raise c.WinError()
    try:
        if desktop == name(active) or desktop.lower() == "default":
            raise RuntimeError("Run this benchmark on a private Windows desktop")
    finally:
        u.CloseDesktop(active)
    if hwnd and name(u.GetThreadDesktop(u.GetWindowThreadProcessId(hwnd, None))) != desktop:
        raise RuntimeError("BloodDM launched outside the benchmark desktop")
    return desktop


class Fixture(File):
    def do_POST(self):
        s = self.server
        if self.path != "/" + s.token:
            return self.send_error(404)
        item = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        try:
            if "names" in item:
                if not s.names:
                    wait(lambda: window() and u.IsWindowVisible(ctrl(194)), 10)
                    choose(remember=True)
                for name in item["names"]:
                    assert name == f"file-{len(s.names)+1}.bin"
                    target = s.home / "Downloads" / name
                    def complete():
                        try:
                            return target.read_bytes() == BODY[:1027]
                        except (FileNotFoundError, PermissionError):
                            return False
                    wait(complete, 10, .005)
                    s.names.add(name)
            else:
                s.report = item
                s.done.set()
        except Exception as error:
            s.report = {"error": repr(error)}
            s.done.set()
        self.send_response(200)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Content-Length", "0")
        self.end_headers()


@contextmanager
def host_registration(home, exe, firefox, alias):
    # A unique registration avoids touching the user's installed BloodDM.
    vendor = "Mozilla" if firefox else r"Google\Chrome"
    key = rf"Software\{vendor}\NativeMessagingHosts\{alias}"
    manifest = dict(name=alias, description="BloodDM comparison", type="stdio", path=str(exe))
    if firefox:
        manifest["allowed_extensions"] = [FF_ID]
    else:
        manifest["allowed_origins"] = [f"chrome-extension://{CHROME_ID}/"]
    file = home / "firefox-host.json"
    file.write_text(json.dumps(manifest))
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key):
            raise RuntimeError("Registration exists")
    except FileNotFoundError:
        pass
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, key) as handle:
        winreg.SetValueEx(handle, "", 0, winreg.REG_SZ, str(file))
    try:
        yield
    finally:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as handle:
            assert winreg.QueryValueEx(handle, "")[0] == str(file)
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, key)


def browser_run(s, firefox, extension, options):
    home = s.home
    env = dict(os.environ, BLOOD_DM_HOME=str(home))
    if firefox:
        from selenium import webdriver
        from selenium.webdriver.firefox.service import Service
        opts = webdriver.FirefoxOptions()
        opts.binary_location = str(options.firefox.resolve())
        opts.add_argument("-headless")
        with zipfile.ZipFile(home / "addon.xpi", "w") as archive:
            for item in extension.iterdir():
                archive.write(item, item.name)
        driver = Service(executable_path=str(options.gecko.resolve()), env=env)
        with webdriver.Firefox(options=opts, service=driver) as browser:
            installed = browser.install_web_extension(str(home / "addon.xpi"), permanent=False)
            assert installed.id == FF_ID
            if not s.done.wait(60):
                raise TimeoutError("Firefox worker timed out")
            return browser.capabilities["browserVersion"]
    with subprocess.Popen(["node", HERE / "extension_benchmark.cjs", home,
                           extension, options.chrome.resolve()], env=env) as child:
        try:
            for _ in range(600):
                if s.done.wait(.1) or child.poll() is not None:
                    break
            (home / "done").touch()
            assert child.wait(10) == 0 and s.done.is_set()
        finally:
            if child.poll() is None:
                child.kill()
    return (home / "version").read_text()


def run(options, browser, variant):
    desktop = check_desktop()
    assert not window()
    firefox = browser == "firefox"
    app = options.old if variant == "release" else options.new
    if variant == "before":
        app = options.before
    addon = app if variant in ("bridge", "before") else options.old
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder, Origin() as s:
        home = s.home = Path(folder)
        s.RequestHandlerClass = Fixture
        s.token = uuid.uuid4().hex
        s.done = threading.Event()
        s.names = set()
        (home / "Downloads").mkdir()
        (home / "queue.json").write_text(json.dumps(dict(chosen=True, classic=True, neutral=True,
            folder=str(home / "Downloads"), jobs=[])))
        alias = "org.blooddm.test_" + uuid.uuid4().hex
        extension = shutil.copytree(addon / browser, home / "extension")
        worker = extension / "worker.js"
        code = worker.read_text("utf8")
        if variant in ("bridge", "before"):
            sdk = extension / "bloodbridge.js"
            source = sdk.read_text("utf8")
            assert source.count("runtime.connectNative(host)") == 1
            # Only change the OS routing name. Keep the negotiated app identity.
            sdk.write_text(source.replace("runtime.connectNative(host)", f"runtime.connectNative('{alias}')"), "utf8")
        else:
            assert code.count("'org.blooddm.bridge'") == 1
            code = code.replace("'org.blooddm.bridge'", repr(alias))
        settings = dict(base=s.url, token=s.token, singles=options.singles, waves=options.waves)
        code += "\n" + (HERE / "extension_workload.js").read_text("utf8")
        code += "\nsetTimeout(() => measureExtension(" + json.dumps(settings) + "), 750);\n"
        worker.write_text(code, "utf8")
        exe = app.resolve() / "BloodDM.exe"
        with host_registration(home, exe, firefox, alias):
            try:
                version = browser_run(s, firefox, extension, options)
                if not window() or check_desktop(window()) != desktop:
                    raise RuntimeError("Missing isolated BloodDM window")
                if "error" in s.report:
                    raise AssertionError(dict(browser=browser, variant=variant, report=s.report,
                        recent_requests=s.requests[-10:], saved=sorted(s.names),
                        tickets=[p.name for p in home.glob("incoming-*")]))
                n = 1 + options.singles + 4 * options.waves
                assert s.report["count"] == len(s.names) == n
                jobs = json.loads((home / "queue.json").read_text("utf8"))["jobs"]
                assert len(jobs) == n and {j["name"] for j in jobs} == s.names
                assert {p.name for p in (home / "Downloads").iterdir()} == s.names
                assert sum(r[1] == "bytes=0-0" for r in s.requests) == n
                return dict(browser=browser, version=version, variant=variant, **s.report)
            finally:
                if window():
                    u.PostMessageW(window(), 16, 0, 0)
                    wait(lambda: not window(), 15)


if __name__ == "__main__":
    import statistics
    p = argparse.ArgumentParser()
    baseline = p.add_mutually_exclusive_group(required=True)
    baseline.add_argument("--old", type=Path, help="Extracted pre-BloodBridge portable ZIP")
    p.add_argument("--new", type=Path, default=ROOT / "dist")
    baseline.add_argument("--before", type=Path, help="Compare against an earlier BloodBridge portable build")
    p.add_argument("--chrome", type=Path)
    p.add_argument("--firefox", type=Path)
    p.add_argument("--gecko", type=Path)
    p.add_argument("--rounds", type=int, default=3)
    p.add_argument("--singles", type=int, default=16)
    p.add_argument("--waves", type=int, default=5)
    p.add_argument("--out", type=Path, required=True)
    opts = p.parse_args()
    browsers = [b for b in ("chrome", "firefox") if getattr(opts, b)]
    assert browsers and min(opts.rounds, opts.singles, opts.waves) > 0
    def digest(file):
        return hashlib.sha256(file.read_bytes()).hexdigest()
    builds = {"new": opts.new, "before": opts.before} if opts.before else {"new": opts.new, "old": opts.old}
    inputs = {label: {file: digest(folder / file) for file in ["BloodDM.exe"] +
        [b + "/worker.js" for b in browsers] + ([b + "/bloodbridge.js" for b in browsers] if label != "old" else [])}
        for label, folder in builds.items()}
    results = []
    variants = ["before", "bridge"] if opts.before else ["release", "legacy", "bridge"]
    for i in range(opts.rounds):
        for browser in browsers[::(-1 if i % 2 else 1)]:
            offset = i % len(variants)
            for variant in variants[offset:] + variants[:offset]:
                row = run(opts, browser, variant)
                results.append(dict(round=i+1, **row))
                opts.out.write_text(json.dumps(dict(inputs=inputs, runs=results), indent=2))
                print(i+1, browser, variant, row["version"], row["count"], "verified files",
                      {k: round(statistics.median(v), 2) for k, v in row["samples"].items()}, flush=True)
