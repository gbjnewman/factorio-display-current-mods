#!/usr/bin/env python3
"""Run Current Mods Display integration tests inside the official Factorio headless engine."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MOD_NAME = "factorio-display-current-mods"
TEST_MOD_NAME = "factorio-display-current-mods-tests"
TEST_MOD_VERSION = "1.0.0"

# Pin the current stable Factorio release and verify the download before use.
FACTORIO_VERSION = "2.1.25"
FACTORIO_ARCHIVE_SHA256 = (
    "78da2f5aa99e9e0af7586d6bf82c04aae91165d53036720dabb26e855688f3ae"
)
FACTORIO_DOWNLOAD_URL = (
    f"https://factorio.com/get-download/{FACTORIO_VERSION}/headless/linux64"
)


def fail(message: str) -> None:
    raise RuntimeError(message)


def download_factorio(archive_path: Path) -> None:
    request = urllib.request.Request(
        FACTORIO_DOWNLOAD_URL,
        headers={"User-Agent": "current-mods-display-ci"},
    )
    print(f"Downloading official Factorio {FACTORIO_VERSION} headless server...")
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            with archive_path.open("wb") as archive_file:
                shutil.copyfileobj(response, archive_file)
    except (OSError, urllib.error.URLError) as error:
        fail(f"Could not download Factorio headless server: {error}")

    digest = hashlib.sha256(archive_path.read_bytes()).hexdigest()
    if digest != FACTORIO_ARCHIVE_SHA256:
        fail(
            "Factorio headless archive SHA-256 mismatch: "
            f"expected {FACTORIO_ARCHIVE_SHA256}, got {digest}"
        )
    print("PASS: official Factorio archive checksum")


def run(package_dir: Path) -> int:
    default_work_dir = Path(tempfile.gettempdir()) / "factorio-display-current-mods-runtime-tests"
    work_dir = Path(os.environ.get("FACTORIO_TEST_WORKDIR", default_work_dir)).resolve()
    if work_dir.name != "factorio-display-current-mods-runtime-tests":
        fail(
            "FACTORIO_TEST_WORKDIR must name a dedicated "
            "'factorio-display-current-mods-runtime-tests' directory"
        )
    if work_dir == ROOT or work_dir == Path.home():
        fail("Refusing to use a repository or home directory as the test work directory")

    packages = sorted(package_dir.resolve().glob(f"{MOD_NAME}_*.zip"))
    if len(packages) != 1:
        fail(f"Expected exactly one release ZIP in {package_dir}, found {len(packages)}")
    package_path = packages[0]

    if work_dir.exists():
        shutil.rmtree(work_dir)

    install_dir = work_dir / "install"
    mods_dir = work_dir / "mods"
    factorio_home = work_dir / "home"
    archive_path = work_dir / f"factorio-headless-{FACTORIO_VERSION}.tar.xz"
    log_path = factorio_home / ".factorio" / "factorio-current.log"

    install_dir.mkdir(parents=True)
    mods_dir.mkdir(parents=True)
    factorio_home.mkdir(parents=True)

    download_factorio(archive_path)
    print("Extracting Factorio...")
    subprocess.run(
        ["tar", "-xJf", str(archive_path), "-C", str(install_dir)],
        check=True,
        timeout=60,
    )

    factorio_bin = install_dir / "factorio" / "bin" / "x64" / "factorio"
    if not factorio_bin.is_file():
        fail(f"Factorio executable not found: {factorio_bin}")

    version_result = subprocess.run(
        [str(factorio_bin), "--version"],
        cwd=install_dir,
        capture_output=True,
        text=True,
        errors="replace",
        timeout=30,
        check=True,
    )
    version_output = version_result.stdout + version_result.stderr
    if FACTORIO_VERSION not in version_output:
        fail(f"Unexpected Factorio version output: {version_output.strip()}")
    print(f"PASS: Factorio {FACTORIO_VERSION} executable")

    with zipfile.ZipFile(package_path) as package:
        bad_member = package.testzip()
        if bad_member:
            fail(f"Release ZIP contains a corrupt member: {bad_member}")
        package.extractall(mods_dir)

    test_mod_source = ROOT / "tests" / TEST_MOD_NAME
    test_mod_destination = mods_dir / f"{TEST_MOD_NAME}_{TEST_MOD_VERSION}"
    if not test_mod_source.is_dir():
        fail(f"Runtime test mod not found: {test_mod_source}")
    shutil.copytree(test_mod_source, test_mod_destination)

    mod_list = {
        "mods": [
            {"name": "base", "enabled": True},
            {"name": MOD_NAME, "enabled": True},
            {"name": TEST_MOD_NAME, "enabled": True},
        ]
    }
    (mods_dir / "mod-list.json").write_text(
        json.dumps(mod_list, indent=2) + "\n",
        encoding="utf-8",
    )

    environment = os.environ.copy()
    environment["HOME"] = str(factorio_home)
    environment["XDG_CONFIG_HOME"] = str(factorio_home / ".config")

    command = [
        str(factorio_bin),
        "--mod-directory",
        str(mods_dir),
        "--test-scenario",
        f"{TEST_MOD_NAME}/runtime-tests",
        "--test-ticks",
        "300",
        "--no-log-rotation",
        "--verbose",
    ]

    print(f"Running {package_path.name} inside Factorio's headless runtime...")
    try:
        result = subprocess.run(
            command,
            cwd=install_dir,
            env=environment,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=180,
        )
    except subprocess.TimeoutExpired as error:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        timeout_output = (error.stdout or "") + (error.stderr or "")
        if isinstance(timeout_output, bytes):
            timeout_output = timeout_output.decode("utf-8", errors="replace")
        log_path.write_text(timeout_output, encoding="utf-8")
        fail("Factorio runtime test exceeded the 180-second timeout")

    runtime_log = (result.stdout or "") + (result.stderr or "")
    log_path.parent.mkdir(parents=True, exist_ok=True)
    log_path.write_text(runtime_log, encoding="utf-8")

    if result.returncode != 0:
        print("--- Factorio runtime output ---", file=sys.stderr)
        print(runtime_log, file=sys.stderr)
        fail(f"Factorio runtime tests exited with status {result.returncode}")

    markers = [
        line for line in runtime_log.splitlines()
        if "[FCM-TEST]" in line or "[Current Mods Display performance]" in line
    ]
    print("\n".join(markers))

    if "[FCM-TEST] PASS:" not in runtime_log:
        print("--- Factorio runtime log ---", file=sys.stderr)
        print(runtime_log, file=sys.stderr)
        fail("Factorio exited without the runtime test success marker")
    if "[Current Mods Display performance]" not in runtime_log:
        fail("Runtime tests did not produce the expected performance measurement")

    print("PASS: Factorio headless runtime tests")
    print(f"Runtime log: {log_path}")
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package-dir", type=Path, default=ROOT / "dist")
    args = parser.parse_args()
    return run(args.package_dir)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, RuntimeError, subprocess.SubprocessError, zipfile.BadZipFile) as error:
        print(f"FAIL: {error}", file=sys.stderr)
        raise SystemExit(1)
