import contextlib
import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

import github_release
import mod_portal
import package_mod
import prepare_release


MOD_NAME = "factorio-display-current-mods"
SEPARATOR = "-" * 99


def write_project(root, version="0.1.0"):
    (root / "locale" / "en").mkdir(parents=True)
    (root / "graphics" / "shortcut").mkdir(parents=True)
    (root / "info.json").write_text(json.dumps({
        "name": MOD_NAME,
        "version": version,
        "title": "Current Mods Display",
        "author": "pybren",
        "description": "A scrolling list of active mods.",
        "dependencies": ["base >= 2.1.2"],
        "factorio_version": "2.1",
    }), encoding="utf-8")
    (root / "changelog.txt").write_text(
        f"{SEPARATOR}\nVersion: {version}\nDate: 04. 12. 2026\n\n"
        "  Features:\n    - Display active mods.\n",
        encoding="utf-8",
    )
    for name in ("control.lua", "constants.lua", "data.lua", "settings.lua"):
        (root / name).write_text("-- test fixture\n", encoding="utf-8")
    (root / "LICENSE").write_text("MIT\n", encoding="utf-8")
    (root / "thumbnail.png").write_bytes(b"thumbnail")
    (root / "locale" / "en" / "default.cfg").write_text("[test]\nkey=value\n", encoding="utf-8")
    (root / "graphics" / "shortcut" / "icon.png").write_bytes(b"icon")


def make_archive(directory, version="0.1.0"):
    path = Path(directory) / f"{MOD_NAME}_{version}.zip"
    with ZipFile(path, "w") as archive:
        root = f"{MOD_NAME}_{version}"
        archive.writestr(
            f"{root}/info.json",
            json.dumps({"name": MOD_NAME, "version": version}),
        )
        archive.writestr(
            f"{root}/changelog.txt",
            f"{SEPARATOR}\nVersion: {version}\nDate: 04. 12. 2026\n",
        )
    return path


class VersionTests(unittest.TestCase):
    def test_version_increments(self):
        self.assertEqual(prepare_release.next_version("0.1.0", "patch"), "0.1.1")
        self.assertEqual(prepare_release.next_version("0.1.9", "minor"), "0.2.0")
        self.assertEqual(prepare_release.next_version("0.9.9", "major"), "1.0.0")
        self.assertEqual(prepare_release.next_version("0.1.0", "current"), "0.1.0")

    def test_invalid_version_is_rejected(self):
        with self.assertRaises(ValueError):
            prepare_release.version_tuple("1.2")


class PrepareReleaseTests(unittest.TestCase):
    def test_patch_uses_relevant_git_history_and_updates_both_files(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            write_project(root)
            (root / "README.md").write_text("Initial readme\n", encoding="utf-8")
            subprocess.run(["git", "init"], cwd=root, check=True, capture_output=True)
            subprocess.run(["git", "config", "user.name", "Test"], cwd=root, check=True)
            subprocess.run(["git", "config", "user.email", "test@example.invalid"], cwd=root, check=True)
            subprocess.run(["git", "add", "."], cwd=root, check=True)
            subprocess.run(["git", "commit", "-m", "Initial implementation"], cwd=root, check=True, capture_output=True)
            subprocess.run(["git", "tag", "v0.1.0"], cwd=root, check=True)
            (root / "control.lua").write_text("-- add scroll speed control\n", encoding="utf-8")
            subprocess.run(["git", "add", "control.lua"], cwd=root, check=True)
            subprocess.run(["git", "commit", "-m", "Add scroll speed control"], cwd=root, check=True, capture_output=True)

            version = prepare_release.prepare(root, "patch", "", "2026-12-04")
            self.assertEqual(version, "0.1.1")
            info = json.loads((root / "info.json").read_text(encoding="utf-8"))
            self.assertEqual(info["version"], "0.1.1")
            changelog = (root / "changelog.txt").read_text(encoding="utf-8")
            self.assertIn("Version: 0.1.1", changelog)
            self.assertIn("    - Add scroll speed control", changelog)

    def test_explicit_notes_override_git_history(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            write_project(root)
            (root / "release-notes.txt").write_text("Queued note\n", encoding="utf-8")
            subprocess.run(["git", "init"], cwd=root, check=True, capture_output=True)
            subprocess.run(["git", "config", "user.name", "Test"], cwd=root, check=True)
            subprocess.run(["git", "config", "user.email", "test@example.invalid"], cwd=root, check=True)
            subprocess.run(["git", "add", "."], cwd=root, check=True)
            subprocess.run(["git", "commit", "-m", "Initial"], cwd=root, check=True, capture_output=True)
            subprocess.run(["git", "tag", "v0.1.0"], cwd=root, check=True)

            prepare_release.prepare(root, "patch", "Player-facing change", "2026-12-04")
            changelog = (root / "changelog.txt").read_text(encoding="utf-8")
            self.assertIn("    - Player-facing change", changelog)
            self.assertNotIn("Queued note", changelog)

    def test_queued_notes_are_used_when_no_explicit_notes_are_given(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            write_project(root)
            (root / "release-notes.txt").write_text("Queued player-facing change\n", encoding="utf-8")
            subprocess.run(["git", "init"], cwd=root, check=True, capture_output=True)
            subprocess.run(["git", "config", "user.name", "Test"], cwd=root, check=True)
            subprocess.run(["git", "config", "user.email", "test@example.invalid"], cwd=root, check=True)
            subprocess.run(["git", "add", "."], cwd=root, check=True)
            subprocess.run(["git", "commit", "-m", "Initial"], cwd=root, check=True, capture_output=True)
            subprocess.run(["git", "tag", "v0.1.0"], cwd=root, check=True)

            prepare_release.prepare(root, "patch", "", "2026-12-04")
            changelog = (root / "changelog.txt").read_text(encoding="utf-8")
            self.assertIn("    - Queued player-facing change", changelog)

    def test_current_mode_does_not_modify_release_files(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            write_project(root)
            original = (root / "changelog.txt").read_text(encoding="utf-8")
            self.assertEqual(
                prepare_release.prepare(root, "current", "", "2026-12-04"),
                "0.1.0",
            )
            self.assertEqual((root / "changelog.txt").read_text(encoding="utf-8"), original)


class PackageTests(unittest.TestCase):
    def test_build_is_complete_and_verifiable(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            write_project(root)
            with contextlib.redirect_stdout(io.StringIO()):
                archive = package_mod.build(root)
                package_mod.verify(root, archive)

            with ZipFile(archive) as package:
                names = set(package.namelist())
                self.assertIn(f"{MOD_NAME}_0.1.0/info.json", names)
                self.assertIn(f"{MOD_NAME}_0.1.0/graphics/shortcut/icon.png", names)
                self.assertNotIn(f"{MOD_NAME}_0.1.0/tests/test_release.py", names)

            (root / "graphics" / "shortcut" / "icon.png").write_bytes(b"changed")
            with self.assertRaises(ValueError):
                package_mod.verify(root, archive)


class PortalMetadataTests(unittest.TestCase):
    def test_mod_is_classified_as_a_factorio_utility(self):
        metadata = json.loads(
            (Path(__file__).resolve().parents[1] / "portal" / "metadata.json")
            .read_text(encoding="utf-8")
        )
        self.assertEqual(metadata["category"], "utilities")
        self.assertNotIn("tags", metadata)


class PortalTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.archive = make_archive(self.temp.name)
        self.sha1 = hashlib.sha1(self.archive.read_bytes()).hexdigest()

    def test_first_publication_is_detected_without_credentials(self):
        with patch.object(mod_portal, "listing", return_value=None):
            status, _ = mod_portal.release_status(self.archive, require_key=False)
        self.assertEqual(status, "create")

    def test_first_publication_requires_create_key(self):
        with patch.object(mod_portal, "listing", return_value=None), patch.dict(os.environ, {}, clear=True):
            with self.assertRaisesRegex(mod_portal.PortalError, "FACTORIO_MOD_PUBLISH_API_KEY"):
                mod_portal.release_status(self.archive, require_key=True)

    def test_existing_listing_requires_upload_for_new_version(self):
        remote = {"releases": [{"version": "0.0.9", "sha1": "older"}]}
        with patch.object(mod_portal, "listing", return_value=remote):
            status, _ = mod_portal.release_status(self.archive, require_key=False)
        self.assertEqual(status, "upload")

    def test_identical_release_is_idempotent(self):
        remote = {"releases": [{"version": "0.1.0", "sha1": self.sha1}]}
        with patch.object(mod_portal, "listing", return_value=remote), contextlib.redirect_stdout(io.StringIO()):
            status, _ = mod_portal.release_status(self.archive, require_key=False)
        self.assertEqual(status, "existing")

    def test_different_bytes_for_same_version_are_rejected(self):
        remote = {"releases": [{"version": "0.1.0", "sha1": "different"}]}
        with patch.object(mod_portal, "listing", return_value=remote):
            with self.assertRaisesRegex(mod_portal.PortalError, "different ZIP bytes"):
                mod_portal.release_status(self.archive, require_key=False)

    def test_newer_portal_release_is_rejected(self):
        remote = {"releases": [{"version": "0.1.1", "sha1": "newer"}]}
        with patch.object(mod_portal, "listing", return_value=remote):
            with self.assertRaisesRegex(mod_portal.PortalError, "newer release"):
                mod_portal.release_status(self.archive, require_key=False)

    def test_upload_url_requires_https_and_no_embedded_credentials(self):
        with self.assertRaisesRegex(mod_portal.PortalError, "unsafe"):
            mod_portal.upload_url({"upload_url": "http://example.invalid/upload"})
        with self.assertRaisesRegex(mod_portal.PortalError, "unsafe"):
            mod_portal.upload_url({"upload_url": "https://user:pass@example.invalid/upload"})
        self.assertEqual(
            mod_portal.upload_url({"upload_url": "https://uploads.example.invalid/signed"}),
            "https://uploads.example.invalid/signed",
        )


class GitHubReleaseTests(unittest.TestCase):
    def test_release_asset_is_verified_by_digest(self):
        with tempfile.TemporaryDirectory() as directory:
            archive = Path(directory) / "release.zip"
            archive.write_bytes(b"release bytes")
            digest = "sha256:" + hashlib.sha256(archive.read_bytes()).hexdigest()
            release = {"draft": False, "assets": [{"name": archive.name, "digest": digest}]}
            self.assertEqual(github_release.asset_status(archive, None), "missing")
            self.assertEqual(github_release.asset_status(archive, {"assets": []}), "missing")
            self.assertEqual(github_release.asset_status(archive, release), "existing")
            release["assets"][0]["digest"] = "sha256:wrong"
            with self.assertRaisesRegex(ValueError, "different or unverifiable"):
                github_release.asset_status(archive, release)

    def test_draft_release_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            archive = Path(directory) / "release.zip"
            archive.write_bytes(b"release bytes")
            with self.assertRaisesRegex(ValueError, "draft"):
                github_release.asset_status(archive, {"draft": True, "assets": []})


if __name__ == "__main__":
    unittest.main()
