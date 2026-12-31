"""Exercise both sides of the native-message timeout in an isolated build."""
import json
from pathlib import Path
import subprocess
import tempfile

from host import reply
from transfers import Origin
from windows import close, copy_workspace, launch


def fixture():
    with tempfile.TemporaryDirectory() as tmp, Origin() as server:
        home = Path(tmp)
        src = copy_workspace(home)
        bridge = src / "bridge.blood"
        code = bridge.read_text("utf8")
        # Shorten the host deadline and delay the desktop in three places.
        # No fault injection or timeout overrides in the shipped binary.
        for original, replacement in [
            ("for _i in 0..300 {", "for _i in 0..20 {"),
            ("ticket: u64) -> bool needs { Win, Disk,", "ticket: u64) -> bool needs { Native, Win, Disk,"),
            ("pending: Option<Job>) -> bool needs { Disk,", "pending: Option<Job>) -> bool needs { Native, Disk,"),
            ("    let accepted = commit_ticket", '    if msg.name == "before.bin" { Native.sleep(1000) }\n'
             '    let accepted = commit_ticket'),
            ("        persist(mut a)\n        if !a.save_failed {",
             '        let name = a.lib.jobs[0].name.clone()\n'
             '        if name == "during.bin" { Native.sleep(1000) }\n'
             '        persist(mut a)\n        if name == "after.bin" { Native.sleep(1000) }\n'
             '        if !a.save_failed {'),
            ('let _ = save_text("$path.ack", "accepted")',
             'if name != "lost.bin" { let _ = save_text("$path.ack", "accepted") }'),
        ]:
            assert code.count(original) == 1, original
            code = code.replace(original, replacement)
        bridge.write_text(code, "utf8")
        exe = home / "Slow.exe"
        subprocess.run(["blood", "build", "blooddm.main", "-o", exe], cwd=src, check=True)
        for name in ("before.bin", "during.bin", "after.bin", "lost.bin"):
            # Each handoff starts with an empty queue. Closing the desktop
            # drains delayed messages without a timer or a dialog click.
            profile = home / Path(name).stem
            profile.mkdir()
            ledger = profile / "queue.json"
            ledger.write_text(json.dumps(dict(folder=str(profile), chosen=True, jobs=[])))
            expected = name != "before.bin"
            names = [name] if expected else []
            proc = launch(exe, profile)
            try:
                result = reply(exe, profile, dict(op="download", url=server.url+"/tiny", name=name))
                jobs = json.loads(ledger.read_text("utf8"))["jobs"]
                assert result["accepted"] == expected, (name, result, jobs)
                assert [j["name"] for j in jobs] == names, jobs
            finally:
                close(proc)
            stored = json.loads(ledger.read_text("utf8"))["jobs"]
            assert [j["name"] for j in stored] == names, stored
            assert not list(profile.glob("incoming-*"))
            print(name, "accepted" if expected else "cancelled", flush=True)


if __name__ == "__main__":
    fixture()
