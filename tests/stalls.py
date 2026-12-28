"""Pause through Blood's live UI while a local HTTP server refuses to make progress."""
import json
from pathlib import Path
import sys
import tempfile
import threading
import time

from transfers import BODY, File, Origin
from windows import action, choose, close, command, enter, launch, row, text, wait


class StallingFile(File):
    def do_GET(self):
        if self.server.released.is_set():
            return super().do_GET()
        test = self.path.split("/")[1]
        if test == "retry":
            self.send_response(429)
            self.send_header("Content-Length", "0")
            self.send_header("Retry-After", "9")
            self.end_headers()
        elif test in ("body", "ranges"):
            self.send_response(206 if test == "ranges" else 200)
            if test == "ranges":
                self.send_header("ETag", '"tag-1"')
                requested = self.headers["Range"][6:].split("-")
                first = int(requested[0])
                last = int(requested[1] or len(BODY) - 1)
                self.send_header("Content-Range", f"bytes {first}-{last}/{len(BODY)}")
                self.send_header("Content-Length", str(last - first + 1))
            else:
                self.send_header("Content-Length", str(len(BODY)))
            self.end_headers()
        self.server.stalled.set()
        self.server.released.wait(timeout=16)
        self.close_connection = True


def check(exe, case):
    with Origin() as server, tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        server.stalled = threading.Event()
        server.released = threading.Event()
        server.RequestHandlerClass = StallingFile
        proc = launch(exe, root)
        try:
            enter(server.url + "/" + case + "/stalled.bin")
            choose()
            assert server.stalled.wait(3)
            time.sleep(.25)
            start = time.perf_counter()
            command(116)
            wait(lambda: "Paused" in row(), timeout=15)
            elapsed = time.perf_counter()-start
            print(case, f"pause acknowledged in {elapsed*1000:.1f} ms", flush=True)
            assert json.loads((root/"queue.json").read_text())["jobs"][0]["state"] == "Paused"
            assert not (root/"Downloads"/"stalled.bin").exists()
            server.released.set()
            action()
            wait(lambda: "Finished" in row())
            assert (root/"Downloads"/"stalled.bin").read_bytes() == BODY
            return elapsed
        finally:
            server.released.set()
            if proc.poll() is None:
                close(proc)


if __name__ == "__main__":
    timings = [check(Path(sys.argv[1]).resolve(), c) for c in ("headers", "body", "retry", "ranges")]
    assert max(timings) < 1.0, timings
