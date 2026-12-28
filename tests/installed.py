"""Check the installed executable in the isolated NSIS test directory, including an upgrade."""
import json
from pathlib import Path
import subprocess
import tempfile

from host import send
from limits import select_option
from setup_screens import DEST, HERE, SETUP, registration
from setup_switch import KEYS, remove_app, value
from transfers import BODY, Origin
from windows import choose, click, close, command, ctrl, enter, launch, text, u, wait, window

EXE = DEST / "BloodDM.exe"


def install(language, layout=None, theme=None):
    args = [SETUP, "/S", "/LANG=" + language, "/BROWSER=both"]
    if layout:
        args.append("/LAYOUT=" + layout)
    if theme:
        args.append("/THEME=" + theme)
    subprocess.run(args,
                   cwd=HERE, timeout=30, check=True)
    assert registration() == str(DEST)
    assert (DEST / "language.txt").read_text() == language
    for name, key in KEYS.items():
        manifest = Path(value(key))
        assert manifest == DEST / (name + "-host.json")
        assert json.loads(manifest.read_text(encoding="utf-8"))["path"] == str(EXE)


def main():
    assert SETUP.is_file() and not DEST.exists() and not window()
    assert registration() is None and not any(map(value, KEYS.values()))
    with tempfile.TemporaryDirectory(prefix="bdm-installed-") as temp, Origin() as server:
        profile = Path(temp)
        dest = profile / "Unduhan 日本語"
        dest.mkdir()
        try:
            install("id", "modern")
            first_stamp = (DEST/"layout.txt").read_text()
            assert first_stamp.startswith("modern|")
            lang = json.loads((DEST / "locales/id.json").read_text(encoding="utf-8"))
            proc = launch(EXE, profile, onboard=False)
            try:
                wait(lambda: u.IsWindowVisible(ctrl(103)))
                assert text(104) == lang["common"]["download"]
                assert text(160) == "Blood"
                assert not u.IsWindowVisible(ctrl(301))
                original = window()
                click(165)
                wait(lambda: u.IsIconic(original))
                message = dict(op="download", url=server.url + "/tiny/buku.pdf",
                               name="buku.pdf", size=1027)
                assert send(EXE, profile, message)
                wait(lambda: not u.IsIconic(original) and u.IsWindowVisible(ctrl(194)))
                assert window() == original and not list(dest.iterdir())
                assert text(192) == lang["destination"]["rememberUntilExit"]
                choose(dest, remember=True)
                wait(lambda: (dest / "buku.pdf").is_file())
                assert (dest / "buku.pdf").read_bytes() == BODY[:1027]
                assert text(163) == lang["interface"]["View"]
                select_option(163, 7)  # Classic layout in the Modern View menu.
                wait(lambda: u.IsWindowVisible(ctrl(301)))
                assert text(301) == lang["interface"]["Add URL"]
                command(4000)
                wait(lambda: text(301) == "Add URL")
                wait(lambda: (profile / "language.txt").read_text() == "en")
            finally:
                close(proc)
            # View must override the original installer selection after relaunch.
            proc = launch(EXE, profile, onboard=False)
            try:
                wait(lambda: u.IsWindowVisible(ctrl(301)))
                assert not u.IsWindowVisible(ctrl(103))
            finally:
                close(proc)
            install("de")
            assert (DEST/"layout.txt").read_text() == first_stamp
            proc = launch(EXE, profile, onboard=False)
            try:
                wait(lambda: u.IsWindowVisible(ctrl(301)))
                assert text(301) == "Add URL"
                assert not u.IsWindowVisible(ctrl(203))
                assert json.loads((profile / "queue.json").read_text(encoding="utf-8"))["neutral"] is False
                enter(server.url + "/tiny/second.pdf")
                wait(lambda: u.IsWindowVisible(ctrl(194)))
                assert u.SendMessageW(ctrl(192), 0xf0, 0, 0) == 0
                assert not (dest / "second.pdf").exists()
                choose(dest)
                wait(lambda: (dest / "second.pdf").is_file())
            finally:
                close(proc)
            for style, widget in (("modern",103), ("classic",301)):
                install("de",style, "blood" if style=="modern" else "neutral")
                neutral = style == "classic"
                def check_mark(cat):
                    source = DEST / ("cat.ico" if cat else "red.ico")
                    return (DEST / "BloodDM.ico").read_bytes() == source.read_bytes()
                assert check_mark(neutral)
                stamp = (DEST/"layout.txt").read_text()
                assert stamp.startswith(style+"|") and stamp != first_stamp
                proc = launch(EXE, profile, onboard=False)
                try:
                    wait(lambda: u.IsWindowVisible(ctrl(widget)))
                    assert not u.IsWindowVisible(ctrl(203))
                    assert (text(104) if style == "modern" else text(301)) == (
                        "Download" if style == "modern" else "Add URL")
                    assert text(160) == ("Downloads" if neutral else "Blood")
                    before = u.SendMessageW(window(),0x7F,1,0)
                    assert before
                    if style == "classic":
                        select_option(163,6)  # Modern layout in Classic View
                        wait(lambda: u.IsWindowVisible(ctrl(103)))
                        select_option(163,7)
                        wait(lambda: u.IsWindowVisible(ctrl(301)))
                    click(161)
                    wait(lambda: u.IsWindowVisible(ctrl(220)))
                    click(220)
                    wait(lambda: check_mark(not neutral))
                    after = u.SendMessageW(window(),0x7F,1,0)
                    assert after and before != after
                    click(210)
                    wait(lambda: u.IsWindowVisible(ctrl(widget)))
                finally:
                    close(proc)
                install("en")
                proc = launch(EXE,profile,onboard=False)
                try:
                    wait(lambda: u.IsWindowVisible(ctrl(widget)))
                    assert text(160) == ("Blood" if neutral else "Downloads")
                    assert check_mark(not neutral)
                finally:
                    close(proc)
        finally:
            remove_app()
        assert not any(map(value, KEYS.values()))
        jobs = json.loads((profile / "queue.json").read_text(encoding="utf-8"))["jobs"]
        assert len(jobs) == 2 and all(job["state"] == "Finished" for job in jobs)
        for name in ("buku.pdf", "second.pdf"):
            assert (dest / name).read_bytes() == BODY[:1027]
        print("PASS installed Indonesian blood default, minimized handoff, Unicode folder, language override,")
        print("     both layouts, View override, silent upgrades, fresh prompt and two files preserved after uninstall.")


if __name__ == "__main__":
    main()
