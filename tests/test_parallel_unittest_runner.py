"""Regression tests for the bounded local unittest runner."""

import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import textwrap
import time
import unittest
from unittest.mock import patch

from scripts.run_unittests import default_worker_count


ROOT = Path(__file__).resolve().parents[1]
RUNNER = ROOT / "scripts" / "run_unittests.py"


class ParallelUnittestRunnerTests(unittest.TestCase):
    """Exercise process scheduling, fixtures, and result propagation."""

    def run_fixture(self, source, *arguments, timeout=30):
        """Run an isolated temporary test module through the real CLI."""
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            (path / "test_fixture.py").write_text(textwrap.dedent(source), encoding="utf-8")
            try:
                return subprocess.run(
                    [sys.executable, str(RUNNER), "-s", str(path), *arguments],
                    cwd=ROOT, capture_output=True, text=True, timeout=timeout,
                )
            except subprocess.TimeoutExpired as exc:
                output = (exc.stdout or b"").decode("utf-8", errors="replace")
                errors = (exc.stderr or b"").decode("utf-8", errors="replace")
                self.fail(f"Fixture timed out after {timeout}s:\n{output}{errors}")

    def assert_process_exited(self, pid):
        """Check that an owned subprocess is no longer running."""
        if sys.platform != "win32":
            state = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)],
                                   capture_output=True, text=True, check=False)
            self.assertTrue(not state.stdout.strip() or state.stdout.strip().startswith("Z"),
                            f"Owned process {pid} is still running: {state.stdout.strip()}")
            return
        import ctypes
        from ctypes import wintypes

        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
        kernel.OpenProcess.restype = wintypes.HANDLE
        kernel.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
        kernel.WaitForSingleObject.restype = wintypes.DWORD
        kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
        handle = kernel.OpenProcess(0x100000, False, pid)
        if handle:
            try:
                self.assertEqual(kernel.WaitForSingleObject(handle, 0), 0,
                                 f"Owned process {pid} is still running")
            finally:
                kernel.CloseHandle(handle)
        else:
            self.assertEqual(ctypes.get_last_error(), 87)

    def wait_for_file(self, path):
        """Wait for a spawned fixture to publish its PID."""
        deadline = time.monotonic() + 15
        while True:
            if path.is_file():
                value = path.read_text(encoding="utf-8")
                if value:
                    return int(value)
            if time.monotonic() >= deadline:
                self.fail(f"Timed out waiting for {path}")
            time.sleep(0.02)

    def test_bounded_units_and_fixtures(self):
        """Run class fixtures once and never exceed the configured worker bound."""
        with patch.dict(os.environ, {"SCANLINE_VULKAN_TESTS": "0"}):
            self.assertEqual(default_worker_count(), 3)
        with patch.dict(os.environ, {"SCANLINE_VULKAN_TESTS": "1"}):
            self.assertEqual(default_worker_count(), 6)
        with tempfile.TemporaryDirectory() as directory:
            event_path = Path(directory) / "events"
            source = f"""
                import os, time, unittest
                from pathlib import Path
                events = Path({str(event_path)!r})
                def record(name, event):
                    with events.with_name(events.name + name).open('a') as f:
                        f.write(f'{{time.monotonic_ns()}} {{event}} {{name}}\\n')
                class A(unittest.TestCase):
                    @classmethod
                    def setUpClass(cls):
                        record('A', 'setup')
                    def test_one(self):
                        record('A', 'start')
                        time.sleep(0.3)
                        record('A', 'end')
                    def test_two(self): pass
                class B(unittest.TestCase):
                    def test_one(self):
                        record('B', 'start')
                        time.sleep(0.3)
                        record('B', 'end')
                class C(unittest.TestCase):
                    def test_one(self):
                        record('C', 'start')
                        time.sleep(0.3)
                        record('C', 'end')
            """
            completed = self.run_fixture(source, "-j", "2")
            self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
            events = []
            for name in "ABC":
                for line in event_path.with_name(event_path.name + name).read_text(encoding="utf-8").splitlines():
                    timestamp, event, case = line.split()
                    events.append((int(timestamp), f"{event} {case}"))
            events = [event for _, event in sorted(events)]
            self.assertEqual(events.count("setup A"), 1)
            active = maximum = 0
            for event in events:
                if event.startswith("start"):
                    active += 1
                    maximum = max(maximum, active)
                elif event.startswith("end"):
                    active -= 1
            self.assertEqual(active, 0)
            self.assertEqual(maximum, 2)
            self.assertIn("Ran 4 tests", completed.stdout)

    def test_module_fixtures_are_not_duplicated(self):
        """Preserve module fixtures when multiple classes are selected."""
        completed = self.run_fixture("""
            import unittest
            state = []
            def setUpModule(): state.append('setup')
            def tearDownModule():
                if state != ['setup', 'A', 'B']: raise AssertionError(state)
            class A(unittest.TestCase):
                def test_a(self): state.append('A')
            class B(unittest.TestCase):
                def test_b(self): state.append('B')
        """, "-j", "2")
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        self.assertIn("1/1 units", completed.stdout)

    def test_failure_subtests_skips_and_verbose_output(self):
        """Keep failure and subtest diagnostics while suppressing successful noise."""
        source = """
            import subprocess, sys, unittest
            print('noisy import')
            subprocess.run([sys.executable, '-c', "print('noisy import child')"], check=True)
            class A(unittest.TestCase):
                def test_output(self):
                    print('noisy success')
                    subprocess.run([sys.executable, '-c', "print('noisy child')"], check=True)
                @unittest.skip('not available')
                def test_skip(self): pass
                def test_subtest(self):
                    with self.subTest(value=42): self.fail('broken')
        """
        completed = self.run_fixture(source, "-j", "1")
        self.assertNotEqual(completed.returncode, 0)
        self.assertIn("value=42", completed.stdout)
        self.assertIn("broken", completed.stdout)
        self.assertIn("not available", completed.stdout)
        self.assertNotIn("noisy success", completed.stdout)
        self.assertNotIn("noisy child", completed.stdout)
        self.assertNotIn("noisy import", completed.stdout)
        verbose = self.run_fixture(source, "-j", "1", "-v")
        self.assertIn("test_skip", verbose.stdout)
        self.assertIn("noisy success", verbose.stdout)
        self.assertIn("noisy child", verbose.stdout)
        self.assertIn("noisy import", verbose.stdout)

    def test_worker_crash_is_not_retried(self):
        """Return failure when a worker exits unexpectedly."""
        completed = self.run_fixture("""
            import os, unittest
            class A(unittest.TestCase):
                def test_crash(self): os._exit(7)
        """, "-j", "2")
        self.assertNotEqual(completed.returncode, 0)
        self.assertIn("Worker error", completed.stdout)

    def test_worker_crash_reaps_other_workers(self):
        """A broken worker pool terminates its other owned workers."""
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            crashed = path / "crashed"
            started = path / "started"
            (path / "test_fixture.py").write_text(textwrap.dedent(f"""
                import os, time, unittest
                from pathlib import Path
                crashed = Path({str(crashed)!r})
                started = Path({str(started)!r})
                class A(unittest.TestCase):
                    def test_crash(self):
                        crashed.write_text(str(os.getpid()))
                        while True:
                            time.sleep(1)
                class B(unittest.TestCase):
                    def test_wait(self):
                        started.write_text(str(os.getpid()))
                        while True:
                            time.sleep(1)
            """), encoding="utf-8")
            process = subprocess.Popen(
                [sys.executable, str(RUNNER), "-s", str(path), "-j", "2"],
                cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            try:
                crashed_pid = self.wait_for_file(crashed)
                sibling_pid = self.wait_for_file(started)
                os.kill(crashed_pid, signal.SIGTERM)
                stdout, stderr = process.communicate(timeout=30)
                self.assertNotEqual(process.returncode, 0, stdout + stderr)
                self.assert_process_exited(crashed_pid)
                self.assert_process_exited(sibling_pid)
                self.assertIn("Worker error", stdout)
            finally:
                if process.poll() is None:
                    process.kill()
                    process.wait()

    def test_native_failure_diagnostics_exclude_successful_test_output(self):
        """Show failing native and child output without successful-test noise."""
        completed = self.run_fixture("""
            import os, subprocess, sys, unittest
            class A(unittest.TestCase):
                def test_a_success(self):
                    os.write(1, b'success native\\n')
                    subprocess.run([sys.executable, '-c', "print('success child')"], check=True)
                def test_b_failure(self):
                    os.write(2, b'failure native\\n')
                    subprocess.run([sys.executable, '-c', "print('failure child')"], check=True)
                    self.fail('expected diagnostic')
        """, "-j", "1")
        self.assertNotEqual(completed.returncode, 0)
        self.assertIn("failure native", completed.stdout)
        self.assertIn("failure child", completed.stdout)
        self.assertIn("expected diagnostic", completed.stdout)
        self.assertNotIn("success native", completed.stdout)
        self.assertNotIn("success child", completed.stdout)

    def test_native_fixture_failure_diagnostics(self):
        """Report native and Python diagnostics from a failed class fixture."""
        completed = self.run_fixture("""
            import os, unittest
            class A(unittest.TestCase):
                @classmethod
                def setUpClass(cls):
                    print('fixture python')
                    os.write(1, b'fixture native\\n')
                    raise RuntimeError('fixture failed')
                def test_never(self): pass
        """, "-j", "1")
        self.assertNotEqual(completed.returncode, 0)
        self.assertIn("fixture python", completed.stdout)
        self.assertIn("fixture native", completed.stdout)
        self.assertIn("fixture failed", completed.stdout)

    def test_worker_crash_reaps_spawned_child(self):
        """Reap subprocesses owned by a worker when another worker crashes."""
        with tempfile.TemporaryDirectory() as directory:
            pid_path = Path(directory) / "child-pid"
            finished = Path(directory) / "child-finished"
            child_code = (
                "import os,time; from pathlib import Path; "
                f"Path({str(pid_path)!r}).write_text(str(os.getpid())); "
                f"time.sleep(15); Path({str(finished)!r}).touch()"
            )
            completed = self.run_fixture(f"""
                import os, subprocess, sys, time, unittest
                from pathlib import Path
                pid = Path({str(pid_path)!r})
                class A(unittest.TestCase):
                    def test_crash(self):
                        deadline = time.monotonic() + 15
                        while not pid.is_file() and time.monotonic() < deadline:
                            time.sleep(0.02)
                        if not pid.is_file(): self.fail('child did not start')
                        os._exit(7)
                class B(unittest.TestCase):
                    def test_child(self):
                        subprocess.Popen([sys.executable, '-c', {child_code!r}])
                        time.sleep(15)
            """, "-j", "2")
            self.assertNotEqual(completed.returncode, 0, completed.stdout + completed.stderr)
            self.assertIn("Worker error", completed.stdout)
            self.assert_process_exited(self.wait_for_file(pid_path))
            self.assertFalse(finished.exists())

    def test_interrupt_reaps_spawned_child(self):
        """Interrupt the real runner and verify its subprocess tree is stopped."""
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            pid_path = path / "child-pid"
            finished = path / "child-finished"
            child_code = (
                "import os,time; from pathlib import Path; "
                f"Path({str(pid_path)!r}).write_text(str(os.getpid())); "
                f"time.sleep(5); Path({str(finished)!r}).touch()"
            )
            (path / "test_fixture.py").write_text(textwrap.dedent(f"""
                import subprocess, sys, time, unittest
                class A(unittest.TestCase):
                    def test_child(self):
                        subprocess.Popen([sys.executable, '-c', {child_code!r}])
                        time.sleep(15)
            """), encoding="utf-8")
            options = ({"creationflags": subprocess.CREATE_NEW_CONSOLE | subprocess.CREATE_NEW_PROCESS_GROUP}
                       if sys.platform == "win32" else {"start_new_session": True})
            process = subprocess.Popen(
                [sys.executable, str(RUNNER), "-s", str(path), "-j", "1"],
                cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, **options)
            try:
                child_pid = self.wait_for_file(pid_path)
                if sys.platform == "win32":
                    sender = """
import ctypes, sys
k = ctypes.WinDLL('kernel32', use_last_error=True)
k.FreeConsole()
if not k.AttachConsole(int(sys.argv[1])): raise ctypes.WinError(ctypes.get_last_error())
if not k.GenerateConsoleCtrlEvent(1, int(sys.argv[1])): raise ctypes.WinError(ctypes.get_last_error())
"""
                    subprocess.run([sys.executable, "-c", sender, str(process.pid)],
                                   check=True, capture_output=True, text=True, timeout=10)
                else:
                    process.send_signal(signal.SIGINT)
                stdout, stderr = process.communicate(timeout=15)
                self.assertEqual(process.returncode, 130, stdout + stderr)
                self.assertIn("Interrupted", stderr)
                self.assert_process_exited(child_pid)
                self.assertFalse(finished.exists())
            finally:
                if process.poll() is None:
                    process.kill()
                    process.wait()

    @unittest.skipUnless(os.environ.get("SCANLINE_VULKAN_TESTS") == "1", "GPU test not requested")
    def test_concurrent_cold_cache_publication(self):
        """Compile identical cold-cache entries in two workers without corruption."""
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            cache = path / "cache"
            completed = self.run_fixture(f"""
                import json, os, sys, time, unittest
                from pathlib import Path
                sys.path.insert(0, {str(ROOT / 'tests')!r})
                os.environ['SCANLINE_VULKAN_CACHE'] = {str(cache)!r}
                from harness import timing_texture, vulkan_compute
                base = Path({str(path)!r})
                def barrier(stage, name):
                    (base / (stage + name)).touch()
                    deadline = time.monotonic() + 30
                    while len(list(base.glob(stage + '*'))) < 2:
                        if time.monotonic() >= deadline: raise RuntimeError('barrier timed out: ' + stage)
                        time.sleep(0.02)
                def exercise(name):
                    barrier('timing-', name)
                    include = vulkan_compute.generate_timing_include()
                    source = vulkan_compute.CACHE / 'shared' / 'source.inc'
                    barrier('source-', name)
                    timing_texture.cache_text(source, 'shared source\\n')
                    barrier('shader-', name)
                    shader = vulkan_compute.compile_shader(
                        Path('unit') / 'reference-mod.comp',
                        [include, vulkan_compute.ROOT / 'shaders' / 'include'])
                    barrier('runner-', name)
                    runner = vulkan_compute.build_runner()
                    (base / (name + '.json')).write_text(json.dumps(
                        [str(include), str(source), str(shader), str(runner)]))
                class A(unittest.TestCase):
                    def test_cache(self): exercise('a')
                class B(unittest.TestCase):
                    def test_cache(self): exercise('b')
            """, "-j", "2", timeout=180)
            self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
            entries = json.loads((path / "a.json").read_text(encoding="utf-8"))
            self.assertEqual(entries, json.loads((path / "b.json").read_text(encoding="utf-8")))
            include, source, shader, runner = map(Path, entries)
            self.assertTrue((include / "timing-test-profiles.inc").is_file())
            self.assertEqual(source.read_text(encoding="utf-8"), "shared source\n")
            self.assertGreater(shader.stat().st_size, 0)
            self.assertGreater(runner.stat().st_size, 0)

    def test_expected_failure_and_unexpected_success(self):
        """Report expected failures and fail the run on unexpected success."""
        completed = self.run_fixture("""
            import unittest
            class A(unittest.TestCase):
                @unittest.expectedFailure
                def test_expected(self): self.fail('expected')
                @unittest.expectedFailure
                def test_unexpected(self): pass
        """, "-j", "1")
        self.assertNotEqual(completed.returncode, 0)
        self.assertIn("unexpected success", completed.stdout.lower())
        self.assertIn("test_unexpected", completed.stdout)
        self.assertIn("Expected failures: 1", completed.stdout)

    def test_split_ids_map_to_baseline_without_omissions(self):
        """Map every split baseline case to one current test without omissions."""
        inventory = json.loads((ROOT / "doc" / "test" / "TEST_PARALLELIZATION_INVENTORY.json").read_text(
            encoding="utf-8"))
        mapping = json.loads((ROOT / "doc" / "test" / "TEST_PARALLELIZATION_ID_MAPPING.json").read_text(
            encoding="utf-8"))
        # Tests added after the baseline. The frozen mapping has no entry for them, so each one is
        # listed here by its full ID. Any other current test without a mapping fails the check.
        added_after_baseline = {
            "shader_tests.consumer_precision.test_consumer_sampling.VulkanSamplingPrecisionTests."
            "test_bandlimit_positions_up_to_two_to_the_twenty_first",
            "shader_tests.consumer_precision.test_consumer_famicom.VulkanFamicomPrecisionTests."
            "test_famicom_differential_gain_and_phase",
            "shader_tests.consumer_precision.test_consumer_famicom.VulkanFamicomPrecisionTests."
            "test_famicom_hues_profile7",
            "shader_tests.consumer_precision.test_consumer_famicom.VulkanFamicomPrecisionTests."
            "test_famicom_levels_and_emphasis",
            "shader_tests.consumer_precision.test_consumer_famicom.VulkanFamicomPrecisionTests."
            "test_famicom_sync_pulses",
            "shader_tests.consumer_precision.test_consumer_famicom.VulkanFamicomPrecisionTests."
            "test_profile7_selection_and_carrier_properties",
            "shader_tests.consumer_precision.test_consumer_famicom.VulkanFamicomPrecisionTests."
            "test_titler_chroma_gain_on_composite_and_svideo",
        }
        # Baseline tests since removed. Their frozen mapping entries have no current target.
        removed_after_baseline = {
            "shader_tests.consumer_precision.test_consumer_famicom.VulkanFamicomPrecisionTests."
            "test_famicom_fragment_packed_texture",
            "shader_tests.consumer_precision.test_consumer_famicom.VulkanFamicomPrecisionTests."
            "test_famicom_integer_gate_rational_oracle",
        }
        for module_name, package in (
            ("test_vulkan_pseudo64_consumers", "consumer_precision"),
            ("test_vulkan_timing_texture", "timing_texture"),
        ):
            old = [value for value in inventory["workload_ids"] if value.startswith(module_name + ".")]
            loader = unittest.TestLoader()
            suite = loader.discover(
                str(ROOT / "tests" / "shader_tests" / package),
                pattern="test_*.py", top_level_dir=str(ROOT / "tests"),
            )
            self.assertFalse(loader.errors)
            current = []
            def collect(item):
                """Collect discovered test IDs recursively."""
                if isinstance(item, unittest.TestSuite):
                    for child in item:
                        collect(child)
                else:
                    current.append(item.id())
            collect(suite)
            self.assertEqual(len(current), len(set(current)))
            module_mapping = {key: value for key, value in mapping.items()
                              if key.startswith(module_name + ".")}
            self.assertEqual(set(module_mapping), set(old))
            mapped = list(module_mapping.values())
            self.assertEqual(len(mapped), len(set(mapped)))
            added = set(current) - set(mapped)
            self.assertEqual(added, added_after_baseline & set(current))
            self.assertEqual(set(mapped) - removed_after_baseline, set(current) - added)


if __name__ == "__main__":
    unittest.main()
