"""Verify that a packaged release matches this tree. Run after build.ps1."""
import ast
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
RELEASE = ROOT / "release"
VERSION = re.search(r'version:\s*"([0-9.]+)"', (ROOT / "src/package.blood").read_text()).group(1)
PREFIX = f"BloodDM-{VERSION}-"
BINS = {"BloodDM.exe", "BloodPeer.dll"}


def hash_file(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def verify_files(zipfile, source):
    entries = zipfile.namelist()
    assert len(entries) == len(set(n.casefold() for n in entries)), "duplicate path"
    for name in entries:
        path = PurePosixPath(name)
        assert (not path.is_absolute() and path.as_posix() == name and
                ":" not in name and "\\" not in name and ".." not in path.parts), name
        assert not {".git", ".controlled", ".peer-cache", "__pycache__", "node_modules"} & set(path.parts), name
        assert path.suffix.lower() not in (".tmp", ".log", ".pyc", ".obj", ".part", ".pdb"), name
        if path.suffix.lower() in {".dll", ".exe"}:
            assert not source and name in BINS, name
        data = zipfile.read(name)
        expected = ROOT / "dist" / name if name in BINS else ROOT / name
        assert data == expected.read_bytes(), f"stale file {name}"
        if name in BINS:
            profile = os.environ.get("USERPROFILE", "")
            if profile:
                for prefix in {profile,profile.replace("\\","/")}:
                    for enc in ("utf-8","utf-16le"):
                        assert prefix.encode(enc).lower() not in data.lower(), f"local build path in {name}"
        if name.endswith(".json"):
            json.loads(data)
        if name.endswith(".py"):
            ast.parse(data, filename=name)
    return set(entries)


def main():
    checksums = (RELEASE / "SHA256SUMS").read_text(encoding="ascii").splitlines()
    expected = {PREFIX + suffix for suffix in ("source.zip", "windows-x64.zip", "setup-x64.exe")}
    for line in checksums:
        digest, name = line.split("  ")
        assert name in expected, name
        expected.remove(name)
        assert hash_file(RELEASE / name) == digest, name
    assert not expected, expected
    with (ZipFile(RELEASE / (PREFIX + "windows-x64.zip")) as distro,
          ZipFile(RELEASE / (PREFIX + "source.zip")) as src):
        portable = verify_files(distro, False)
        source = verify_files(src, True)
        assert portable - source == BINS
        assert {"src/package.blood", "src/main.blood", "blood-lint.json", "src/ui_scale.c",
                "build.ps1", "installer/setup.nsi", "installer/build.ps1", "installer/test.ps1",
                "tests/release.py", "tests/controlled.ps1", "src/assets/blooddm.ico",
                "src/assets/red.ico", "src/assets/mark-red.svg", "src/assets/courier.svg", "src/assets/cat.svg",
                "tests/layout_shots.py", "tests/phases.py", "tests/installed.py",
                "src/peer/loader.c", "src/peer/abi.h", "src/peer/peer.cpp", "src/peer/build.ps1",
                "locales/generate.mjs", "locales/browser.json"} <= source
        assert 'fn app_version() -> str { "' + VERSION + '" }' in src.read("src/updates.blood").decode()
        assert {"src/file_drag.c", "GLOSSARY.md", "tests/recovery.py"} <= source
        modules = {"workspace.blood", "tests/reject_write.blood"} | {p.relative_to(ROOT).as_posix()
            for folder in ("src", "vendor/bloodbridge") for p in (ROOT / folder).rglob("*.blood")}
        assert "notices/BloodBridge.txt" in portable
        assert {name for name in source if name.endswith(".blood")} == modules
        assert not (modules & portable)
        assert "AGENTS.md" not in source
        assert {"LICENSE", "README.md", "docs/verification.md", "docs/browser-install.html",
                "docs/browser-install.md", "notices/BloodPeer.txt", "locales/languages.json"} <= portable
        assert {f"docs/layout-{layout}-{theme}.png" for layout in ("classic","modern")
                for theme in ("blood","neutral")} <= portable
        assert {"docs/setup-layout.png", "docs/setup-blood.png", "docs/cat-progress.png",
                "docs/drop-progress.png"} <= portable
        for item in ("DESIGN.md","docs/verification.md"):
            page = src.read(item).decode("utf-8")
            for target in re.findall(r'\]\(([^)]+)\)', page):
                if not target.startswith(("https://","http://","#")):
                    assert (PurePosixPath(item).parent / target.partition("#")[0]).as_posix() in source, target
        for browser in ["chrome", "firefox"]:
            manifest = json.loads(distro.read(browser + "/manifest.json"))
            assert manifest["version"] == VERSION
            files = set(manifest["icons"].values())
            files.update(["manifest.json", manifest["action"]["default_popup"], "worker.js", "popup.js",
                          "messages.js", "bloodbridge.js", "wordmark.svg", "red16.png", "red32.png"])
            for mark in ("icon16.png", "icon32.png", "red16.png", "red32.png", "wordmark.svg"):
                assert distro.read(browser + "/" + mark) == src.read("src/assets/" + mark)
            assert {f"{browser}/{item}" for item in files} <= portable
        languages = json.loads(distro.read("locales/languages.json"))["available"]
        assert len(languages) == 12
        assert {f'locales/{item["id"]}.json' for item in languages} <= portable
        guides = {"docs/browser-install.html" if item["id"] == "en" else
                  f'docs/browser-install-{item["id"]}.html' for item in languages}
        assert guides <= portable
        assert not ({"locales/guide.json", "locales/browser.json"} & portable)
        for path in sorted(guides) + ["docs/browser-install.md", "README.md"]:
            page = distro.read(path).decode("utf-8")
            for link in re.findall(r'href="(browser-install[^"]+\.html)"', page):
                assert "docs/" + link in guides, link
            for target in re.findall(r'(?:<img src="|\]\()([^\)"]+)', page):
                if not target.startswith(("https://", "http://", "#")):
                    link = PurePosixPath(path).parent / target.partition("#")[0]
                    assert link.as_posix() in portable, (path, target)
        print(f"PASS {len(checksums)} release hashes, {len(portable)} portable and {len(source)} source entries.")
        print("PASS source match, no duplicates, native binaries, extension versions, language files and guide links.")


if __name__ == "__main__":
    main()
