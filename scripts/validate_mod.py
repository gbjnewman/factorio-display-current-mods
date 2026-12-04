"""Validate Factorio metadata, assets, localisation, changelog and package."""

import argparse
import json
import re
import sys
from pathlib import Path

import package_mod

ROOT = Path(__file__).resolve().parents[1]
MOD_NAME = "factorio-display-current-mods"
VERSION_PATTERN = re.compile(r"^\d+\.\d+\.\d+$")
LOCALISATION_PATTERN = re.compile(
    r'\{\s*["\']([A-Za-z0-9_-]+)\.([A-Za-z0-9_-]+)["\']\s*\}'
)


def fail(message):
    raise ValueError(message)


def check_info():
    try:
        info = json.loads((ROOT / "info.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        fail(f"Cannot read info.json: {error}")

    required = ("name", "version", "title", "author", "description", "dependencies", "factorio_version")
    for key in required:
        if key not in info:
            fail(f"info.json is missing {key}")

    if info["name"] != MOD_NAME:
        fail(f"Unexpected mod name: {info['name']!r}")
    if not isinstance(info["version"], str) or not VERSION_PATTERN.fullmatch(info["version"]):
        fail(f"Invalid mod version: {info['version']!r}")
    if info["factorio_version"] != "2.1":
        fail("The mod must target Factorio 2.1")
    if "base >= 2.1.2" not in info["dependencies"]:
        fail('info.json must depend on "base >= 2.1.2"')
    if info["author"] != "pybren":
        fail("Mod author must remain pybren")
    return info


def read_localisation_keys():
    locale_path = ROOT / "locale" / "en" / "default.cfg"
    if not locale_path.is_file():
        fail("Missing locale/en/default.cfg")

    keys = set()
    section = None
    for line_number, raw_line in enumerate(locale_path.read_text(encoding="utf-8").splitlines(), 1):
        line = raw_line.strip()
        if not line or line.startswith(";") or line.startswith("#"):
            continue
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1]
            continue
        if "=" not in line or section is None:
            fail(f"Invalid localisation line at {locale_path}:{line_number}")
        key = line.split("=", 1)[0].strip()
        if not key:
            fail(f"Empty localisation key at {locale_path}:{line_number}")
        keys.add((section, key))
    return keys


def check_localisation():
    locale_keys = read_localisation_keys()
    references = set()

    for path in sorted(ROOT.glob("*.lua")):
        references.update(LOCALISATION_PATTERN.findall(path.read_text(encoding="utf-8")))

    settings_source = (ROOT / "settings.lua").read_text(encoding="utf-8")
    setting_names = re.findall(r'\bname\s*=\s*"([^"]+)"', settings_source)
    for name in setting_names:
        references.add(("mod-setting-name", name))
        references.add(("mod-setting-description", name))

    blocks = re.findall(
        r'\{\s*type\s*=\s*"string-setting",(.*?)(?=\n\s*\},)',
        settings_source,
        flags=re.DOTALL,
    )
    for block in blocks:
        name_match = re.search(r'\bname\s*=\s*"([^"]+)"', block)
        values_match = re.search(r'allowed_values\s*=\s*\{([^}]*)\}', block)
        if not name_match or not values_match:
            fail("A string setting is missing its name or allowed_values")
        setting_name = name_match.group(1)
        values = re.findall(r'"([^"]+)"', values_match.group(1))
        for value in values:
            references.add(("string-mod-setting", f"{setting_name}-{value}"))
            references.add(("string-mod-setting-description", f"{setting_name}-{value}"))

    missing = sorted(references - locale_keys)
    if missing:
        formatted = ", ".join(f"[{section}]{key}" for section, key in missing)
        fail("Missing localisation keys: " + formatted)
    return len(references)


def check_runtime_cadence():
    source = (ROOT / "control.lua").read_text(encoding="utf-8")
    constants = (ROOT / "constants.lua").read_text(encoding="utf-8")
    if re.search(r"script\.on_event\s*\(\s*defines\.events\.on_tick\b", source):
        fail("The ticker must use the scheduled on_nth_tick handler, not a direct on_tick handler")
    if not re.search(
        r"script\.on_nth_tick\s*\(\s*C\.SCROLL_UPDATE_TICKS\s*,\s*on_nth_tick_scroll\s*\)",
        source,
    ):
        fail("Missing scheduled 60 Hz ticker update registration")
    if not re.search(r"SCROLL_UPDATE_TICKS\s*=\s*1\b", constants):
        fail("Ticker scheduler must run once per Factorio game tick")
    if not re.search(r"SCROLL_UPDATES_PER_SECOND\s*=\s*60\b", constants):
        fail("Ticker progress accumulator must use a 60 Hz time base")
    print("PASS: scheduled 60 Hz ticker updates; no direct on_tick handler")


def check_changelog(info):
    content = (ROOT / "changelog.txt").read_text(encoding="utf-8")
    lines = content.splitlines()
    if not lines or lines[0] != "-" * 99:
        fail("changelog.txt must start with 99 dashes")
    if len(lines) < 2 or lines[1] != f"Version: {info['version']}":
        fail("Newest changelog version does not match info.json")
    if any(line.rstrip() != line for line in lines):
        fail("changelog.txt contains trailing whitespace")
    if "\t" in content:
        fail("changelog.txt must not contain tabs")


def check_portal_metadata():
    metadata_path = ROOT / "portal" / "metadata.json"
    if not metadata_path.is_file():
        fail("Missing portal/metadata.json")

    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    categories = {
        "no-category", "content", "overhaul", "tweaks", "utilities",
        "scenarios", "mod-packs", "localizations", "internal"
    }
    if metadata.get("category") not in categories:
        fail(f"Invalid Mod Portal category: {metadata.get('category')!r}")
    if not metadata.get("license"):
        fail("Mod Portal metadata must specify a licence")
    for field in ("homepage", "source_url"):
        if not str(metadata.get(field, "")).startswith("https://"):
            fail(f"Mod Portal metadata field {field} must be an HTTPS URL")
    for filename in ("description.md", "faq.md"):
        if not (ROOT / "portal" / filename).is_file():
            fail(f"Missing portal/{filename}")
    if "tags" in metadata and not isinstance(metadata["tags"], list):
        fail("Mod Portal tags must be a list")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package-dir", type=Path, default=ROOT / "dist")
    args = parser.parse_args()

    try:
        info = check_info()
        for required in ("control.lua", "constants.lua", "data.lua", "settings.lua", "LICENSE", "thumbnail.png"):
            if not (ROOT / required).is_file():
                fail(f"Missing required file: {required}")
        localisation_count = check_localisation()
        check_runtime_cadence()
        check_changelog(info)
        check_portal_metadata()
        archive = package_mod.build(ROOT)
        print(f"PASS: metadata ({info['name']} {info['version']}, Factorio {info['factorio_version']})")
        print(f"PASS: localisation ({localisation_count} referenced keys)")
        print("PASS: Mod Portal metadata")
        print(f"PASS: release package ({archive.relative_to(ROOT)})")
    except (OSError, ValueError, json.JSONDecodeError) as error:
        print(f"FAIL: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
