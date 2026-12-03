"""Publish a tested mod ZIP and update its Factorio Mod Portal listing."""

import argparse
import hashlib
import json
import os
import secrets
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener
from zipfile import ZipFile

from prepare_release import version_tuple

ROOT = Path(__file__).resolve().parents[1]
PORTAL = "https://mods.factorio.com"


class PortalError(RuntimeError):
    pass


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def multipart(fields, file=None):
    boundary = "current-mods-display-" + secrets.token_hex(16)
    chunks = []
    for name, value in fields:
        chunks.extend([
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"\r\n\r\n".encode(),
            str(value).encode("utf-8"),
            b"\r\n",
        ])
    if file:
        name, path, mime = file
        if any(character in path.name for character in '"\r\n'):
            raise PortalError("Invalid upload filename")
        chunks.extend([
            (
                f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"; "
                f"filename=\"{path.name}\"\r\nContent-Type: {mime}\r\n\r\n"
            ).encode(),
            path.read_bytes(),
            b"\r\n",
        ])
    chunks.append(f"--{boundary}--\r\n".encode())
    return b"".join(chunks), f"multipart/form-data; boundary={boundary}"


def request_json(url, *, fields=None, file=None, key=None, allow_missing=False):
    headers = {"User-Agent": "current-mods-display-release-automation", "Accept": "application/json"}
    data = None
    if fields is not None or file is not None:
        data, content_type = multipart(fields or [], file)
        headers["Content-Type"] = content_type
    if key:
        if urlparse(url).hostname != "mods.factorio.com":
            raise PortalError("Refusing to send a Mod Portal API key outside mods.factorio.com")
        headers["Authorization"] = f"Bearer {key}"

    try:
        with build_opener(NoRedirect()).open(Request(url, data=data, headers=headers), timeout=60) as response:
            result = json.load(response)
    except HTTPError as error:
        if allow_missing and error.code == 404:
            return None
        raise PortalError(f"Mod Portal request failed: HTTP {error.code}") from None
    except (URLError, TimeoutError, ValueError):
        raise PortalError("Mod Portal request failed or returned invalid JSON") from None

    if not isinstance(result, dict):
        raise PortalError("Unexpected Mod Portal response")
    if result.get("error"):
        raise PortalError("Mod Portal rejected the request; check API key permissions and mod state")
    return result


def key_for(action):
    names = {
        "upload": ("FACTORIO_MOD_PORTAL_UPLOAD_API_KEY", "FACTORIO_MOD_API_KEY"),
        "create": ("FACTORIO_MOD_PUBLISH_API_KEY",),
        "edit": ("FACTORIO_MOD_PORTAL_EDIT_API_KEY", "FACTORIO_MOD_EDIT_API_KEY"),
    }
    for name in names[action]:
        value = os.environ.get(name, "").strip()
        if value:
            return value
    raise PortalError(f"Missing GitHub Actions secret: {' or '.join(names[action])}")


def listing(name):
    cache_buster = time.time_ns()
    return request_json(
        f"{PORTAL}/api/mods/{name}?_current_mods_display={cache_buster}",
        allow_missing=True,
    )


def package_info(path):
    if not path.is_file():
        raise PortalError(f"Release ZIP does not exist: {path}")
    try:
        with ZipFile(path) as archive:
            if archive.testzip():
                raise PortalError("Release ZIP contains a corrupt member")
            info_member = f"{path.stem}/info.json"
            changelog_member = f"{path.stem}/changelog.txt"
            info = json.loads(archive.read(info_member).decode("utf-8"))
            changelog = archive.read(changelog_member).decode("utf-8")
    except (OSError, KeyError, ValueError) as error:
        raise PortalError(f"Cannot read release ZIP: {error}") from None

    if info.get("name") != json.loads((ROOT / "info.json").read_text(encoding="utf-8"))["name"]:
        raise PortalError("Release ZIP belongs to a different mod")
    if path.stem != f"{info.get('name')}_{info.get('version')}":
        raise PortalError("Release ZIP filename does not match info.json")
    if changelog.splitlines()[:2] != ["-" * 99, f"Version: {info['version']}"]:
        raise PortalError("Release ZIP changelog does not match info.json")
    return info


def release_status(path, require_key=False):
    info = package_info(path)
    name, version = info["name"], info["version"]
    remote = listing(name)
    if remote is None:
        if require_key:
            key_for("create")
        return "create", info

    releases = remote.get("releases")
    if not isinstance(releases, list):
        raise PortalError("Mod Portal returned no usable release list")

    candidate = version_tuple(version)
    published = []
    expected_sha1 = hashlib.sha1(path.read_bytes()).hexdigest()
    for release in releases:
        if not isinstance(release, dict) or not release.get("version"):
            continue
        remote_version = version_tuple(str(release["version"]))
        published.append(remote_version)
        if release["version"] == version:
            if str(release.get("sha1", "")).lower() != expected_sha1.lower():
                raise PortalError("This version is already published with different ZIP bytes")
            print(f"{name} {version} already exists with identical ZIP bytes")
            return "existing", info

    if published and max(published) > candidate:
        raise PortalError("A newer release is already published")
    if require_key:
        key_for("upload")
    return "upload", info


def details(root=ROOT):
    info = json.loads((root / "info.json").read_text(encoding="utf-8"))
    metadata = json.loads((root / "portal" / "metadata.json").read_text(encoding="utf-8"))
    allowed = {"category", "tags", "license", "homepage", "source_url"}
    if set(metadata) - allowed:
        raise PortalError("Unsupported Mod Portal metadata field")

    fields = [
        ("mod", info["name"]),
        ("title", info["title"]),
        ("summary", info["description"]),
        ("description", (root / "portal" / "description.md").read_text(encoding="utf-8")),
        ("faq", (root / "portal" / "faq.md").read_text(encoding="utf-8")),
    ]
    for name, value in metadata.items():
        if name == "tags":
            fields.extend((name, tag) for tag in value)
        else:
            fields.append((name, value))
    return fields


def upload_url(result):
    url = result.get("upload_url", "")
    parsed = urlparse(url)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        raise PortalError("Mod Portal returned an unsafe upload URL")
    return url


def publish(path):
    status, info = release_status(path, require_key=True)
    if status == "existing":
        return

    initial = status == "create"
    endpoint = "mods/init_publish" if initial else "mods/releases/init_upload"
    api_action = "create" if initial else "upload"
    init = request_json(
        f"{PORTAL}/api/v2/{endpoint}",
        fields=[("mod", info["name"])],
        key=key_for(api_action),
    )

    initial_fields = [
        field for field in details()
        if field[0] in {"description", "category", "license", "source_url"}
    ] if initial else []

    result = request_json(
        upload_url(init),
        fields=initial_fields,
        file=("file", path, "application/zip"),
    )
    if result.get("success") is not True:
        raise PortalError("Mod Portal did not confirm the release upload")

    expected_sha1 = hashlib.sha1(path.read_bytes()).hexdigest()
    for attempt in range(7):
        remote = listing(info["name"])
        for release in remote.get("releases", []) if remote else []:
            if release.get("version") == info["version"]:
                if str(release.get("sha1", "")).lower() != expected_sha1.lower():
                    raise PortalError("Published version has different ZIP bytes")
                print(f"Verified {info['name']} {info['version']} on the Mod Portal")
                return
        if attempt < 6:
            time.sleep(2 ** attempt)

    raise PortalError("Upload was accepted but portal verification is pending; retry using Current")


def check_base(version):
    info = json.loads((ROOT / "info.json").read_text(encoding="utf-8"))
    remote = listing(info["name"])
    if not remote or not remote.get("releases"):
        raise PortalError("No published base release; use the Current retry option or complete first publication")
    latest = max(
        (str(release["version"]) for release in remote["releases"]),
        key=version_tuple,
    )
    if version != latest:
        raise PortalError(
            f"Repository version {version} differs from the published latest version {latest}; "
            "resolve the unfinished release before incrementing"
        )
    return latest


def update_details(apply):
    fields = details()
    if not apply:
        print(json.dumps(fields, indent=2))
        print("Preview only: no Mod Portal changes made")
        return
    result = request_json(
        f"{PORTAL}/api/v2/mods/edit_details",
        fields=fields,
        key=key_for("edit"),
    )
    if result.get("success") is not True:
        raise PortalError("Mod Portal did not confirm the information update")
    print("Mod Portal information updated")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subcommands = parser.add_subparsers(dest="command", required=True)

    preflight = subcommands.add_parser("preflight")
    preflight.add_argument("archive", type=Path)
    preflight.add_argument("--public", action="store_true")

    publish_parser = subcommands.add_parser("publish")
    publish_parser.add_argument("archive", type=Path)

    base = subcommands.add_parser("check-base")
    base.add_argument("version")

    information = subcommands.add_parser("information")
    information.add_argument("--apply", action="store_true")

    args = parser.parse_args()
    try:
        if args.command == "preflight":
            status, _ = release_status(args.archive, require_key=not args.public)
            print(status)
        elif args.command == "publish":
            publish(args.archive)
        elif args.command == "check-base":
            print(check_base(args.version))
        else:
            update_details(args.apply)
    except (PortalError, OSError, ValueError, KeyError) as error:
        parser.exit(1, f"Error: {error}\n")


if __name__ == "__main__":
    main()
