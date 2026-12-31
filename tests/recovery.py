"""Reject a direct write in an isolated build, then verify the real HTTP retry and bytes."""
from pathlib import Path
import shutil
import subprocess
import tempfile

from transfers import BODY, Origin, run
from windows import ROOT, copy_workspace


def main():
    with tempfile.TemporaryDirectory() as tmp:
        home = Path(tmp)
        src = copy_workspace(home)
        shutil.copyfile(ROOT / "tests/reject_write.blood", src / "aligned_write.blood")
        exe = home / "Recovery.exe"
        subprocess.run(["blood", "build", "blooddm.main", "-o", exe], cwd=src, check=True)
        for mode in ("plain", "no-tag", "range"):
            with Origin() as server:
                run(exe, server, home, mode, limit=1)
                requests = [(r, tag) for _, r, tag in server.requests]
                assert requests[0] == ("bytes=0-", None), requests
                if mode == "range":
                    assert len(requests) == 3 and requests[1] == ("bytes=0-0", None), requests
                    suffix, validator = requests[2]
                    assert validator == '"tag-1"', requests
                    start, end = map(int, suffix.removeprefix("bytes=").split("-"))
                    assert 0 < start < end == len(BODY) - 1 and start % 4096 == 0, requests
                else:
                    assert requests[1:] == [("", None)], requests
                print(mode, requests, flush=True)


if __name__ == "__main__":
    main()
