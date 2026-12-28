"""Hold every HTTP response open until all desktop downloads are transferring."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sys
import tempfile
import threading

from windows import ROOT, choose, click, close, command, ctrl, enter, launch, row, set_text, text, u, wait

COUNT = 12
SIZE = 1024 * 1024


class Origin(ThreadingHTTPServer):
    request_queue_size = 64


class File(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_GET(self):
        number = int(Path(self.path).stem)
        if number == 999:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Length", str(SIZE))
        self.end_headers()
        chunk = bytes([number]) * 65536
        try:
            self.wfile.write(chunk)
            with self.server.lock:
                self.server.started.add(number)
                if len(self.server.started) == COUNT:
                    self.server.ready.set()
            # A steady trickle exercises progress, pause, and removal before publication.
            sent = len(chunk)
            while not self.server.release.wait(.15):
                self.wfile.write(chunk[:1024])
                sent += 1024
            self.wfile.write(bytes([number]) * (SIZE - sent))
        except ConnectionError:
            pass


def main(exe):
    with Origin(("127.0.0.1", 0), File) as server, tempfile.TemporaryDirectory() as tmp:
        server.started = set()
        server.lock = threading.Lock()
        server.ready = threading.Event()
        server.release = threading.Event()
        threading.Thread(target=server.serve_forever, daemon=True).start()
        home = Path(tmp)
        url = f"http://127.0.0.1:{server.server_port}"
        folder = home / "Downloads"
        proc = launch(exe, home)
        try:
            enter(f"{url}/0.bin")
            choose(remember=True)
            wait(lambda: 0 in server.started)
            command(2300)
            wait(lambda: u.IsWindowVisible(ctrl(230)))
            set_text(230, "\r\n".join(f"{url}/{n}.bin" for n in range(1, COUNT)))
            click(231)
            assert server.ready.wait(5), f"Only {len(server.started)}/{COUNT} files started, {text(124)}"
            wait(lambda: all("Downloading" in row(i) and "%" in row(i) for i in range(COUNT)))
            print(f"{COUNT} distinct files transferring simultaneously, before any completed.", flush=True)
            assert str(COUNT) in text(124), text(124)
            enter(f"{url}/999.bin")
            wait(lambda: "Failed" in row())
            assert "Downloading" in row(1)
            assert u.SendMessageW(ctrl(121), 0x186, 2, 0) != -1
            command(305)
            wait(lambda: "Paused" in row(2))
            assert all("Downloading" in row(i) for i in range(1, COUNT+1) if i != 2)
            assert u.SendMessageW(ctrl(121), 0x186, 3, 0) != -1
            command(307)
            wait(lambda: u.IsWindowVisible(ctrl(381)))
            click(381)
            wait(lambda: u.SendMessageW(ctrl(121), 0x18B, 0, 0) == COUNT)
            close(proc)
            jobs = json.loads((home / "queue.json").read_text())["jobs"]
            assert [j["state"] for j in jobs] == ["Paused"] * (COUNT - 1) + ["Failed"], jobs
            server.release.set()
            proc = launch(exe, home)
            command(311)
            wait(lambda: all("Finished" in row(i) for i in range(1, COUNT)), 15)
            for i in range(COUNT):
                output = folder / f"{i}.bin"
                if i == COUNT - 3:
                    assert not output.exists()
                else:
                    assert output.read_bytes() == bytes([i]) * SIZE, i
            assert not list(folder.glob(".blooddm-*"))
            print("Isolated failure, pause, removal, shutdown, resume and exact contents passed.")
        finally:
            server.release.set()
            if proc.poll() is None:
                close(proc)
            server.shutdown()


if __name__ == "__main__":
    if len(sys.argv) > 2:
        COUNT = int(sys.argv[2])
        assert 5 <= COUNT <= 255  # Per-file byte patterns in this test.
    main(Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT / "dist" / "BloodDM.exe")
