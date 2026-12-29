"""Exercise the Files view through a real native list, search box and menu."""
import json
from pathlib import Path
import sys
import tempfile
import time

from desktop import rows
from limits import select_option
from windows import ROOT, capture, click, close, ctrl, launch_folio as launch, row, set_text, text, u, wait, window


def main(exe, screens):
    def visible(i):
        return bool(u.IsWindowVisible(ctrl(i)))

    def shot(name):
        if screens:
            screens.mkdir(exist_ok=True, parents=True)
            time.sleep(.12)
            capture(screens / (name + ".png"))

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        home = r"C:\Users\Public\Downloads"
        other = r"D:\Trips & photos"
        names = [("Itinerary.pdf", 201200, home), ("Workshop.mp4", 73101022, home),
                 ("Lighthouse.jpg", 2122009, other), ("Family photos.zip", 25166141, other),
                 ("Travel guide.pdf", 9070122, other.replace("\\", "/")), ("Midnight.wav", 19001400, home)]
        jobs = [dict(id=i, name=name, url="", folder=folder, state="Finished",
                     done=size, total=size, detail="", elapsed_ms=0)
                for i, (name, size, folder) in enumerate(names, 1)]
        jobs.append(dict(id=7, name="Pending.zip", url="", folder=home,
                         state="Paused", done=0, total=0, detail="", elapsed_ms=0))
        ledger = root / "queue.json"
        ledger.write_text(json.dumps(dict(folder=home, jobs=jobs, chosen=True, neutral=False)))
        p = launch(exe, root)
        try:
            wait(lambda: rows() == 7)
            click(240)
            wait(lambda: visible(250) and text(108) == "All files" and rows() == 6)
            assert not visible(103) and not visible(104) and not visible(183)
            assert text(182) == "Folder" and text(252).startswith("6 files")
            click(180)
            wait(lambda: row().startswith("Family photos.zip"))
            wait(lambda: text(125) == "Selected" and text(124).endswith("Midnight.wav"))
            shot("files")
            click(181)
            wait(lambda: row().startswith("Itinerary.pdf"))
            click(182)
            wait(lambda: all(row(i).endswith(home) for i in range(3)))
            click(242)
            wait(lambda: rows() == 2 and text(108) == "Documents")
            select_option(250, 2)
            wait(lambda: rows() == 1 and visible(251) and text(250) == other)
            assert row().startswith("Travel guide.pdf")
            set_text(130, "wrong")
            wait(lambda: rows() == 0 and visible(122))
            set_text(130, "")
            click(241)
            wait(lambda: rows() == 3)
            shot("files-folder")
            click(161)
            wait(lambda: visible(220) and not visible(250))
            click(210)
            wait(lambda: visible(250) and rows() == 3)
            select_option(250, 0)
            wait(lambda: rows() == 6 and not visible(251))
            u.SetWindowPos(window(), 0, 0, 0, 695, 420, 6)
            wait(lambda: visible(248) and visible(161))
            shot("files-narrow")
            click(243)
            wait(lambda: rows() == 1 and row().startswith("Family photos.zip"))
            click(240)
            wait(lambda: visible(103) and text(108) == "All downloads" and rows() == 7)
            assert not visible(250) and text(182) == "Status" and not text(130)
            assert len(json.loads(ledger.read_text())["jobs"]) == 7
            print("Files passed: three sorts, folder and type intersections, search, empty result, resize, settings and return.")
        finally:
            close(p)


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT/"dist"/"BloodDM.exe",
         Path(sys.argv[2]) if len(sys.argv) > 2 else None)
