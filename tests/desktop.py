"""Exercise live controls, saved preferences, queue recovery and file contents."""
import argparse
import ctypes as c
from ctypes import wintypes as wt
import json
from pathlib import Path
import tempfile
import time

from transfers import BODY, Origin
from windows import ROOT, capture, choose, click, close, ctrl, action, command, enter, set_text, launch_folio as launch, row, text, u, wait, window


def rows():
    return u.SendMessageW(ctrl(121), 0x18B, 0, 0)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("exe", type=Path, nargs="?", default=ROOT / "dist" / "BloodDM.exe")
    parser.add_argument("--screens", type=Path)
    args = parser.parse_args()
    exe = args.exe.resolve()

    def snapshot(name, hwnd=None):
        if args.screens:
            args.screens.mkdir(parents=True, exist_ok=True)
            time.sleep(.08)
            capture(args.screens / f"{name}.png", hwnd)

    with Origin() as server, tempfile.TemporaryDirectory() as tmp:
        home = Path(tmp)
        downloads = home / "Downloads"
        ledger = home / "queue.json"
        proc = launch(exe, home)
        try:
            snapshot("empty")
            # Check a draggable caption and all four edges of a borderless frame.
            r = wt.RECT()
            u.GetWindowRect(window(), c.byref(r))
            for x, y, expected in [(r.right-260, r.top+20, 2), (r.left+1,r.top+100,10),
                                   (r.right-1,r.top+100,11), (r.left+255,r.top+1,12),
                                   (r.left+255,r.bottom-1,15)]:
                assert u.SendMessageW(window(),0x84,0,((y&65535)<<16)|(x&65535)) == expected
            click(166)
            wait(lambda: u.IsZoomed(window()))
            click(166)
            wait(lambda: not u.IsZoomed(window()))
            click(165)
            wait(lambda: u.IsIconic(window()))
            u.ShowWindow(window(), 9)
            wait(lambda: not u.IsIconic(window()))
            set_text(103, server.url + "/tiny/sample.pdf")
            assert text(103).endswith("/sample.pdf")
            snapshot("inline-link")
            u.PostMessageW(ctrl(103), 0x100, 27, 0)
            wait(lambda:not text(103))
            assert rows() == 0
            enter(server.url + "/range/Field%20guide.pdf")
            wait(lambda: u.IsWindowVisible(ctrl(194)))
            snapshot("folder", u.GetParent(ctrl(194)))
            assert not server.requests
            choose(remember=True)
            wait(lambda: "Finished" in row())
            assert (downloads / "Field guide.pdf").read_bytes() == BODY
            wait(lambda: "Average" in text(124) and "/s" in row())
            first_average = row().split("\t")[4]
            enter(server.url + "/range/Field%20guide.pdf", False)
            wait(lambda: text(125) == "2 finished")
            assert (downloads / "Field guide (1).pdf").read_bytes() == BODY
            enter(server.url + "/slow/Family%20photos.zip")
            wait(lambda: "active parts" in text(124) and "MB of" in text(124))
            wait(lambda: "Family photos.zip" in row() and "%" in row())
            print("Live", row(), text(124), text(128))
            assert len(text(128).split(",")) == 8
            snapshot("downloading")
            action()
            wait(lambda: "Paused" in row())
            assert not (downloads / "Family photos.zip").exists()
            snapshot("paused")
            action(4)
            time.sleep(.13)
            assert "Paused" in row(), "Clicking below the list must not activate the last row"
            click(118)
            wait(lambda: rows() == 1)
            assert "Paused" in row() and text(108) == "Paused"
            click(112)
            wait(lambda: rows() == 2)
            assert "Finished" in row() and text(108) == "Finished"
            click(110)
            wait(lambda: rows() == 3)
            set_text(130, "FAMILY photos")
            wait(lambda: rows() == 1 and "Family" in row())
            set_text(130, "does not exist")
            wait(lambda: rows() == 0)
            set_text(130, "")
            wait(lambda: rows() == 3)
            command(136)
            wait(lambda: json.loads(ledger.read_text()).get("motion_chosen"))
            if json.loads(ledger.read_text()).get("waves"):
                command(136)
            wait(lambda: json.loads(ledger.read_text()).get("waves") is False)
            command(135)
            wait(lambda: not u.IsWindowVisible(ctrl(127)))
            saved = json.loads(ledger.read_text())
            partial = saved["jobs"][-1]
            assert 0 < partial["done"] < len(BODY), partial
            marker = downloads / (".blooddm-" + str(partial["id"]) + ".part.json")
            offsets = json.loads(marker.read_text())["written"]
            assert sum(offsets) == partial["done"]
            close(proc)
            proc = launch(exe, home)
            wait(lambda: "Paused" in row())
            assert not u.IsWindowVisible(ctrl(127)) and not json.loads(ledger.read_text())["waves"]
            command(135)
            command(136)
            wait(lambda: u.IsWindowVisible(ctrl(127)) and json.loads(ledger.read_text()).get("waves") is True)
            assert row(2).split("\t")[4] == first_average and "/s" in first_average
            # Resume a partially written 32-part file with a different cap.
            u.PostMessageW(window(), 0x111, 156, 0)
            wait(lambda: json.loads(ledger.read_text())["limit"] == 16)
            server.requests.clear()
            action()
            wait(lambda: "16 active parts" in text(124))
            wait(lambda: text(125) == "3 finished", 20)
            assert (downloads / partial["name"]).read_bytes() == BODY
            assert not marker.exists()
            requested = sum(int(r.split("-")[1]) - int(r.split("=")[1].split("-")[0]) + 1
                            for _, r, tag in server.requests if tag)
            assert requested + sum(offsets) == len(BODY), (requested, sum(offsets))
            print("Exactly",sum(offsets),"bytes reused across process restart")
            u.PostMessageW(window(), 0x111, 172, 0)
            wait(lambda: json.loads(ledger.read_text())["limit"] == 32)
            enter(server.url + "/slow/Trip.mp4")
            choose(remember=True)
            wait(lambda: "MB of" in text(124))
            enter(server.url + "/slow/Itinerary.txt")
            wait(lambda: all("Downloading" in row(i) and "%" in row(i) for i in (0, 1)))
            if args.screens:
                time.sleep(.55)
            snapshot("queue")
            click(120)
            wait(lambda: rows() == 2 and text(108) == "Active")
            click(110)
            wait(lambda: rows() == 5)
            click(113)
            wait(lambda: text(125) == "2 paused")
            server.version += 1
            server.requests.clear()
            command(113)
            wait(lambda: text(125) == "5 finished", 20)
            assert (downloads / "Trip.mp4").read_bytes() == BODY
            assert (downloads / "Itinerary.txt").read_bytes() == BODY
            assert any(p.endswith("/Trip.mp4") and h.startswith("bytes=0-") and tag == '"tag-2"'
                       for p,h,tag in server.requests)
            command(114)
            wait(lambda: rows() == 0)
            assert len(list(downloads.glob("*"))) == 5
            enter(server.url + "/missing/absent.pdf")
            wait(lambda: "Failed" in row())
            wait(lambda: "not found" in text(124))
            snapshot("failure")
            assert not (downloads / "absent.pdf").exists()
            u.PostMessageW(window(), 0x111, 144, 0)
            wait(lambda: json.loads(ledger.read_text())["limit"] == 4)
            close(proc)
            proc = launch(exe, home)
            enter(server.url + "/slow/Close%20while%20active.bin")
            choose(remember=True)
            wait(lambda: "4 active parts" in text(124))
            wait(lambda: "MB of" in text(124))
            click(167)
            assert proc.wait(17) == 0
            assert json.loads(ledger.read_text())["jobs"][-1]["state"] == "Paused"
            print("Desktop queue, filtering, controls, saved cap, error, pause on exit and stale validator checks passed.")
        finally:
            if proc.poll() is None:
                close(proc)


if __name__ == "__main__":
    main()
