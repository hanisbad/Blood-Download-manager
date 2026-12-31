"""End-to-end, isolated Windows torrent test. Every tracker and peer is loopback.

uv run --no-project --python 3.13 --with libtorrent==2.1.3 -- python -B tests/torrent.py dist/BloodDM.exe
"""
import contextlib
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import random
import socket
import struct
import sys
import tempfile
import threading
import time
import urllib.parse

import libtorrent as lt
from windows import (choose, click, close, command, ctrl, launch, row, set_text,
                     text, u, wait, window, unwritable_queue)


class Tracker(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_GET(self):
        assert self.path.startswith("/announce?"), self.path
        self.server.hits.append(self.path)
        peer = socket.inet_aton("127.0.0.1") + struct.pack("!H", self.server.seed)
        body = lt.bencode({b"interval": 5, b"peers": peer})
        self.send_response(200)
        self.send_header("Content-Type", "text/plain")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


@contextlib.contextmanager
def swarm(root):
    seed = root / "seed"
    seed.mkdir()
    session = lt.session({"listen_interfaces": "127.0.0.1:0", "outgoing_interfaces": "127.0.0.1",
                          "enable_dht": False, "dht_bootstrap_nodes": "", "enable_upnp": False,
                          "enable_natpmp": False, "enable_lsd": False,
                          "enable_incoming_utp": False, "enable_outgoing_utp": False,
                          "allow_multiple_connections_per_ip": True})
    port = wait(session.listen_port)
    with ThreadingHTTPServer(("127.0.0.1", 0), Tracker) as tracker:
        tracker.hits = []
        tracker.seed = port
        th = threading.Thread(target=tracker.serve_forever, daemon=True)
        th.start()
        try:
            def create(name, size, multi=False, private=True):
                data = random.Random(size).randbytes(size)
                piece = 65536
                info = {b"name": name.encode(), b"piece length": piece, b"private": 1,
                        b"pieces": b"".join(hashlib.sha1(data[n:n+piece]).digest()
                                           for n in range(0, size, piece))}
                if not private:
                    # Private torrents disable metadata exchange by design.
                    # Public metadata here is still confined to 127.0.0.1.
                    del info[b"private"]
                if multi:
                    (seed / name).mkdir()
                    (seed / name / "sub").mkdir()
                    (seed / name / "a.txt").write_bytes(data[:37])
                    (seed / name / "sub" / "b.bin").write_bytes(data[37:])
                    info[b"files"] = [{b"length": 37, b"path": [b"a.txt"]},
                                      {b"length": size-37, b"path": [b"sub", b"b.bin"]}]
                else:
                    (seed / name).write_bytes(data)
                    info[b"length"] = size
                announce = f"http://127.0.0.1:{tracker.server_port}/announce".encode()
                file = root / (name + ".torrent")
                file.write_bytes(lt.bencode({b"info": info, b"announce": announce}))
                p = lt.add_torrent_params()
                p.ti = lt.torrent_info({b"info": info})
                p.save_path = str(seed)
                p.flags &= ~(lt.torrent_flags.auto_managed | lt.torrent_flags.paused)
                handle = session.add_torrent(p)
                wait(lambda: handle.status().is_seeding, 12)
                iid = hashlib.sha1(lt.bencode(info)).hexdigest()
                params = urllib.parse.urlencode({"dn":name, "x.pe":"127.0.0.1:%d" % port})
                return file, "magnet:?xt=urn:btih:" + iid + "&" + params, data
            yield create, tracker
        finally:
            tracker.shutdown()
            th.join()
            session.pause()


def add(value):
    wait(lambda: not u.IsWindowEnabled(ctrl(305)) and u.IsWindowEnabled(ctrl(302)))
    command(302)
    wait(lambda: u.IsWindowVisible(ctrl(335)))
    set_text(103, str(value))
    click(335)
    wait(lambda: not text(103) or "valid" in text(337) or "could not" in text(337).lower())
    if text(103):
        raise AssertionError((text(337), text(103)))


def current():
    index = u.SendMessageW(ctrl(121),0x188,0,0)
    return row(max(0,index)).split("\t")


def live():
    data = current()
    if len(data) < 14:
        return False
    if data[6] == "Failed":
        raise AssertionError(data)
    return data[11] == "BT" and int(data[5]) > 0 and int(data[13] or 0) > 0


def finished(dst):
    if "Failed" in current():
        raise AssertionError(current())
    return dst.exists() and "Finished" in current()


def run(exe):
    assert not window(), "Close any isolated test window first"
    os.environ["BLOOD_DM_PEER_LOCAL"] = "1"
    with tempfile.TemporaryDirectory(prefix="blood-peers-") as temp:
        root = Path(temp)
        out = root / "Saved files"
        out.mkdir()
        profile = root / "queue.json"
        profile.write_text(json.dumps(dict(folder=str(out),chosen=True,classic=True,
                                           neutral=True,speed_kb=2000)))
        with swarm(root) as (create, tracker):
            first, _, data = create("loopback.bin", 12582919)
            _, link, expected = create("magnet.bin", 4194419, private=False)
            third, _, multi = create("Photos", 1048691, True)
            proc = launch(exe,root)
            try:
                click(302)
                wait(lambda: u.IsWindowVisible(ctrl(335)))
                set_text(103, "magnet:?xt=urn:btih:bad")
                click(335)
                wait(lambda: "valid" in text(337) and text(103))
                click(334)
                wait(lambda: not u.IsWindowVisible(ctrl(335)))
                with unwritable_queue(root):
                    add(first)
                    wait(lambda: u.IsWindowVisible(ctrl(194)))
                    assert "loopback.bin" in text(190)
                choose(out)
                wait(live, 20)
                print("Live local peer",current(), flush=True)
                click(305)
                wait(lambda: "Paused" in current())
                assert not (out/"loopback.bin").exists()
                parts = list(out.glob(".blooddm-*.bt"))
                assert len(parts) == 1 and (parts[0]/"source.torrent").exists()
                assert tracker.hits
                first.unlink()
                close(proc)
                proc = launch(exe,root)
                wait(lambda: "Paused" in current())
                assert u.SendMessageW(ctrl(121),0x186,0,0) != -1
                command(121 | (1 << 16))
                wait(lambda: u.IsWindowEnabled(ctrl(304)))
                click(304)
                wait(lambda: finished(out/"loopback.bin"),35)
                assert (out/"loopback.bin").read_bytes() == data
                assert not parts[0].exists()
                print("PASS .torrent, live peers, stop, restart, source snapshot and verified resume",flush=True)
                add(link)
                choose(out,remember=True)
                wait(lambda: finished(out/"magnet.bin"),35)
                assert (out/"magnet.bin").read_bytes() == expected
                print("PASS magnet, peer metadata and verified payload",flush=True)
                add(third)
                folder = out/"Photos"
                wait(lambda: finished(folder),25)
                assert (folder/"a.txt").read_bytes() + (folder/"sub"/"b.bin").read_bytes() == multi
                assert not list(out.glob(".blooddm-*"))
                print("PASS multi-file torrent, atomic folder publication, clean staging",flush=True)
            except BaseException:
                print("diagnostics",current(),text(337),text(124),len(tracker.hits),list(out.rglob("*")))
                raise
            finally:
                if proc.poll() is None:
                    close(proc)
    assert not root.exists()


if __name__ == "__main__":
    run(Path(sys.argv[1]).resolve())
