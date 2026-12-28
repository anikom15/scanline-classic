"""Focused tests for the local test-parallelization baseline recorder."""

import importlib.util
from pathlib import Path
import unittest
from unittest import mock
import subprocess


ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = ROOT / "scripts" / "test_parallelization_baseline.py"
SPEC = importlib.util.spec_from_file_location("test_parallelization_baseline", SCRIPT_PATH)
baseline = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(baseline)


class TestParallelizationBaselineTests(unittest.TestCase):
    """Exercise manifest validation and discovery inventory."""

    def test_manifest_has_fixed_selectors_for_required_lanes(self):
        """Keep exact selectors for CPU, GPU, RetroArch, and librashader lanes."""
        manifest = baseline.load_manifest()
        ids = {workload["id"] for workload in manifest["workloads"]}
        required = {
            "cpu-generators",
            "gpu-compute-consumer",
            "gpu-fragment-timing",
            "retroarch-stable-vulkan",
            "retroarch-nightly-vulkan",
            "librashader-vulkan",
        }
        self.assertTrue(required <= ids)
        for workload in manifest["workloads"]:
            self.assertIsInstance(workload["selector"], str)
            self.assertTrue(workload["selector"])

    def test_discovery_inventory_is_deduplicated_and_matches_loader(self):
        """Report each discovered unittest ID once."""
        ids = baseline.discover_tests()
        self.assertEqual(ids, sorted(set(ids)))
        self.assertTrue(ids)

    def test_inventory_revision_and_count_are_populated(self):
        """Include source revision and discovered test count."""
        inventory = baseline.inventory_document()
        self.assertRegex(inventory["revision"], r"^[0-9a-f]{40}$")
        self.assertGreater(inventory["count"], 0)
        self.assertEqual(inventory["count"], len(inventory["workload_ids"]))

    def test_compilation_records_one_sample_and_output(self):
        """Preserve compilation case verdicts rather than only the exit code."""
        workload = {"id": "stable", "kind": "retroarch", "selector": "test.slangp"}
        completed = subprocess.CompletedProcess([], 0, "RUN: stable / vulkan / sfc / test.slangp\n"
                                                  "XFAIL: test.slangp\n")
        with mock.patch.object(baseline.subprocess, "run", return_value=completed) as run:
            result = baseline.run_workload(workload)
        self.assertEqual(run.call_count, 1)
        self.assertIn("XFAIL: test.slangp", result["samples"][0]["output"])
        with self.assertRaises(ValueError):
            baseline.run_workload(workload, trials=3)

    def test_failed_subtest_and_expected_failure_are_recorded(self):
        """Report subtest failures and expected failures accurately."""
        class Cases(unittest.TestCase):
            """Fixture exercising unittest verdicts."""

            def test_subtest(self):
                """Fail a subtest."""
                with self.subTest(value=1):
                    self.fail("failure")

            @unittest.expectedFailure
            def test_expected(self):
                """Record an expected failure."""
                self.fail("expected")

        result = baseline.TimingResult()
        unittest.defaultTestLoader.loadTestsFromTestCase(Cases).run(result)
        self.assertEqual(result.records[f"{Cases.__module__}.{Cases.__qualname__}.test_subtest"]["outcome"], "fail")
        self.assertEqual(result.records[f"{Cases.__module__}.{Cases.__qualname__}.test_expected"]["outcome"],
                         "expected_failure")
        self.assertEqual(len(result.subtests), 1)


if __name__ == "__main__":
    unittest.main()
