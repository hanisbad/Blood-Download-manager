"""Capture actual desktop layouts with the same sample history and a public display path."""
import base64
import ctypes as c
from ctypes import wintypes as wt
import json
from pathlib import Path
import sys
import tempfile
import time

from PIL import Image
from windows import capture, close, ctrl, launch, row, set_text, text, u, wait, window

FILES = [("Field notes.pdf",12),("Summer photos.zip",180),("Open data.csv",8),
         ("Podcast episode.mp3",42),("Workshop.mp4",425),("Linux desktop.iso",1600)]


def verify(path, classic, neutral, with_site):
    """Inspect pixels inside the real controls. Text and layout are tested separately."""
    with Image.open(path) as shot:
        screen = shot.convert("RGB")
    bounds = wt.RECT()
    assert u.GetWindowRect(window(),c.byref(bounds))
    def area(i):
        rect = wt.RECT()
        assert u.IsWindowVisible(ctrl(i)) and u.GetWindowRect(ctrl(i),c.byref(rect)), i
        return screen.crop((rect.left-bounds.left,rect.top-bounds.top,
                            rect.right-bounds.left,rect.bottom-bounds.top))
    def count(region,test):
        return sum(n for n,rgb in region.getcolors(region.width*region.height) if test(*rgb))
    red = lambda r,g,b:r>100 and r-g>55 and r-b>45
    purple = lambda r,g,b:b-g>40 and b-r>15 and r-g>14
    green = lambda r,g,b:g-r>40 and g-b>16
    water = lambda r,g,b:b-r>55 and g-r>40
    amber = lambda r,g,b:r>152 and g>100 and r-b>75
    mascot = area(375 if classic else 127)
    if neutral:
        assert count(mascot,amber)>100 and count(mascot,water)>70, "missing cat or water"
    else:
        assert count(mascot,red)>250, "missing drop"
    if classic:
        assert count(area(302),purple)>15 and count(area(161),purple)>10, "toolbar lost color"
        if not neutral:
            assert count(area(301),red)>60 and count(area(308),red)>24, "red actions"
    else:
        assert count(area(104),water if neutral else red)>600, "download button"
        if not neutral:
            for i in (106,113,133,161,163):
                assert count(area(i),red)>12, f"red action {i}"
    grid = area(121)
    dpi = u.GetDpiForWindow(window())
    x = round(77*dpi/120) if classic else 0
    w = round(28*dpi/(120 if classic else 96))
    icons = grid.crop((x,0,x+w,grid.height))
    assert count(icons,purple)>20 and count(icons,green)>20, "file types lost color"
    if with_site and classic:
        # This favicon is a test-only green square distinct from all file art.
        site = lambda r,g,b:r<10 and g>245 and b<10
        assert (count(grid.crop((0,0,x,grid.height)),site)>15) == (not neutral)
        assert not count(icons,site), "site artwork replaced a file icon"


def run(exe, out, dark=True, with_site=False):
    folder = r"C:\Users\Public\Downloads"
    for classic in (True,False):
        layout = "classic" if classic else "modern"
        for neutral in (True,False):
            style = "neutral" if neutral else "blood"
            with tempfile.TemporaryDirectory(prefix="bdm-layout-") as tmp:
                home = Path(tmp)
                jobs = []
                for i, (name, mib) in enumerate(FILES):
                    total = mib*1048576
                    paused = i in (3,5)
                    jobs.append(dict(id=i+1,name=name,url="https://example.invalid/file" if paused else "",
                        folder=folder,state="Paused" if paused else "Finished",total=total,
                        done=total*(35+i*6)//100 if paused else total,elapsed_ms=0))
                if with_site:
                    jobs[2]["favicon"] = base64.b64encode(bytes((0,255,0,255))*256).decode()
                data = dict(folder=folder,chosen=True,neutral=neutral,classic=classic,jobs=jobs,courier=True,dark=dark)
                (home/"queue.json").write_text(json.dumps(data))
                proc = launch(exe,home,onboard=False)
                try:
                    wait(lambda: u.IsWindowVisible(ctrl(301 if classic else 103)) and FILES[-1][0] in row())
                    time.sleep(.22)
                    if not classic and text(103):
                        set_text(103, "")
                    # Clear transient hover without moving the user's pointer.
                    u.SendMessageW(ctrl(121),0x2a3,0,0)
                    path = out/("layout-"+layout+"-"+style+("" if dark else "-light")+".png")
                    capture(path)
                    verify(path,classic,neutral,with_site)
                finally:
                    close(proc)
                print("Verified",layout,style,"dark" if dark else "light")


if __name__ == "__main__":
    app = Path(sys.argv[1]).resolve()
    if len(sys.argv)>2:
        run(app,Path(sys.argv[2]).resolve())
    else:
        with tempfile.TemporaryDirectory(prefix="blood-colors-") as folder:
            for dark in (True,False):
                run(app,Path(folder),dark,with_site=True)
