"""Create or resume a GitHub release without replacing existing assets."""

import argparse
import hashlib
import json
import subprocess
from pathlib import Path
from zipfile import ZipFile

SEPARATOR = "-" * 99


def read_release(repo, tag):
    result = subprocess.run(
        ["gh", "api", f"repos/{repo}/releases/tags/{tag}"],
        capture_output=True,
        text=True,
    )
    if result.returncode:
        if "(HTTP 404)" in result.stderr:
            return None
        raise RuntimeError("Unable to read GitHub release: " + result.stderr.strip())
    return json.loads(result.stdout)


def asset_status(archive, release):
    if release is None:
        return "missing"
    if release.get("draft"):
        raise ValueError("Existing GitHub release is a draft")
    assets = [asset for asset in release.get("assets", []) if asset.get("name") == archive.name]
    if not assets:
        return "missing"
    expected = "sha256:" + hashlib.sha256(archive.read_bytes()).hexdigest()
    if len(assets) != 1 or assets[0].get("digest") != expected:
        raise ValueError("Existing GitHub release asset has different or unverifiable bytes")
    return "existing"


def publish(repo, tag, archive):
    release = read_release(repo, tag)
    if asset_status(archive, release) == "missing":
        if release is None:
            with ZipFile(archive) as zip_file:
                changelog = zip_file.read(f"{archive.stem}/changelog.txt").decode("utf-8")
            sections = changelog.split(SEPARATOR)
            notes = sections[1].strip() if len(sections) > 1 else changelog
            notes_path = archive.parent / "release-notes.md"
            notes_path.write_text(notes + "\n", encoding="utf-8")
            subprocess.run([
                "gh", "release", "create", tag, str(archive), "--repo", repo,
                "--verify-tag", "--title", f"Current Mods Display {tag}",
                "--notes-file", str(notes_path),
            ], check=True)
        else:
            subprocess.run(
                ["gh", "release", "upload", tag, str(archive), "--repo", repo],
                check=True,
            )

    if asset_status(archive, read_release(repo, tag)) != "existing":
        raise RuntimeError("GitHub release asset could not be verified")
    print(f"Verified GitHub release {tag}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("check", "publish"))
    parser.add_argument("repo")
    parser.add_argument("tag")
    parser.add_argument("archive", type=Path)
    args = parser.parse_args()

    if args.command == "check":
        print(asset_status(args.archive, read_release(args.repo, args.tag)))
    else:
        publish(args.repo, args.tag, args.archive)


if __name__ == "__main__":
    main()
