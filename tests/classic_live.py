"""The populated desktop uses history fixtures plus a real loopback download."""
import json
from pathlib import Path
import sys
import tempfile
import time

from layout import size_to
from limits import select_option
from transfers import BODY, Origin
from windows import capture, choose, click, close, command, ctrl, enter, launch, row, text, u, wait, window


def run(exe, out):
    entries = [
        ("big-buck-bunny-1080p.mp4",180), ("project-report-2026.pdf",4), ("holiday-photos.zip",64),
        ("podcast-episode-42.mp3",38), ("rust-1.99.1-x86_64-pc.exe",92), ("open-data-2026.csv",12)
    ]
    def visible(id):
        return u.IsWindowVisible(ctrl(id))
    def save(name):
        if out:
            time.sleep(.07)
            capture(out / (name + ".png"))
    for neutral in (False,True):
        with tempfile.TemporaryDirectory(prefix="blood-classic-") as temp, Origin() as server:
            home = Path(temp)
            dest = home / "Downloads"
            dest.mkdir()
            jobs = [dict(id=i+1,name=name,url="",state="Finished",folder=str(dest),
                         done=size*1048576,total=size*1048576) for i,(name,size) in enumerate(entries)]
            (home/"queue.json").write_text(json.dumps(dict(folder=str(dest),chosen=True,classic=True,
                                                     neutral=neutral,courier=True,jobs=jobs,limit=8)))
            proc = launch(exe,home)
            try:
                wait(lambda:visible(301) and visible(375) and "6 downloads" in text(125))
                assert all(visible(i) for i in (168,170,162,163,164,301,302,330,331))
                assert all("Finished" in row(i) for i in range(6))
                browser_index = 1 if neutral else 0
                browser_name = "Firefox" if neutral else "Chrome"
                click(161)
                wait(lambda:visible(213))
                click(213)
                wait(lambda:"Chrome / Firefox" in text(220))
                select_option(220,browser_index)
                wait(lambda:visible(382) and browser_name in text(380))
                click(382)  # Only the test host registration suites may connect a browser.
                wait(lambda:visible(301) and not visible(382))
                command(135)
                wait(lambda:not visible(375))
                command(135)
                wait(lambda:visible(375))
                click(302)
                wait(lambda:visible(336) and visible(335))
                click(334)
                wait(lambda:visible(301))
                enter(server.url+"/slow/ubuntu-26.04-desktop-amd64.iso")
                wait(lambda:visible(194))
                assert not server.requests and "ubuntu-" in text(190)
                choose()
                wait(lambda: "Downloading" in row() and "MB/sec" in row() and int(row().split("\t")[5]) > 48)
                value = u.GetWindowLongW(ctrl(375),-21)
                assert (100000 < value < 101001) if neutral else (value == 1)
                variant = "neutral" if neutral else "blood"
                save("classic-"+variant+"-idm")
                u.SendMessageW(ctrl(121),0x186,0,0)
                command(121)
                wait(lambda:u.IsWindowEnabled(ctrl(305)))
                click(305)
                wait(lambda:"Paused" in row())
                assert not (dest/"ubuntu-26.04-desktop-amd64.iso").exists()
                size_to(630,360)
                click(315)
                wait(lambda: visible(332))
                assert "ubuntu-26.04" in text(332)
                click(315)
                wait(lambda:not visible(332))
                save("classic-"+variant+"-narrow")
                click(304)
                wait(lambda: "Finished" in row(),18)
                assert (dest/"ubuntu-26.04-desktop-amd64.iso").read_bytes()==BODY
                assert not list(dest.glob("*.part*"))
                if neutral:
                    assert u.GetWindowLongW(ctrl(375),-21)==300000
                assert window()
                print("PASS",variant,"Add URL, torrent panel, folder, mascot, live speed, stop, narrow preview, resume, exact bytes.")
            finally:
                close(proc)


if __name__ == "__main__":
    run(Path(sys.argv[1]).resolve(),Path(sys.argv[2]) if len(sys.argv)>2 else None)
