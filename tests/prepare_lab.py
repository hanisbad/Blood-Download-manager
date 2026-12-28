from pathlib import Path
import hashlib
import shutil
import subprocess
import tomllib

# Rebuild the pinned MDM lab server used by the local comparison.
MDM_COMMIT = "d891c222688a5488372048307d20342723438534"
root = Path(__file__).resolve().parents[1]
repo = root / ".verify" / "mister"
lab = root / ".verify" / "lab"

if not repo.exists():
    repo.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "clone", "--filter=blob:none", "--no-checkout",
                    "https://github.com/anefzaoui/misterdownloadmanager.git", str(repo)], check=True)
    subprocess.run(["git", "-C", str(repo), "checkout", "--detach", MDM_COMMIT], check=True)
else:
    head = subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD"], text=True).strip()
    assert head == MDM_COMMIT, (head, MDM_COMMIT)

if not lab.exists():
    (lab / "crates").mkdir(parents=True)
    shutil.copytree(repo / "crates" / "labserver", lab / "crates" / "labserver")
    shutil.copyfile(repo / "Cargo.lock", lab / "Cargo.lock")
    manifest = (repo / "Cargo.toml").read_text(encoding="utf8")
    manifest = manifest.split("[patch.crates-io]")[0].replace(
        'members = ["crates/*"]', 'members = ["crates/labserver"]')
    (lab / "Cargo.toml").write_text(manifest, encoding="utf8")
    config = (repo / ".cargo" / "config.toml").read_text(encoding="utf8")
    (lab / ".cargo").mkdir()
    (lab / ".cargo" / "config.toml").write_text(config, encoding="utf8")

# Fail closed if a generated lab copy is not byte-for-byte with the inspected source.
for source in (repo / "crates" / "labserver" / "src").glob("*.rs"):
    assert source.read_bytes() == (lab / "crates" / "labserver" / "src" / source.name).read_bytes()

print(f"prepared {MDM_COMMIT} at {lab}")
