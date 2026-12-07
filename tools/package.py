"""Build the MaaMiXian release asset from project files only."""

import argparse
import hashlib
import json
from pathlib import Path
import re
from zipfile import ZIP_DEFLATED, ZipFile


ROOT = Path(__file__).resolve().parents[1]


def release_files():
    for name in (
        "interface.json",
        "Assets/logo.png",
        "Assets/logo.ico",
        "requirements.txt",
        "README.md",
        "THIRD_PARTY_NOTICES.md",
        "tools/install.ps1",
        "tools/configure_profiles.py",
        "resource/config/event_farming.json",
    ):
        yield ROOT / name
    if (ROOT / "LICENSE").is_file():
        yield ROOT / "LICENSE"
    yield from sorted((ROOT / "docs").glob("*.md"))
    for directory, pattern in (
        ("agent", "*.py"),
        ("resource/pipeline", "*.json"),
        ("resource/image", "*.png"),
    ):
        yield from sorted((ROOT / directory).rglob(pattern))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tag", help="Require this tag to match interface.json")
    parser.add_argument("--output", type=Path, default=ROOT / "dist")
    args = parser.parse_args()

    interface = json.loads((ROOT / "interface.json").read_text(encoding="utf-8"))
    version = interface["version"]
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        parser.error("interface.json version must use MAJOR.MINOR.PATCH")
    if args.tag is not None and args.tag != f"v{version}":
        parser.error(f"tag {args.tag!r} does not match interface version {version}")

    files = list(release_files())
    for path in files:
        if not path.is_file() or path.is_symlink():
            parser.error(f"missing or unsupported release file: {path.relative_to(ROOT)}")

    args.output.mkdir(parents=True, exist_ok=True)
    archive = args.output / f"MaaMiXian-v{version}-project.zip"
    with ZipFile(archive, "w", ZIP_DEFLATED) as bundle:
        for path in files:
            bundle.write(path, path.relative_to(ROOT).as_posix())
    with ZipFile(archive) as bundle:
        if bundle.testzip() is not None:
            raise RuntimeError(f"Corrupt ZIP: {archive}")
    checksum = hashlib.sha256(archive.read_bytes()).hexdigest()
    archive.with_suffix(".zip.sha256").write_text(
        f"{checksum}  {archive.name}\n", encoding="ascii"
    )
    print(archive)


if __name__ == "__main__":
    main()
