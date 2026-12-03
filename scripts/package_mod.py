"""Build and verify a deterministic Factorio mod ZIP."""

import argparse
import json
import re
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
ASSET_PATTERN = re.compile(r'__factorio-display-current-mods__/([^"\']+)')


def release_files(root):
    info = json.loads((root / "info.json").read_text(encoding="utf-8"))
    name, version = info["name"], info["version"]
    if not re.fullmatch(r"[A-Za-z0-9_-]+", name):
        raise ValueError(f"Invalid mod name: {name}")
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise ValueError(f"Invalid mod version: {version}")

    changelog = (root / "changelog.txt").read_text(encoding="utf-8")
    if changelog.splitlines()[:2] != ["-" * 99, f"Version: {version}"]:
        raise ValueError("Changelog version does not match info.json")

    required = (
        "info.json", "changelog.txt", "thumbnail.png", "LICENSE",
        "control.lua", "constants.lua", "data.lua", "settings.lua"
    )
    files = [root / name for name in required]
    for directory, pattern in (("locale", "*.cfg"), ("graphics", "*.png")):
        paths = sorted((root / directory).rglob(pattern))
        if not paths:
            raise ValueError(f"No release files found in {directory}")
        files.extend(paths)

    lua_files = sorted(root.glob("*.lua"))
    references = set()
    for lua_file in lua_files:
        references.update(ASSET_PATTERN.findall(lua_file.read_text(encoding="utf-8")))

    for reference in references:
        files.append(root / reference)

    unique_files = sorted(set(files))
    for path in unique_files:
        if not path.is_file():
            raise ValueError(f"Missing release file: {path.relative_to(root)}")
    return f"{name}_{version}", unique_files


def verify(root, archive_path):
    folder, files = release_files(root)
    if archive_path.name != f"{folder}.zip":
        raise ValueError("Archive filename does not match source version")

    expected = {
        f"{folder}/{path.relative_to(root).as_posix()}": path
        for path in files
    }
    with ZipFile(archive_path) as archive:
        names = archive.namelist()
        if len(names) != len(expected) or set(names) != set(expected):
            raise ValueError("ZIP contains missing, duplicate or unexpected entries")
        bad_member = archive.testzip()
        if bad_member:
            raise ValueError(f"Corrupt ZIP member: {bad_member}")
        for name, path in expected.items():
            if archive.read(name) != path.read_bytes():
                raise ValueError(f"Archive contents differ from source: {name}")
    print(f"Verified {archive_path.name}: {len(expected)} files match source")


def build(root):
    folder, files = release_files(root)
    output = root / "dist" / f"{folder}.zip"
    output.parent.mkdir(parents=True, exist_ok=True)

    with ZipFile(output, "w", compression=ZIP_DEFLATED, compresslevel=9) as archive:
        for path in files:
            entry = ZipInfo(f"{folder}/{path.relative_to(root).as_posix()}")
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            archive.writestr(
                entry,
                path.read_bytes(),
                compress_type=ZIP_DEFLATED,
                compresslevel=9,
            )

    verify(root, output)
    print(f"{output} ({output.stat().st_size:,} bytes, {len(files)} files)")
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", type=Path)
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args()
    root = args.root.resolve()
    if args.verify:
        verify(root, args.verify.resolve())
    else:
        build(root)


if __name__ == "__main__":
    main()
