"""Tests for the evidence collection and archive script."""

import contextlib
import importlib.util
import io
import json
import os
import shutil
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).resolve().parents[1] / "evidence" / "archive.py"
SPEC = importlib.util.spec_from_file_location("evidence_archive", SCRIPT)
archive = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(archive)


class EvidenceArchiveTests(unittest.TestCase):
    """Test collection, packing and restoring in a temporary tree."""

    def setUp(self):
        """Create sources and point the script at a temporary directory."""
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        self.var = root / "var"
        self.evidence = root / "evidence"
        self.zip = root / "evidence-archive.zip"
        (self.var / "run" / "__pycache__").mkdir(parents=True)
        self.evidence.mkdir()
        (self.var / "run" / "result.log").write_bytes(b"result\r\n")
        (self.var / "run" / "__pycache__" / "x.pyc").write_bytes(b"cache")
        (self.var / "single.json").write_bytes(b"{}")
        self.list_sources(["run", "single.json"])
        patch = mock.patch.multiple(
            archive, EVIDENCE=self.evidence,
            MANIFEST=self.evidence / "MANIFEST.sha256",
            ARCHIVE_HASH=self.evidence / "ARCHIVE.sha256")
        patch.start()
        self.addCleanup(patch.stop)

    def list_sources(self, paths):
        """Write sources.json with the given var-relative paths."""
        (self.evidence / "sources.json").write_text(
            json.dumps({"topic": paths}), encoding="utf-8")

    def run_command(self, *arguments):
        """Run the script quietly and return its exit status."""
        output = io.StringIO()
        with contextlib.redirect_stdout(output), \
                contextlib.redirect_stderr(output):
            return archive.main([str(a) for a in arguments])

    def collect_and_pack(self):
        """Collect the sources and pack them."""
        self.assertEqual(self.run_command("collect", "--source", self.var), 0)
        self.run_command("pack", "--archive", self.zip)

    def restore(self, destination, *extra):
        """Restore the test archive into destination."""
        self.run_command("restore", "--archive", self.zip,
                         "--dest", destination, *extra)

    def test_round_trip_preserves_bytes_and_skips_caches(self):
        """Restored files match the sources, without caches."""
        self.collect_and_pack()
        destination = self.evidence.parent / "restored"
        self.restore(destination)
        restored = {p.relative_to(destination).as_posix(): p.read_bytes()
                    for p in destination.rglob("*") if p.is_file()}
        self.assertEqual(restored, {"topic/run/result.log": b"result\r\n",
                                    "topic/single.json": b"{}"})

    def test_pack_is_reproducible_despite_timestamps(self):
        """File timestamps do not change the archive bytes."""
        self.collect_and_pack()
        first = self.zip.read_bytes()
        os.utime(self.evidence / "topic" / "single.json", (2e9, 2e9))
        self.run_command("pack", "--archive", self.zip)
        self.assertEqual(self.zip.read_bytes(), first)

    def test_changed_file_is_reported_not_packed_and_needs_force(self):
        """A changed file is only overwritten on request."""
        self.collect_and_pack()
        target = self.evidence / "topic" / "single.json"
        target.write_bytes(b"edited")
        self.assertEqual(self.run_command("verify"), 1)
        with self.assertRaisesRegex(SystemExit, "refusing to pack"):
            self.run_command("pack", "--archive", self.zip)
        with self.assertRaisesRegex(SystemExit, "--force"):
            self.restore(self.evidence)
        self.assertEqual(target.read_bytes(), b"edited")
        self.restore(self.evidence, "--force")
        self.assertEqual(target.read_bytes(), b"{}")

    def test_altered_archive_is_rejected_before_extraction(self):
        """A wrong archive hash stops the restore."""
        self.collect_and_pack()
        with zipfile.ZipFile(self.zip, "a") as stream:
            stream.writestr("extra", b"")
        destination = self.evidence.parent / "restored"
        with self.assertRaisesRegex(SystemExit, "archive hash mismatch"):
            self.restore(destination)
        self.assertFalse(destination.exists())

    def test_manifest_path_outside_destination_is_rejected(self):
        """Manifest entries cannot escape the destination."""
        self.collect_and_pack()
        archive.MANIFEST.write_text(f"{'0' * 64}  ../escape\n",
                                    encoding="utf-8")
        with self.assertRaisesRegex(SystemExit, "unsafe manifest path"):
            self.restore(self.evidence.parent / "restored")

    def test_empty_source_fails_collection(self):
        """A source without files is an error."""
        (self.var / "empty").mkdir()
        self.list_sources(["empty", "single.json"])
        self.assertEqual(self.run_command("collect", "--source", self.var), 1)

    def test_unreadable_source_is_not_treated_as_empty(self):
        """Read errors are surfaced."""
        with mock.patch("os.scandir", side_effect=PermissionError("denied")):
            with self.assertRaisesRegex(SystemExit, "cannot read source"):
                self.run_command("collect", "--source", self.var)


    def manifest(self):
        """Return the manifest text."""
        return (self.evidence / "MANIFEST.sha256").read_text(encoding="utf-8")

    def collect(self):
        """Run collection and return its exit status."""
        return self.run_command("collect", "--source", self.var)

    def test_purged_sources_keep_their_evidence(self):
        """A file or directory purged from var stays collected."""
        self.assertEqual(self.collect(), 0)
        before = self.manifest()
        shutil.rmtree(self.var / "run")
        (self.var / "single.json").unlink()
        self.assertEqual(self.collect(), 0)
        self.assertEqual(self.manifest(), before)

    def test_partly_purged_directory_keeps_every_file(self):
        """Files purged from a remaining directory are not dropped."""
        (self.var / "run" / "other.log").write_bytes(b"other")
        self.assertEqual(self.collect(), 0)
        before = self.manifest()
        (self.var / "run" / "result.log").unlink()
        self.assertEqual(self.collect(), 0)
        self.assertEqual(self.manifest(), before)

    def test_new_source_is_collected_after_a_purge(self):
        """Purged sources do not block collecting new ones."""
        self.assertEqual(self.collect(), 0)
        shutil.rmtree(self.var / "run")
        (self.var / "new.log").write_bytes(b"new")
        self.list_sources(["run", "single.json", "new.log"])
        self.assertEqual(self.collect(), 0)
        self.assertIn("topic/new.log", self.manifest())
        self.assertIn("topic/run/result.log", self.manifest())

    def test_damaged_evidence_of_a_purged_source_is_not_rehashed(self):
        """A changed or lost evidence copy stops collection."""
        self.assertEqual(self.collect(), 0)
        before = self.manifest()
        (self.var / "single.json").unlink()
        target = self.evidence / "topic" / "single.json"
        target.write_bytes(b"edited")
        with self.assertRaisesRegex(SystemExit, "changed in evidence"):
            self.collect()
        target.unlink()
        with self.assertRaisesRegex(SystemExit, "missing from evidence"):
            self.collect()
        self.assertEqual(self.manifest(), before)

    def test_wrong_source_directory_is_an_error(self):
        """A mistyped source is not treated as a purge."""
        self.assertEqual(self.collect(), 0)
        with self.assertRaisesRegex(SystemExit, "source directory not found"):
            self.run_command("collect", "--source", self.var / "typo")

    def test_source_that_was_never_collected_is_an_error(self):
        """A listed source found in neither place fails."""
        self.list_sources(["absent"])
        with self.assertRaisesRegex(SystemExit, "missing source"):
            self.collect()

if __name__ == "__main__":
    unittest.main()
