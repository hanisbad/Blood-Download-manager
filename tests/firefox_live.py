"""Live Firefox install, native messaging and controlled browser download tests.
Run with Python, Selenium, geckodriver and Firefox. Never replace a registered host.
"""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import winreg
import zipfile

from selenium import webdriver
from selenium.webdriver.firefox.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from transfers import BODY, File, Origin
from windows import ROOT, u, window, ctrl, wait, choose, click
from video_fixture import make_video, serve_video

KEY = r"Software\Mozilla\NativeMessagingHosts\org.blooddm.bridge"
ID = "blooddm@example.invalid"
GUID = "473f1808-c1be-4caf-8f0c-f272b355fbae"


class Downloads(File):
    def do_GET(self):
        if serve_video(self):
            return
        if self.path == "/page":
            html = b"""<!doctype html><title>Files</title>
            <a download id="first" href="/bench/Guide.zip">Download</a>
            <a download id="off" href="/bench/browser.mp4">Video off</a>
            <a download id="on" href="/bench/Movie.mp4">Video on</a>
            <a download id="excluded" href="/bench/ignored.pdf">Excluded</a>
            <a download id="fallback" href="/bench/private.bin">Browser only</a>"""
            if self.server.video:
                html += b'<p><video id="manual" muted preload="auto" src="/manual.webm"></video></p>'
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(html)))
            self.end_headers()
            self.wfile.write(html)
            return
        if self.path.startswith("/bench/"):
            if "BloodDM" in self.headers.get("User-Agent","") and self.path.endswith("/private.bin"):
                self.send_error(403)
                return
            return super().do_GET()
        self.send_error(404)

    def end_headers(self):
        if self.path.startswith("/bench/"):
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Disposition", "attachment")
        super().end_headers()


def run(settings, home, srv):
    assert not window()
    exe = home / "BloodDM.exe"
    shutil.copy2(settings.exe, exe)
    folder = home / "firefox"
    shutil.copytree(settings.extension, folder)
    downloads = home / "browser-files"
    downloads.mkdir()
    (home / "queue.json").write_text(json.dumps(dict(chosen=True, neutral=True, classic=True,
                                                       folder=str(home / "Downloads"))))
    (home / "Downloads").mkdir()
    env = dict(os.environ, BLOOD_DM_HOME=str(home), LOCALAPPDATA=str(home))
    options = webdriver.FirefoxOptions()
    options.binary_location = str(settings.firefox.resolve())
    options.add_argument("-headless")
    for pref, value in {
        "browser.download.folderList":2, "browser.download.dir":str(downloads),
        "browser.download.useDownloadDir":True, "browser.download.alwaysOpenPanel":False,
        "browser.helperApps.neverAsk.saveToDisk":"application/octet-stream",
        "extensions.webextensions.uuids":json.dumps({ID:GUID}), "devtools.aboutdebugging.showSystemAddons":False,
        "browser.shell.checkDefaultBrowser":False, "browser.aboutwelcome.enabled":False,
        "browser.startup.page":0, "browser.tabs.warnOnClose":False,
    }.items():
        options.set_preference(pref, value)
    driver = Service(executable_path=str(settings.geckodriver.resolve()), env=env,
                     service_args=["--allow-system-access"])  # about:debugging, temporary profile only
    def register(arg):
        subprocess.run([exe,arg],env=env,cwd=home,timeout=10,check=True)
    def existing():
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY) as k:
                return winreg.QueryValueEx(k, "")[0]
        except FileNotFoundError:
            return None
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY):
            raise RuntimeError("Will not overwrite existing Firefox host")
    except FileNotFoundError:
        pass
    try:
        register("--connect-firefox")
        host = home / "Blood Download Manager" / "firefox-host.json"
        assert existing() == str(host)
        manifest = json.loads(host.read_text())
        assert manifest["allowed_extensions"] == [ID] and manifest["path"] == str(exe)
        register("--connect-firefox")
        with webdriver.Firefox(options=options, service=driver) as browser:
            print("Firefox",browser.capabilities["browserVersion"],flush=True)
            browser.set_window_size(1060,685)
            find = lambda sel: browser.find_element(By.CSS_SELECTOR,sel)
            browser.get("about:debugging#/runtime/this-firefox")
            WebDriverWait(browser,12).until(lambda d: "Load Temporary Add-on" in find("body").text)
            time.sleep(.45)
            browser.save_screenshot(str(settings.out / "firefox-install.png"))
            with zipfile.ZipFile(home / "addon.xpi","w") as archive:
                for item in folder.iterdir():
                    if item.is_file():
                        archive.write(item, item.name)
            extension = browser.install_web_extension(str(home / "addon.xpi"), permanent=False)
            assert extension.id == ID
            time.sleep(.7)
            popup_url = "moz-extension://" + GUID + "/popup.html"
            browser.get(popup_url)
            WebDriverWait(browser,12).until(lambda d: find("#link").get_attribute("data-state") in ("connected","offline"))
            print("Native messaging",find("#link").text,flush=True)
            assert find("#link").get_attribute("data-state") == "connected"
            copies = json.loads((ROOT/"locales"/"browser.json").read_text(encoding="utf-8"))
            for code in ["id", "ar", "en"]:
                (home/"language.txt").write_text(code,encoding="utf-8")
                browser.refresh()
                WebDriverWait(browser,10).until(lambda d: find("#link").get_attribute("data-state") == "connected")
                assert find("html").get_attribute("lang") == code
                assert find("#videoTitle").text == copies[code]["video"]
                assert find("#link").text == copies[code]["connected"]
            print("Firefox popup language changes verified",flush=True)
            assert find("#enabled").is_selected() and not find("#videoEnabled").is_selected()
            find("body").screenshot(str(settings.out / "firefox-popup.png"))
            popup = browser.current_window_handle
            browser.switch_to.new_window("tab")
            browser.get(srv.url+"/page")
            page = browser.current_window_handle
            def video_menu(enabled):
                browser.switch_to.window(page)
                clip = find("#manual")
                WebDriverWait(browser,10).until(lambda d: int(clip.get_property("readyState")) >= 2)
                webdriver.ActionChains(browser).context_click(clip).perform()
                with browser.context(browser.CONTEXT_CHROME):
                    popup_menu = find("#contentAreaContextMenu")
                    WebDriverWait(browser,6).until(lambda d: popup_menu.get_property("state") == "open")
                    time.sleep(.25)
                    items = popup_menu.find_elements(By.CSS_SELECTOR, '[label="Download video with Blood"]')
                    shown = [i for i in items if not i.get_property("hidden") and i.is_displayed()]
                    assert len(shown) == int(enabled), (enabled, len(items), len(shown))
                    if enabled:
                        shown[0].click()
                        target = home/"Downloads"/"manual.webm"
                        wait(lambda: target.is_file(),10)
                        assert target.read_bytes() == srv.video
                    # GeckoDriver can leave a headless XUL menu open after the command fires.
                    if popup_menu.get_property("state") == "open":
                        webdriver.ActionChains(browser).send_keys(webdriver.Keys.ESCAPE).perform()
                    WebDriverWait(browser,5).until(lambda d: popup_menu.get_property("state") == "closed")
                print("Verified native video menu", "on and exact WebM bytes" if enabled else "off",flush=True)
            def request(id, name, desktop, first=False):
                browser.switch_to.window(page)
                find("#"+id).click()
                target = (home/"Downloads" if desktop else downloads) / name
                if first:
                    wait(lambda: window() and u.IsWindowVisible(ctrl(194)), 12)
                    assert not target.exists()
                    choose(remember=True)
                wait(lambda: target.exists() and target.stat().st_size == len(BODY),20)
                assert target.read_bytes() == BODY
                if desktop:
                    wait(lambda: not u.IsWindowVisible(ctrl(194)))
                other = (downloads if desktop else home/"Downloads") / name
                wait(lambda: not other.exists(),6)
                print("Verified",id,name,target.stat().st_size,"bytes",flush=True)
            try:
                request("first","Guide.zip",True,True)
                first_window = window()
                request("off","browser.mp4",False)
                if srv.video:
                    video_menu(False)
                browser.switch_to.window(popup)
                find("#videoEnabled").click()
                WebDriverWait(browser,6).until(lambda d: find("#videoEnabled").is_enabled())
                browser.refresh()
                WebDriverWait(browser,6).until(lambda d: find("#videoEnabled").is_selected())
                find("#exceptions summary").click()
                find("#extensions").send_keys("pdf")
                find("#saveExceptions").click()
                WebDriverWait(browser,6).until(lambda d: "saved" in find("#exceptionStatus").text)
                click(165)
                wait(lambda: u.IsIconic(first_window))
                request("on","Movie.mp4",True)
                assert window() == first_window and not u.IsIconic(first_window)
                request("excluded","ignored.pdf",False)
                request("fallback","private.bin",False)
                if srv.video:
                    video_menu(True)
                assert len(json.loads((home/"queue.json").read_text())["jobs"])==2+bool(srv.video)
            except BaseException:
                browser.switch_to.window(popup)
                print("Handoff state",find("body").text, [p.name for p in downloads.iterdir()],
                      [p.name for p in (home/"Downloads").iterdir()], flush=True)
                print(browser.execute_async_script("const cb=arguments[arguments.length-1]; browser.downloads.search({}).then(a=>cb(a.map(d=>[d.state,d.paused,d.error,d.bytesReceived])));"))
                raise
            browser.uninstall_web_extension(extension)
        # Installer-created registrations are recognized without replacing or removing them.
        alternate = home / "firefox-host.json"
        alternate.write_text(json.dumps(manifest), encoding="utf-8")
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY, 0, winreg.KEY_SET_VALUE) as key:
            assert existing() == str(host)
            winreg.SetValueEx(key,"",0,winreg.REG_SZ,str(alternate))
            try:
                register("--connect-firefox")
                assert existing() == str(alternate)
                foreign = dict(manifest, allowed_extensions=["another@example.invalid"], description=ID)
                alternate.write_text(json.dumps(foreign),encoding="utf-8")
                for verb in ("--connect-firefox","--disconnect-firefox"):
                    assert subprocess.run([exe,verb],env=env,cwd=home,timeout=10).returncode == 1
                    assert existing() == str(alternate)
            finally:
                if existing() == str(alternate):
                    winreg.SetValueEx(key,"",0,winreg.REG_SZ,str(host))
            winreg.SetValueEx(key,"Other",0,winreg.REG_SZ,"untouched")
        register("--disconnect-firefox")
        assert existing() is None
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY, 0, winreg.KEY_READ | winreg.KEY_SET_VALUE) as key:
            assert winreg.QueryValueEx(key,"Other")[0] == "untouched"
            winreg.DeleteValue(key,"Other")
            assert winreg.QueryInfoKey(key)[:2] == (0,0)
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, KEY)
        register("--connect-firefox")
        print("Verified installer host, foreign manifest rejection and unrelated registry values.",flush=True)
    finally:
        if window():
            u.PostMessageW(window(),16,0,0)
            wait(lambda: not window(),18)
        if existing() == str(home / "Blood Download Manager" / "firefox-host.json"):
            register("--disconnect-firefox")
            assert existing() is None


if __name__ == "__main__":
    p=argparse.ArgumentParser()
    p.add_argument("exe",type=Path)
    p.add_argument("firefox",type=Path)
    p.add_argument("geckodriver",type=Path)
    p.add_argument("--extension",type=Path,default=ROOT/"firefox")
    p.add_argument("--out",type=Path,default=ROOT/"docs")
    p.add_argument("--video-menu",action="store_true",help="Use ffmpeg to test the native video context menu")
    args=p.parse_args()
    with tempfile.TemporaryDirectory(prefix="blood-firefox-") as tmp, Origin() as server:
        server.video=make_video() if args.video_menu else None
        server.RequestHandlerClass=Downloads
        run(args,Path(tmp),server)
    print("Temporary Firefox profile, host registration and test downloads removed.")
