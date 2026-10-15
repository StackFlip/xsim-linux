"""Keep native rebuild inputs pinned without overwriting local modifications."""

import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from tools import prepare_native_server as preparation


class PreparationTests(unittest.TestCase):
    def new_file_fixture(self, root, object_format="sha1"):
        source = root / "source"
        source.mkdir()

        def git(*arguments):
            return subprocess.run(["git", "-C", str(source), *arguments], check=True,
                                  capture_output=True, text=True).stdout

        git("init", "--quiet", "--object-format=" + object_format)
        git("config", "user.name", "Fixture")
        git("config", "user.email", "fixture@example.invalid")
        git("config", "commit.gpgsign", "false")
        (source / "kernel.c").write_text("before\n")
        (source / ".gitignore").write_text("*.ignored\n")
        git("add", ".")
        git("commit", "--quiet", "-m", "Baseline")
        revision = git("rev-parse", "HEAD").strip()
        (source / "kernel.c").write_text("after\n")
        (source / "new.c").write_text("new source\n")
        git("add", ".")
        first = root / "first.patch"
        first.write_text(git("diff", "--cached", "--binary", "HEAD"))
        git("restore", "--staged", ".")
        (source / "kernel.c").write_text("before\n")
        (source / "new.c").unlink()
        return source, git, revision, first

    def test_new_files_repeat_and_preserve_real_index(self):
        with tempfile.TemporaryDirectory() as temporary:
            source, git, revision, first = self.new_file_fixture(Path(temporary))
            index = (source / ".git/index").read_bytes()
            preparation.apply_expected_patches(source, [first])
            preparation.verify_repository(source, revision, defer_untracked_check=True)
            preparation.apply_expected_patches(source, [first], verify_only=True)
            self.assertEqual((source / "new.c").read_text(), "new source\n")
            self.assertEqual((source / ".git/index").read_bytes(), index)
            self.assertEqual(git("diff", "--cached", "--name-only"), "")

    def test_sha256_repository_uses_its_actual_object_format(self):
        with tempfile.TemporaryDirectory() as temporary:
            source, _, _, first = self.new_file_fixture(Path(temporary), "sha256")
            index = (source / ".git/index").read_bytes()
            preparation.apply_expected_patches(source, [first])
            preparation.apply_expected_patches(source, [first], verify_only=True)
            self.assertEqual((source / ".git/index").read_bytes(), index)

    def test_clean_support_repository_preserves_stale_real_index(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source, _, revision, _ = self.new_file_fixture(root)
            source.rename(root / "bootstrap_cmds")
            source = root / "bootstrap_cmds"
            os.utime(source / "kernel.c", ns=(1_000_000_000, 1_000_000_000))
            index = (source / ".git/index").read_bytes()
            with patch.object(preparation, "selected_patches", return_value=[]), \
                    patch.object(preparation, "REPOSITORIES", {"bootstrap_cmds": ("unused", revision)}), \
                    patch.object(preparation, "SUPPORT_FILES", {}):
                preparation.prepare(root, verify_only=True)
            self.assertEqual((source / ".git/index").read_bytes(), index)

    def test_foreign_support_source_rejects_before_darling_patch_advance(self):
        for damage in ("ignored", "tracked"):
            with self.subTest(damage=damage), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                source, _, revision, first = self.new_file_fixture(root)
                source.rename(root / "darlingserver")
                support, _, support_revision, _ = self.new_file_fixture(root)
                support.rename(root / "bootstrap_cmds")
                support = root / "bootstrap_cmds"
                (support / ("extra.ignored" if damage == "ignored" else "kernel.c")).write_text("foreign\n")
                repositories = {"darlingserver": ("unused", revision),
                                "bootstrap_cmds": ("unused", support_revision)}
                indexes = {name: (root / name / ".git/index").read_bytes() for name in repositories}
                with patch.object(preparation, "selected_patches", return_value=[first]), \
                        patch.object(preparation, "REPOSITORIES", repositories), \
                        patch.object(preparation, "SUPPORT_FILES", {}):
                    with self.assertRaises(ValueError):
                        preparation.prepare(root)
                self.assertEqual((root / "darlingserver/kernel.c").read_text(), "before\n")
                for name, expected in indexes.items():
                    self.assertEqual((root / name / ".git/index").read_bytes(), expected)

    def test_raw_content_rejects_changes_hidden_by_filters_or_autocrlf(self):
        for filtered in (False, True):
            with self.subTest(filtered=filtered), tempfile.TemporaryDirectory() as temporary:
                source, git, _, first = self.new_file_fixture(Path(temporary))
                preparation.apply_expected_patches(source, [first])
                if filtered:
                    (source / ".git/info/attributes").write_text("kernel.c filter=normalize\n")
                    git("config", "filter.normalize.clean", "printf 'after\\n'")
                    (source / "kernel.c").write_text("unrecorded\n")
                else:
                    git("config", "core.autocrlf", "true")
                    (source / "kernel.c").write_bytes(b"after\r\n")
                index = (source / ".git/index").read_bytes()
                with self.assertRaisesRegex(ValueError, "local modifications differ"):
                    preparation.apply_expected_patches(source, [first])
                self.assertEqual((source / ".git/index").read_bytes(), index)

    def test_added_file_damage_and_foreign_files_reject_without_index_changes(self):
        for damage in ("missing", "modified", "mode", "foreign", "ignored", "staged"):
            with self.subTest(damage=damage), tempfile.TemporaryDirectory() as temporary:
                source, git, _, first = self.new_file_fixture(Path(temporary))
                preparation.apply_expected_patches(source, [first])
                path = source / "new.c"
                if damage == "missing":
                    path.unlink()
                elif damage == "modified":
                    path.write_text("different\n")
                elif damage == "mode":
                    git("config", "core.fileMode", "false")
                    path.chmod(0o755)
                elif damage in ("foreign", "ignored"):
                    (source / ("extra.ignored" if damage == "ignored" else "extra.c")).write_text("foreign\n")
                else:
                    git("add", "kernel.c")
                index = (source / ".git/index").read_bytes()
                before = (source / "kernel.c").read_bytes()
                with self.assertRaises(ValueError):
                    preparation.apply_expected_patches(source, [first])
                self.assertEqual((source / ".git/index").read_bytes(), index)
                self.assertEqual((source / "kernel.c").read_bytes(), before)

    def test_foreign_untracked_rejected_before_initial_patch(self):
        with tempfile.TemporaryDirectory() as temporary:
            source, _, _, first = self.new_file_fixture(Path(temporary))
            (source / "extra.ignored").write_text("keep\n")
            index = (source / ".git/index").read_bytes()
            with self.assertRaisesRegex(ValueError, "untracked"):
                preparation.apply_expected_patches(source, [first])
            self.assertEqual((source / "kernel.c").read_text(), "before\n")
            self.assertFalse((source / "new.c").exists())
            self.assertEqual((source / ".git/index").read_bytes(), index)

    def test_recorded_patch_cannot_disappear_into_an_earlier_prefix(self):
        with tempfile.TemporaryDirectory() as temporary:
            source, _, _, first = self.new_file_fixture(Path(temporary))
            index = (source / ".git/index").read_bytes()
            with self.assertRaisesRegex(ValueError, "already recorded"):
                preparation.apply_expected_patches(source, [first], minimum_applied=1)
            self.assertEqual((source / ".git/index").read_bytes(), index)

    def test_later_new_file_edits_symlinks_and_deletions_match_exactly(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source, git, _, first = self.new_file_fixture(root)
            preparation.apply_expected_patches(source, [first])
            git("add", ".")
            (source / "new.c").write_text("later content\n")
            (source / "kernel.c").unlink()
            (source / "link.c").symlink_to("new.c")
            git("add", ".")
            combined = git("diff", "--cached", "--binary", "HEAD")
            git("restore", "--staged", ".")
            (source / "new.c").unlink()
            (source / "link.c").unlink()
            (source / "kernel.c").write_text("before\n")
            second = root / "combined.patch"
            second.write_text(combined)
            index = (source / ".git/index").read_bytes()
            preparation.apply_expected_patches(source, [second])
            preparation.apply_expected_patches(source, [second], verify_only=True)
            self.assertFalse((source / "kernel.c").exists())
            self.assertEqual((source / "link.c").readlink(), Path("new.c"))
            (source / "link.c").unlink()
            (source / "link.c").write_text("new.c")
            with self.assertRaisesRegex(ValueError, "local modifications differ"):
                preparation.apply_expected_patches(source, [second], verify_only=True)
            self.assertEqual((source / ".git/index").read_bytes(), index)

    def test_prepare_records_opt_in_order_and_keeps_default_manifest_shape(self):
        for enabled in (False, True):
            with self.subTest(enabled=enabled), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                source, _, revision, first = self.new_file_fixture(root)
                source.rename(root / "darlingserver")
                source = root / "darlingserver"
                index = (source / ".git/index").read_bytes()
                with patch.object(preparation, "selected_patches", return_value=[first]), \
                        patch.object(preparation, "REPOSITORIES", {"darlingserver": ("unused", revision)}), \
                        patch.object(preparation, "SUPPORT_FILES", {}):
                    result = preparation.prepare(root, dormant_server_components=enabled)
                    again = preparation.prepare(root, verify_only=True, dormant_server_components=enabled)
                    self.assertEqual(result, again)
                    self.assertEqual("dormant_server_components" in result, enabled)
                    if enabled:
                        self.assertEqual(result["patch_order"], [first.name])
                        self.assertEqual(result["wrapper_headers_sha256"], {"xsim-task-policy.h": preparation.TASK_POLICY_HEADER_SHA256})
                    else:
                        self.assertEqual(set(result), {"darling_revision", "repositories", "support_sha256", "patches_sha256"})
                    (source / "new.c").unlink()
                    (source / "kernel.c").write_text("before\n")
                    with self.assertRaisesRegex(ValueError, "already recorded"):
                        preparation.prepare(root, dormant_server_components=enabled)
                self.assertEqual((source / ".git/index").read_bytes(), index)

    def test_dormant_selection_is_exact_and_default_off(self):
        self.assertEqual(preparation.selected_patches(), preparation.PATCHES)
        selected = preparation.selected_patches(True)
        self.assertEqual(selected[:len(preparation.PATCHES)], preparation.PATCHES)
        self.assertEqual([p.name for p in selected[len(preparation.PATCHES):]],
                         list(preparation.DORMANT_PATCHES_SHA256))
        with patch.object(preparation, "TASK_POLICY_HEADER_SHA256", "0" * 64):
            with self.assertRaisesRegex(ValueError, "reviewed task policy header"):
                preparation.selected_patches(True)

    def test_off_rejects_on_sources_before_repository_access(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "sources.json").write_text(json.dumps({"dormant_server_components": True, "patches_sha256": {"first.patch": "fixture"}}))
            with patch.object(preparation, "prepare_repository") as repository:
                with self.assertRaisesRegex(ValueError, "OFF mode"):
                    preparation.prepare(root)
                repository.assert_not_called()

    def test_malformed_or_contradictory_manifest_rejects_before_access(self):
        selected = preparation.selected_patches(True)
        hashes = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in selected}
        malformed = [[], {}, {"patches_sha256": []},
                     {"patches_sha256": hashes, "dormant_server_components": "yes"},
                     {"patches_sha256": hashes, "patch_order": list(reversed(hashes))},
                     {"patches_sha256": hashes, "dormant_server_components": True},
                     {"patches_sha256": {"foreign.patch": "0" * 64}}]
        for record in malformed:
            with self.subTest(record=record), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                (root / "sources.json").write_text(json.dumps(record))
                with patch.object(preparation, "prepare_repository") as repository:
                    with self.assertRaises(ValueError):
                        preparation.prepare(root, dormant_server_components=True)
                    repository.assert_not_called()

    def test_off_rejects_on_cache_before_container_access(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "CMakeCache.txt").write_text("XSIM_DORMANT_SERVER_COMPONENTS:BOOL=ON\n")
            with patch.object(preparation, "run") as run:
                with self.assertRaisesRegex(ValueError, "OFF mode"):
                    preparation.build(root, root, "unused", 1, {})
                run.assert_not_called()

    def test_cli_off_cache_refusal_precedes_all_source_and_build_effects(self):
        for existing_source in (False, True):
            with self.subTest(existing_source=existing_source), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                source = root / "source"
                build_dir = root / "build"
                build_dir.mkdir()
                cache = build_dir / "CMakeCache.txt"
                cache.write_bytes(b"XSIM_DORMANT_SERVER_COMPONENTS:BOOL=ON\n")
                if existing_source:
                    source.mkdir()
                    (source / "sentinel").write_bytes(b"preserve source\n")
                before = {str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file()}
                arguments = ["prepare_native_server.py", "--source-root", str(source),
                             "--build-dir", str(build_dir), "--build"]
                with patch("sys.argv", arguments), patch("sys.stderr", new_callable=io.StringIO) as error, \
                        patch.object(preparation, "prepare") as prepare, \
                        patch.object(preparation, "prepare_repository") as repository, \
                        patch.object(preparation, "build") as build, \
                        patch.object(preparation, "run") as run:
                    with self.assertRaises(SystemExit) as exit_status:
                        preparation.main()
                    self.assertEqual(exit_status.exception.code, 1)
                    self.assertIn("OFF mode cannot reuse an ON-configured build cache", error.getvalue())
                    prepare.assert_not_called()
                    repository.assert_not_called()
                    build.assert_not_called()
                    run.assert_not_called()
                self.assertEqual(source.exists(), existing_source)
                self.assertEqual({str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file()}, before)

    def test_build_configuration_and_header_provenance_without_execution(self):
        for enabled in (False, True):
            with self.subTest(enabled=enabled), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                (root / "server").mkdir()
                (root / "server/darlingserver").write_bytes(b"fixture, not executable")
                manifest = {}
                if enabled:
                    manifest = {"dormant_server_components": True,
                                "wrapper_headers_sha256": {"xsim-task-policy.h": preparation.TASK_POLICY_HEADER_SHA256}}

                def fake_run(command, **kwargs):
                    output = '[{"Architecture": "amd64", "Id": "fixture"}]' if command[:3] == ["docker", "image", "inspect"] else "fixture packages"
                    return subprocess.CompletedProcess(command, 0, output, "")

                with patch.object(preparation, "run", side_effect=fake_run) as run:
                    result = preparation.build(root, root, "unused", 1, manifest)
                self.assertIn("-DXSIM_DORMANT_SERVER_COMPONENTS=" + ("ON" if enabled else "OFF"), result["configure_command"])
                self.assertEqual("xsim-task-policy.h" in result["wrapper_headers_sha256"], enabled)
                self.assertEqual(run.call_count, 4)

    def test_recorded_patch_is_repeatable_and_rejects_additional_changes(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "source"
            source.mkdir()

            def git(*arguments):
                return subprocess.run(["git", "-C", str(source), *arguments], check=True,
                                      capture_output=True, text=True).stdout

            git("init", "--quiet")
            git("config", "user.name", "Fixture")
            git("config", "user.email", "fixture@example.invalid")
            git("config", "commit.gpgsign", "false")
            (source / "kernel.c").write_text("before\n")
            git("add", "kernel.c")
            git("commit", "--quiet", "-m", "Baseline")
            revision = git("rev-parse", "HEAD").strip()
            (source / "kernel.c").write_text("after\n")
            recorded = root / "fix.patch"
            recorded.write_text(git("diff", "--binary", "HEAD"))
            git("add", "kernel.c")
            (source / "kernel.c").write_text("after\nsecond patch\n")
            second = root / "second.patch"
            second.write_text(git("diff", "--binary"))
            git("restore", "--staged", "kernel.c")
            (source / "kernel.c").write_text("before\n")

            preparation.verify_repository(source, revision)
            preparation.apply_expected_patches(source, [recorded])
            preparation.apply_expected_patches(source, [recorded, second])
            preparation.apply_expected_patches(source, [recorded, second], verify_only=True)
            self.assertEqual((source / "kernel.c").read_text(), "after\nsecond patch\n")
            (source / "kernel.c").write_text("after\nunrecorded change\n")
            with self.assertRaisesRegex(ValueError, "local modifications differ"):
                preparation.apply_expected_patches(source, [recorded, second])
            self.assertIn("unrecorded change", (source / "kernel.c").read_text())
            with self.assertRaisesRegex(ValueError, "expected revision"):
                preparation.verify_repository(source, "0" * 40)

    def test_support_hash_failure_preserves_existing_file_and_does_not_fetch(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            file = root / "support.c"
            file.write_bytes(b"local modification")
            expected = hashlib.sha256(b"official source").hexdigest()
            with patch.object(preparation, "SUPPORT_FILES", {"support.c": expected}), \
                    patch.object(preparation.urllib.request, "urlopen") as request:
                with self.assertRaisesRegex(ValueError, "SHA-256 differs"):
                    preparation.prepare_support(root)
                request.assert_not_called()
            self.assertEqual(file.read_bytes(), b"local modification")


if __name__ == "__main__":
    unittest.main()
