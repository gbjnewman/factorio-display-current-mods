"""Prepare a Factorio version and changelog from release notes or Git history."""

import argparse
import datetime
import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SEPARATOR = "-" * 99
RELEASE_PATHS = (
    "control.lua", "constants.lua", "data.lua", "settings.lua", "info.json",
    "locale/", "graphics/", "thumbnail.png", "LICENSE"
)


def version_tuple(version):
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise ValueError(f"Invalid version: {version}")
    parts = tuple(map(int, version.split(".")))
    if any(part > 65535 for part in parts):
        raise ValueError("Factorio version components must be at most 65535")
    return parts


def next_version(version, kind):
    major, minor, patch = version_tuple(version)
    result = {
        "patch": (major, minor, patch + 1),
        "minor": (major, minor + 1, 0),
        "major": (major + 1, 0, 0),
        "current": (major, minor, patch),
    }[kind]
    value = ".".join(map(str, result))
    version_tuple(value)
    return value


def git(root, *args):
    return subprocess.check_output(["git", *args], cwd=root, text=True).strip()


def release_notes(root, version):
    tag = f"v{version}"
    try:
        base = git(root, "rev-parse", "--verify", "--quiet", f"{tag}^{{commit}}")
        subprocess.run(
            ["git", "merge-base", "--is-ancestor", base, "HEAD"],
            cwd=root,
            check=True,
        )
    except (subprocess.CalledProcessError, ValueError):
        base = git(root, "log", "-1", "--format=%H", "--", "info.json")
    return git(
        root, "log", "--no-merges", "--format=%s",
        f"{base}..HEAD", "--", *RELEASE_PATHS
    )


def entries(notes):
    result = []
    for line in notes.splitlines():
        subject = " ".join(line.strip().removeprefix("- ").split())
        if subject and subject not in result:
            result.append(subject)
    if not result:
        raise ValueError("No release notes or relevant commits since the last release")
    return result


def prepare(root, kind, notes, date):
    info_path = root / "info.json"
    info = json.loads(info_path.read_text(encoding="utf-8"))
    current = info["version"]
    changelog_path = root / "changelog.txt"
    old = changelog_path.read_text(encoding="utf-8")

    if old.splitlines()[:2] != [SEPARATOR, f"Version: {current}"]:
        raise ValueError("The current changelog section must match info.json")

    if kind == "current":
        if notes.strip():
            raise ValueError("Current/retry mode must not change release notes")
        return current

    version = next_version(current, kind)
    pending_path = root / "release-notes.txt"
    queued_notes = pending_path.read_text(encoding="utf-8").strip() if pending_path.is_file() else ""
    subjects = entries(notes or queued_notes or release_notes(root, current))

    section = f"{SEPARATOR}\nVersion: {version}\nDate: {date}\n\n  Changes:\n"
    section += "".join(f"    - {subject}\n" for subject in subjects)
    info["version"] = version
    info_path.write_text(json.dumps(info, indent=2) + "\n", encoding="utf-8")
    changelog_path.write_text(section + "\n" + old, encoding="utf-8")
    return version


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kind", choices=["current", "patch", "minor", "major"])
    parser.add_argument("--notes", default="")
    args = parser.parse_args()
    print(prepare(ROOT, args.kind, args.notes, datetime.date.today().isoformat()))


if __name__ == "__main__":
    main()
