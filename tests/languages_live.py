"""Test installed language, live switches, prompt, persistence and fallback in the native desktop."""
import json
from pathlib import Path
import shutil
import sys
import tempfile
import time
from transfers import BODY, Origin
from windows import ROOT, capture, choose, close, command, ctrl, enter, launch, text, u, wait


def read(file):
    return json.loads(file.read_text(encoding="utf-8"))


def run(source, shots):
    locale_dir = source.parent / "locales"
    if not locale_dir.is_dir():
        locale_dir = ROOT / "locales"
    languages = read(locale_dir / "languages.json")["available"]
    ids = [l["id"] for l in languages]
    catalogs = {code: read(locale_dir / (code + ".json")) for code in ids}
    def check(code):
        lang = catalogs[code]
        for control, expected in ((301, lang["interface"]["Add URL"]),
                                  (164, lang["interface"]["Help"]),
                                  (192, lang["destination"]["rememberUntilExit"]),
                                  (194, lang["destination"]["saveHere"])):
            if control in (192, 194) and not u.IsWindowVisible(ctrl(194)):
                continue
            assert text(control) == expected, (code,control,text(control),expected)

    with tempfile.TemporaryDirectory() as tmp, Origin() as server:
        root = Path(tmp)
        home = root / "profile"
        home.mkdir()
        exe = root / "BloodDM.exe"
        shutil.copy2(source, exe)
        default = root / "language.txt"
        pref = home / "language.txt"
        default.write_text("id", encoding="utf-8")
        proc = launch(exe, home)
        try:
            check("id")
            assert not pref.exists()
            enter(server.url + "/tiny/demo.txt")
            wait(lambda: u.IsWindowVisible(ctrl(194)))
            folder = text(190)
            for i, code in enumerate(ids):
                command(4000+i)
                wait(lambda: pref.exists() and pref.read_text() == code)
                wait(lambda: text(194) == catalogs[code]["destination"]["saveHere"])
                check(code)
                assert text(190)==folder and "demo.txt" in text(190)
                assert not server.requests
                if shots:
                    time.sleep(.1)
                    capture(shots / ("lang-" + code + ".png"), u.GetParent(ctrl(194)))
            choose(remember=True)
            dest = home / "Downloads" / "demo.txt"
            wait(lambda: dest.exists())
            assert dest.read_bytes() == BODY[:1027]
            if shots:
                for code in ("id", "de", "fr", "ja", "ru", "ar"):
                    command(4000+ids.index(code))
                    wait(lambda: pref.exists() and pref.read_text() == code)
                    time.sleep(.11)
                    capture(shots / ("toolbar-" + code + ".png"))
        finally:
            close(proc)
        assert read(home/"queue.json")["jobs"][0]["state"] == "Finished"
        proc = launch(exe, home)
        try:
            check(ids[-1])
            enter(server.url + "/tiny/next.txt")
            wait(lambda: u.IsWindowVisible(ctrl(194)))
            assert u.SendMessageW(ctrl(192),0xf0,0,0)==0
            choose()
            wait(lambda: (home / "Downloads" / "next.txt").exists())
        finally:
            close(proc)
        pref.write_text("unknown", encoding="utf-8")
        default.write_text("unknown", encoding="utf-8")
        proc = launch(exe, home)
        try:
            check("en")
        finally:
            close(proc)
        print("Passed", len(ids), "live locales, setup default, language restart, English fallback and folder session expiry.")


if __name__ == "__main__":
    run(Path(sys.argv[1]).resolve(), Path(sys.argv[2]) if len(sys.argv)>2 else None)
