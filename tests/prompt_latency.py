"""Time the native portion of a handoff. Uses loopback and an isolated queue only."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
import sys
import tempfile
import time

from host import send
from transfers import File, Origin
from windows import ROOT, click, command, ctrl, dialog, enter, set_text, text, u, wait, window

now = time.perf_counter


class SlowHeaders(File):
    def do_GET(self):
        if self.headers.get("Range") == "bytes=0-0":
            self.server.probe = now()
            if "slow" in self.path:
                time.sleep(self.server.delay)
        super().do_GET()


def shown():
    d = dialog()
    return d and u.IsWindowVisible(d) and u.IsWindowVisible(ctrl(194))


def run(exe, baseline):
    assert not window()
    with tempfile.TemporaryDirectory() as tmp, Origin() as server, ThreadPoolExecutor(2) as pool:
        root = Path(tmp)
        server.RequestHandlerClass = SlowHeaders
        server.delay = 2.0
        (root/"Downloads").mkdir()
        def fresh():
            (root/"queue.json").write_text(json.dumps(dict(folder=str(root/"Downloads"),
                                              jobs=[], classic=True, chosen=True, neutral=False)))
        def stop():
            if window():
                u.PostMessageW(window(), 16, 0, 0)
                wait(lambda: not window(), 12)
                time.sleep(.1)
        def measure(mode):
            server.probe = 0
            start = now()
            fut = pool.submit(send, exe, root, dict(op="download", url=server.url+"/tiny/"+mode+".zip",
                                                   name=mode+".zip", size=1027))
            wait(shown, 15, .002)
            visible = now()
            name = text(190)
            ready = now()
            assert name.endswith(mode+".zip"), name
            assert fut.result(timeout=10)
            ack = now()
            print(f"{mode}: probe began {(server.probe-start)*1000:.0f} ms, visible {(visible-start)*1000:.0f} ms, "
                  f"responsive {(ready-start)*1000:.0f} ms, both ready {(ack-start)*1000:.0f} ms", flush=True)
            click(193)
            wait(lambda: not shown())
            if not baseline and "slow" in mode:
                assert ready < server.probe + server.delay, "Dialog waited for the slow origin"
        try:
            fresh()
            measure("cold")
            click(132)
            wait(lambda: u.IsWindowVisible(ctrl(301)))
            measure("warm")
            u.ShowWindow(window(), 6)
            wait(lambda: u.IsIconic(window()))
            measure("slow-minimized")
            click(301)
            wait(lambda: u.IsWindowVisible(ctrl(103)))
            set_text(103,server.url+"/tiny/manual.zip")
            start = now()
            u.PostMessageW(ctrl(103),0x100,13,0)
            wait(shown,10,.002)
            assert text(190).endswith("manual.zip")
            print(f"manual: responsive {(now()-start)*1000:.0f} ms",flush=True)
            click(193)
            wait(lambda: not shown())
            stop()
            fresh()
            measure("slow-cold")
        finally:
            stop()


if __name__ == "__main__":
    run(Path(sys.argv[1]).resolve() if len(sys.argv)>1 else ROOT/"dist"/"BloodDM.exe", "--baseline" in sys.argv)
