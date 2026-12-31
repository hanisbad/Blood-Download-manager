"""Exercise batch entry, filtering, retries and one-shot timers in a disposable profile."""
import json
from pathlib import Path
import sys
import tempfile
import time

from limits import select_option
from transfers import BODY, Origin
from windows import ROOT, choose, click, close, ctrl, enter, launch_folio as launch, row, set_text, text, u, wait, window, unwritable_queue


def queue_page():
    click(161)
    wait(lambda: u.IsWindowVisible(ctrl(215)))
    click(215)
    wait(lambda: text(220).startswith("Add links") and u.IsWindowVisible(ctrl(220)))


def rows():
    return u.SendMessageW(ctrl(121), 0x18B, 0, 0)


def expire(timer):
    # Post WM_TIMER only to the isolated app. Avoid waiting minutes in CI.
    assert u.PostMessageW(window(), 0x113, timer, 0)


def save_failure(exe):
    with Origin() as server, tempfile.TemporaryDirectory() as tmp:
        home = Path(tmp)
        url = server.url + "/tiny/keep.pdf"
        proc = launch(exe, home)
        try:
            with unwritable_queue(home):
                enter(url)
                wait(lambda: u.IsWindowVisible(ctrl(194)))
                assert "keep.pdf" in text(190)
            click(195)
            wait(lambda: not u.IsWindowVisible(ctrl(194)))
            queue_page()
            click(220)
            wait(lambda: u.IsWindowVisible(ctrl(230)))
            batch = url + "\r\n" + url
            with unwritable_queue(home):
                set_text(230, batch)
                click(231)
                wait(lambda: "Could not save" in text(233))
                assert text(230) == batch and not u.IsWindowVisible(ctrl(194))
            close(proc)
            proc = launch(exe, home)
            jobs = json.loads((home / "queue.json").read_text())["jobs"]
            assert [j["name"] for j in jobs] == ["keep.pdf"], jobs
            assert jobs[0]["state"] == "Paused" and not server.requests
            assert rows() == 1 and not u.IsWindowVisible(ctrl(194))
            print("Failed saves kept the manual job and rolled back the whole batch across restart.")
        finally:
            if proc.poll() is None:
                close(proc)


def main(exe):
    save_failure(exe)
    with Origin() as server, tempfile.TemporaryDirectory() as tmp:
        home = Path(tmp)
        downloads = home / "Downloads"

        def jobs():
            # Windows may briefly deny a read during atomic replacement.
            for attempt in range(20):
                try:
                    return json.loads((home / "queue.json").read_text())["jobs"]
                except (PermissionError, FileNotFoundError):
                    if attempt == 19:
                        raise
                    time.sleep(.01)

        proc = launch(exe, home)
        try:
            queue_page()
            click(220)
            wait(lambda: u.IsWindowVisible(ctrl(230)))
            assert text(214) == "Add links" and not u.IsWindowVisible(ctrl(220))
            doc = server.url + "/tiny/Brief.PDF"
            archive = server.url + "/tiny/Files.zip"
            invalid = doc + "\r\nnot a link"
            set_text(230, invalid)
            click(231)
            wait(lambda: "Line 2" in text(233))
            assert text(230) == invalid and not jobs() and not server.requests
            click(232)
            wait(lambda: not u.IsWindowVisible(ctrl(230)))
            click(220)
            wait(lambda: u.IsWindowVisible(ctrl(230)))
            assert text(230) == invalid
            set_text(230, f"  {doc}  \r\n\r\n{archive}\r\n{archive}\r\n{server.url}/missing/gone.dat")
            click(231)
            wait(lambda: u.IsWindowVisible(ctrl(194)))
            assert len(jobs()) == 4 and not server.requests
            assert not u.IsWindowVisible(ctrl(230)) and not text(230)
            choose(remember=True)
            wait(lambda: [j["state"] for j in jobs()] == ["Finished"] * 3 + ["Failed"])
            for name in ("Brief.PDF", "Files.zip", "Files (1).zip"):
                assert (downloads / name).read_bytes() == BODY[:1027]
            print("Batch rollback, folder choice, duplicate naming and file contents passed.")

            queue_page()
            select_option(221, 1)
            wait(lambda: u.IsWindowVisible(ctrl(121)) and rows() == 1)
            assert "Brief.PDF" in row()
            queue_page()
            assert text(221).endswith("Documents")
            select_option(221, 0)
            wait(lambda: rows() == 4)
            queue_page()
            assert text(224).endswith("Retry 1")
            attempts = server.counts["missing"]
            click(224)
            wait(lambda: server.counts["missing"] > attempts and jobs()[-1]["state"] == "Failed")
            assert server.counts["tiny"] == 3 and len(jobs()) == 4
            print("Category selection, clearing the filter and retrying only failed jobs passed.")

            queue_page()
            select_option(222, 1)
            wait(lambda: text(222).endswith("1 min"))
            select_option(222, 0)
            wait(lambda: text(222).endswith("Not set"))
            select_option(223, 2)
            wait(lambda: text(223).endswith("5 min"))
            click(210)
            wait(lambda: u.IsWindowVisible(ctrl(103)))
            enter(server.url + "/slow/Large.zip")
            wait(lambda: "%" in row())
            expire(8)
            wait(lambda: jobs()[-1]["state"] == "Paused")
            expire(7)  # The cancelled resume timer must have no effect.
            queue_page()
            assert text(223).endswith("Not set") and jobs()[-1]["state"] == "Paused"
            select_option(222, 1)
            wait(lambda: text(222).endswith("1 min"))
            expire(7)
            wait(lambda: text(222).endswith("Not set") and jobs()[-1]["state"] == "Downloading")
            expire(8)  # A stale pause message must not pause the resumed file.
            wait(lambda: jobs()[-1]["state"] == "Finished", 16)
            assert (downloads / "Large.zip").read_bytes() == BODY
            select_option(223, 1)
            wait(lambda: text(223).endswith("1 min"))
            close(proc)
            proc = launch(exe, home)
            queue_page()
            assert all(text(i).endswith("Not set") for i in (222, 223))
            assert len(jobs()) == 5
            print("Timer cancellation, one-shot pause/resume, completed bytes and session reset passed.")
        finally:
            if proc.poll() is None:
                close(proc)


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT / "dist" / "BloodDM.exe")
