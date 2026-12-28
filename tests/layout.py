"""Exercise the real dense queue at normal and minimum sizes. Pillow for captures."""
import argparse
import ctypes as c
from ctypes import wintypes as wt
from pathlib import Path
import shutil
import subprocess
import tempfile
import time

from transfers import BODY, Origin
from windows import (ROOT, action, capture, choose, click, close, command, ctrl, enter,
                     launch_folio as launch, row, set_text, text, u, wait, window)


def bounds(hwnd):
    box = wt.RECT()
    assert u.GetWindowRect(hwnd, c.byref(box))
    return box.right - box.left, box.bottom - box.top


def size_to(width, height):
    dpi = u.GetDpiForWindow(window())
    px = ((width * dpi + 48) // 96, (height * dpi + 48) // 96)
    assert u.SetWindowPos(window(), 0, 0, 0, *px, 0x16)
    wait(lambda: bounds(window()) == px)
    return px


def names():
    return [row(i).split("\t")[0] for i in range(u.SendMessageW(ctrl(121), 0x18b, 0, 0))]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("exe", type=Path, nargs="?", default=ROOT / "dist" / "BloodDM.exe")
    parser.add_argument("--screens", type=Path)
    parser.add_argument("--movie", action="store_true", help="Save a native window recording using FFmpeg")
    args = parser.parse_args()
    if args.screens:
        args.screens.mkdir(exist_ok=True, parents=True)
    if args.movie and not (args.screens and shutil.which("ffmpeg")):
        parser.error("--movie needs --screens and ffmpeg")

    def snapshot(name):
        if args.screens:
            time.sleep(.065)
            capture(args.screens / (name + ".png"), u.GetParent(ctrl(194)) if name == "narrow-folder" else None)

    with tempfile.TemporaryDirectory() as tmp, Origin() as server:
        root = Path(tmp)
        downloads = root / "Downloads"
        proc = launch(args.exe.resolve(), root)
        try:
            px = size_to(630, 360)
            wait(lambda: not u.IsWindowVisible(ctrl(183)))
            # Only user-approved files should start. Exercise the keyboard path.
            enter(server.url + "/tiny/Checklist.txt")
            wait(lambda: u.IsWindowVisible(ctrl(194)))
            snapshot("narrow-folder")
            u.PostMessageW(ctrl(190), 0x100, 27, 0)
            wait(lambda: not u.IsWindowVisible(ctrl(194)))
            assert not server.requests
            items = ["Checklist.txt", "Seaside.jpg", "Conference.mp4", "Notes.zip",
                     "Agenda.pdf", "Soundtrack.mp3", "Slides.pdf", "Family%20photos.zip"]
            for i, name in enumerate(items):
                enter(f"{server.url}/{'tiny' if i % 3 == 0 else 'range'}/{name}")
                if not i:
                    choose(remember=True)
                wait(lambda: text(125) == f"{i+1} finished")
                assert (downloads / name.replace("%20", " ")).read_bytes() == (BODY[:1027] if i % 3 == 0 else BODY)
            initial = names()
            click(180)
            wait(lambda: names() == sorted(initial, key=str.lower))
            click(180)
            wait(lambda: names() == sorted(initial, key=str.lower, reverse=True))
            click(180)
            wait(lambda: names() == initial)
            click(181)
            wait(lambda: row().split("\t")[1] == "1 KB" and row(7).split("\t")[1] == "25.1 MB")
            click(181)
            wait(lambda: row().split("\t")[1] == "25.1 MB" and row(7).split("\t")[1] == "1 KB")
            click(181)
            wait(lambda: names() == initial)
            set_text(130, "AGENDA")
            wait(lambda: names() == ["Agenda.pdf"])
            set_text(130, "not here")
            wait(lambda: not names())
            snapshot("search-empty")
            set_text(130, "")
            wait(lambda: len(names()) == len(items))
            enter(server.url + "/slow/Workshop.mp4")
            wait(lambda: "MB of" in text(124))
            # The narrow window must leave room for three files and keep
            # Settings and the queue completely above the liquid strip.
            list_height = bounds(ctrl(121))[1]
            row_height = u.SendMessageW(ctrl(121), 0x1a1, 0, 0)
            assert list_height >= 3 * row_height, (list_height, row_height)
            waves = wt.RECT()
            u.GetWindowRect(ctrl(126), c.byref(waves))
            for button in (161, 121, 128):
                item = wt.RECT()
                u.GetWindowRect(ctrl(button), c.byref(item))
                assert item.bottom <= waves.top
            snapshot("narrow")
            action()
            wait(lambda: "Paused" in row())
            click(182)
            wait(lambda: "Paused" in row(8))
            click(182)
            wait(lambda: "Paused" in row())
            click(182)
            wait(lambda: names()[0] == "Workshop.mp4")
            print("Narrow", px, "search, three sort cycles and narrow row action passed.")
            size_to(824, 556)
            wait(lambda: u.IsWindowVisible(ctrl(183)))
            snapshot("dense-paused")
            enter(server.url + "/slow/Summer%20trip.mp4")
            wait(lambda: "MB of" in text(124))
            if args.movie:
                start = time.perf_counter()
                for i in range(38):
                    time.sleep(max(0, start + i / 16 - time.perf_counter()))
                    capture(root / f"frame{i:02d}.png")
                    if i == 9 and args.screens:
                        shutil.copyfile(root / f"frame{i:02d}.png", args.screens / "dense.png")
                    if i == 14:
                        action()
                        wait(lambda: "Paused" in row())
                    if i == 20:
                        action()
                subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-framerate", "16",
                                "-i", str(root / "frame%02d.png"), "-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2",
                                "-pix_fmt", "yuv420p", "-c:v", "libx264", "-crf", "17",
                                "-movflags", "+faststart", str(args.screens / "progress.mp4")], check=True)
            else:
                time.sleep(.48)
                snapshot("dense")
            wait(lambda: "Finished" in row(), 10)
            assert (downloads / "Summer trip.mp4").read_bytes() == BODY
            click(118)
            wait(lambda: names() == ["Workshop.mp4"])
            action()
            wait(lambda: text(125) == "10 finished", 12)
            assert (downloads / "Workshop.mp4").read_bytes() == BODY
            snapshot("dense-finished")
            print("Full size", bounds(window()), "ten files and all byte checks passed.")
        finally:
            if proc.poll() is None:
                close(proc)


if __name__ == "__main__":
    main()
