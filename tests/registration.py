"""Test explicit Chrome registration without touching an existing registration."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import winreg

from windows import ROOT

KEY = r"Software\Google\Chrome\NativeMessagingHosts\org.blooddm.bridge"
ID = "macpeeljecjfhgmoalgpfckgnjemkdfb"
exe = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT / "dist" / "BloodDM.exe"


def registered():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY) as k:
            return winreg.QueryValueEx(k, "")[0]
    except FileNotFoundError:
        return None


if registered() is not None:
    raise SystemExit("Skipping to preserve an existing Chrome registration.")
with tempfile.TemporaryDirectory() as tmp:
    env = dict(os.environ, LOCALAPPDATA=tmp)
    host = Path(tmp) / "Blood Download Manager" / "chrome-host.json"
    try:
        for _ in range(2):
            subprocess.run([exe, "--connect-chrome"], env=env, timeout=10, check=True)
        assert registered() == str(host)
        manifest = json.loads(host.read_text())
        assert manifest["name"] == "org.blooddm.bridge"
        assert manifest["type"] == "stdio"
        assert Path(manifest["path"]) == exe
        assert manifest["allowed_origins"] == [f"chrome-extension://{ID}/"]
    finally:
        if registered() == str(host):
            subprocess.run([exe, "--disconnect-chrome"], env=env, timeout=10, check=True)
    assert registered() is None and not host.exists()
    print("Connect, reconnect, exact origin and disconnect passed.")
