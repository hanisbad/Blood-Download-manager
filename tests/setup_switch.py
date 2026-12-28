"""Verify a portable-to-installed switch. This only uses the private setup build."""
import subprocess
import winreg

from setup_screens import DEST, HERE, SETUP, find_page, registration
from windows import u, wait

BASE = r"Software\BloodDMSetupTests"
KEYS = {name:BASE + "\\" + vendor + r"\NativeMessagingHosts\org.blooddm.bridge"
        for name, vendor in (("chrome",r"Google\Chrome"),("firefox","Mozilla"))}
PORTABLE = DEST.with_name(DEST.name + "-portable")


def value(key):
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,key) as reg:
            return winreg.QueryValueEx(reg,"")[0]
    except FileNotFoundError:
        return None


def remove_app():
    if registration() == str(DEST):
        subprocess.run([DEST/"Uninstall.exe","/S"],cwd=HERE,check=True,timeout=25)
        wait(lambda: not DEST.exists() and registration() is None,10)


def run():
    assert SETUP.is_file() and not DEST.exists() and not PORTABLE.exists()
    assert registration() is None
    for key in KEYS.values():
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,key):
                raise RuntimeError("Test namespace already in use")
        except FileNotFoundError:
            pass
    PORTABLE.mkdir()
    paths = {name: PORTABLE/(name+"-host.json") for name in KEYS}
    try:
        for name, key in KEYS.items():
            paths[name].write_text("{}",encoding="utf-8")
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER,key) as k:
                winreg.SetValueEx(k,"",0,winreg.REG_SZ,str(paths[name]))
        subprocess.run([SETUP,"/S","/LANG=en","/BROWSER=both"],cwd=HERE,check=True,timeout=30)
        assert all(value(key) == str(paths[name]) for name,key in KEYS.items())
        remove_app()
        proc = subprocess.Popen([SETUP,"/LANG=en","/BROWSER=both"],cwd=HERE)
        try:
            layout, _ = wait(lambda:find_page(proc.pid,"Theme"))
            assert u.PostMessageW(u.GetDlgItem(layout,1),0xf5,0,0)
            page, _ = wait(lambda:find_page(proc.pid,"Google Chrome"))
            assert u.PostMessageW(u.GetDlgItem(page,1),0xf5,0,0)
            for name, answer in [("chrome",6), ("firefox",7)]:
                popup, _ = wait(lambda:find_page(proc.pid,name+"\r\nThis browser uses"),15)
                assert u.PostMessageW(u.GetDlgItem(popup,answer),0xf5,0,0)
            finish, _ = wait(lambda:find_page(proc.pid,"Open the browser extension guide"),15)
            assert u.PostMessageW(u.GetDlgItem(finish,1),0xf5,0,0)
            assert proc.wait(10) == 0
            assert value(KEYS["chrome"]) == str(DEST/"chrome-host.json")
            assert value(KEYS["firefox"]) == str(paths["firefox"])
            assert (DEST/"chrome/manifest.json").exists() and not (DEST/"firefox").exists()
        finally:
            if proc.poll() is None:
                proc.terminate()
                proc.wait(8)
        remove_app()
        assert all(value(key) == str(paths[name]) for name,key in KEYS.items())
        print("Portable switch passed. Silent preserved, Chrome Yes, Firefox No and uninstall restored both.")
    finally:
        remove_app()
        for name,key in KEYS.items():
            if value(key) == str(paths[name]):
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER,key,0,winreg.KEY_READ|winreg.KEY_SET_VALUE) as reg:
                    winreg.DeleteValue(reg,"")
                    empty = winreg.QueryInfoKey(reg)[:2] == (0,0)
                if empty:
                    winreg.DeleteKey(winreg.HKEY_CURRENT_USER,key)
            paths[name].unlink(missing_ok=True)
        PORTABLE.rmdir()


if __name__ == "__main__":
    run()
