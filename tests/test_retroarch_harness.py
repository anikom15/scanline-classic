"""Focused tests for the RetroArch compilation harness."""

import importlib.util
import contextlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock


HARNESS_PATH = Path(__file__).parent / "harness" / "compile-retroarch.py"
SPEC = importlib.util.spec_from_file_location("compile_retroarch", HARNESS_PATH)
harness = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(harness)


class RetroArchHarnessTests(unittest.TestCase):
    """Test RetroArch preset compilation harness behavior."""

    def setUp(self):
        """Create isolated preset and executable fixtures."""

        # Harness progress reports; tests that assert on them redirect again.
        self.enterContext(contextlib.redirect_stdout(io.StringIO()))
        self.enterContext(contextlib.redirect_stderr(io.StringIO()))
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.preset_dir = self.root / "presets"
        self.preset_dir.mkdir()
        self.preset = self.preset_dir / "sfc.slangp"
        self.preset.touch()
        for name in ("stable", "nightly", "vulkan", "d3d12", "core", "content"):
            (self.root / name).touch()
        for name in ("stable", "nightly"):
            (self.root / f"{name}-installation").mkdir()
            (self.root / f"{name}-installation" / name).touch()
        lock_patch = mock.patch.object(harness, "LOCK_ROOT", self.root / "locks")
        lock_patch.start()
        self.addCleanup(lock_patch.stop)
        self.config = {
            "retroarch": {
                name: f"{name}-installation/{name}" for name in ("stable", "nightly")
            },
            "drivers": {"vulkan": "vulkan", "d3d12": "d3d12"},
            "systems": {"sfc": {"core": "core", "content": "content"}},
        }
        self.portable = {
            "preset_dir": "../presets",
            "systems": {"sfc": {"presets": ["sfc*"]}},
        }
        self.config_path = self.root / "config.json"
        self.portable_dir = self.root / "portable"
        self.portable_dir.mkdir()
        self.portable_path = self.portable_dir / "config.json"
        self.args = ["--config", str(self.config_path), "--portable-config", str(self.portable_path)]

    def process_is_running(self, pid):
        """Check whether an owned subprocess is still running."""
        if sys.platform != "win32":
            if sys.platform == "cygwin":
                state = subprocess.run(["ps", "-p", str(pid)], capture_output=True, text=True, check=False)
                return len(state.stdout.splitlines()) > 1 and "<defunct>" not in state.stdout
            state = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)],
                                   capture_output=True, text=True, check=False)
            return bool(state.stdout.strip() and not state.stdout.strip().startswith("Z"))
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
                state = kernel.WaitForSingleObject(handle, 0)
                self.assertIn(state, (0, 258))
                return state == 258
            finally:
                kernel.CloseHandle(handle)
        self.assertEqual(ctypes.get_last_error(), 87)
        return False

    def assert_process_exited(self, pid):
        """Check that an owned subprocess is no longer running."""
        self.assertFalse(self.process_is_running(pid))

    def load(self):
        """Write and load the test configuration."""

        self.load_config_file()
        return harness.load_config(self.config_path, self.portable_path)

    def test_matrix_assignments_and_relative_paths(self):
        """Resolve releases, drivers, systems, and presets correctly."""

        releases, drivers, systems, assignments, timeout = self.load()
        self.assertEqual(set(releases), {"stable", "nightly"})
        self.assertIn("vulkan", drivers)
        self.assertEqual(systems["sfc"]["content"], self.root / "content")
        self.assertEqual(assignments, [("sfc.slangp", self.preset, "sfc")])
        self.assertEqual(timeout, 120)

    def test_shared_mappings_cover_current_source_presets(self):
        """Assign every non-generic source preset and its cross-category variants."""
        root = HARNESS_PATH.resolve().parents[2]
        self.portable = json.loads((root / ".vscode" / "retroarch.json").read_text(encoding="utf-8"))
        preset_dir = self.root / "source-presets"
        preset_dir.mkdir()
        self.portable["preset_dir"] = str(preset_dir)
        self.config["systems"] = {
            name: {"core": "core", "content": "content"} for name in self.portable["systems"]
        }
        source_paths = set()
        for path in (root / "presetdata" / "input").rglob("*.json"):
            preset = json.loads(path.read_text(encoding="utf-8"))
            relative = f'{preset["type"]}/{preset["filename"]}.slangp'
            target = preset_dir / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.touch()
            if not preset["filename"].startswith("aaa-generic-"):
                source_paths.add(relative)
        _, _, _, assignments, _ = self.load()
        mapped = {relative: system for relative, _, system in assignments if relative in source_paths}
        self.assertEqual(set(mapped), source_paths)
        self.assertNotIn(None, mapped.values())
        for preset, system in {
            "arcade/m6.slangp": "md",
            "computer/teradrive.slangp": "md",
            "professional/wmega.slangp": "md",
            "computer/pckd863g.slangp": "pce",
            "arcade/neogeo.slangp": "neogeo",
            "arcade/nss.slangp": "sfc",
        }.items():
            with self.subTest(preset=preset):
                self.assertEqual(mapped[preset], system)

    def test_portable_mapping_for_unconfigured_system_is_skipped(self):
        """A shared mapping does not require every system to be installed locally."""
        (self.preset_dir / "psx.slangp").touch()
        self.portable["systems"]["psx"] = {"presets": ["psx*"]}
        self.load_config_file()
        output, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(stderr), \
             mock.patch.object(harness, "run_case") as run:
            result = harness.main(self.args + ["--dry-run", "--release", "stable", "--driver", "vulkan"])
        self.assertEqual(result, 0)
        self.assertIn("maps to system psx, which is not configured locally", stderr.getvalue())
        self.assertEqual(output.getvalue().splitlines(), [
            "PLAN: stable / vulkan / sfc / sfc.slangp",
            "Dry run: 1 cases; RetroArch was not launched.",
        ])
        run.assert_not_called()

    def test_local_settings_must_move_to_portable(self):
        """Require old local mappings and settings to be moved rather than ignored."""
        for key, value in (("preset_dir", "presets"), ("timeout_seconds", 30)):
            with self.subTest(key=key):
                self.config[key] = value
                with self.assertRaisesRegex(ValueError, "move .* from local to portable"):
                    self.load()
                del self.config[key]
        self.config["systems"]["sfc"]["presets"] = ["sfc*"]
        with self.assertRaisesRegex(ValueError, r"move systems\.sfc\.presets from local to portable"):
            self.load()

    def test_invalid_portable_mapping_is_rejected_even_without_local_system(self):
        """Validate all shared mappings, including systems not installed locally."""
        self.portable["systems"]["psx"] = {"presets": [""]}
        with self.assertRaisesRegex(ValueError, r"portable systems\.psx\.presets"):
            self.load()

    def test_unmatched_presets_warn_without_blocking_mapped_presets(self):
        """Report unassigned presets but run the configured cases."""
        unmatched = self.preset_dir / "unmatched.slangp"
        unmatched.touch()
        self.load_config_file()
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr), \
             mock.patch.object(harness, "ROOT", self.root), \
             mock.patch.object(harness, "run_case", return_value=("PASS", [])) as run:
            result = harness.main(self.args + ["--release", "stable", "--driver", "vulkan"])
        self.assertEqual(result, 0)
        self.assertIn("WARNING", stderr.getvalue())
        self.assertIn("unmatched.slangp", stderr.getvalue())
        self.assertEqual(run.call_count, 1)
        self.assertEqual(run.call_args.args[4], self.preset)

    def load_config_file(self):
        """Write the current configurations without validating them."""
        self.config_path.write_text(json.dumps(self.config), encoding="utf-8")
        self.portable_path.write_text(json.dumps(self.portable), encoding="utf-8")

    def parallel_librashader_test_platform(self):
        """Exercise XDG scheduling under MSYS without launching a native Windows CLI."""
        return (mock.patch.object(harness.sys, "platform", "linux")
                if sys.platform == "cygwin" else contextlib.nullcontext())

    def setup_librashader_files(self, profiles=None, preset_profile="1.0"):
        """Create a minimal timing database and the librashader image inputs."""
        cli = self.root / "librashader-cli"
        cli.touch()
        image = self.root / "external" / "librashader" / "triangle.png"
        image.parent.mkdir(parents=True, exist_ok=True)
        image.touch()
        if preset_profile is not None:
            self.preset.write_text(f"TIMING_PROFILE = {preset_profile}\n", encoding="utf-8")
        if profiles is None:
            profiles = [{
                "id": 1,
                "name": "sfc",
                "modes": [{
                    "name": "ntsc",
                    "pixel_clock_hz": 60098,
                    "field_clocks": {
                        "progressive": {"even": 1000, "odd": 1000},
                        "interlaced": {"even": 1000, "odd": 1000},
                    },
                    "field_rates_hz": {
                        "progressive": {"even": 60.09847, "odd": 60.09914},
                        "interlaced": {"even": 60.09847, "odd": 60.09914},
                    },
                }],
                "output_modes": [{
                    "size": [320, 240],
                    "interlaced": False,
                    "timing_modes": ["ntsc"],
                }],
            }]
        database = self.root / "presetdata" / "timing-profiles.json"
        database.parent.mkdir(parents=True, exist_ok=True)
        database.write_text(json.dumps({"profiles": profiles}), encoding="utf-8")
        system_params = self.root / "presetdata" / "params" / "sys" / "sfc" / "base.json"
        system_params.parent.mkdir(parents=True, exist_ok=True)
        system_params.write_text(
            json.dumps({"parameters": {"TIMING_PROFILE": 1.0}}), encoding="utf-8",
        )
        return cli, image

    def test_unmapped_preset_can_run_with_explicit_system(self):
        """Use an explicitly selected system to test an otherwise unmapped preset."""
        unmapped = self.preset_dir / "unmapped.slangp"
        unmapped.touch()
        self.load_config_file()
        args = self.args + ["--release", "stable", "--driver", "vulkan", "--preset", "unmapped.slangp"]
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr), \
             mock.patch.object(harness, "ROOT", self.root), \
             mock.patch.object(harness, "run_case", return_value=("PASS", [])) as run:
            self.assertEqual(harness.main(args), 3)
            self.assertIn("--system", stderr.getvalue())
            self.assertEqual(harness.main(args + ["--system", "sfc"]), 0)
        self.assertEqual(run.call_count, 1)
        self.assertEqual(run.call_args.args[3]["core"], self.root / "core")
        self.assertEqual(run.call_args.args[4], unmapped)

    def test_no_runnable_presets_is_an_error(self):
        """Do not report success when every preset is unmapped."""
        self.portable["systems"]["sfc"]["presets"] = []
        self.load_config_file()
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr), \
             mock.patch.object(harness, "ROOT", self.root), \
             mock.patch.object(harness, "run_case") as run:
            result = harness.main(self.args)
        self.assertEqual(result, 3)
        self.assertIn("WARNING", stderr.getvalue())
        self.assertIn("selection contains no presets", stderr.getvalue())
        run.assert_not_called()

    def test_dry_run_previews_full_matrix_without_running_or_creating_logs(self):
        """List every selected case without launching RetroArch or creating logs."""
        generic = self.preset_dir / "aaa-generic-rgb.slangp"
        generic.touch()
        self.config["systems"]["psx"] = {"core": "core", "content": "content"}
        self.load_config_file()
        output = io.StringIO()
        with contextlib.redirect_stdout(output), \
             mock.patch.object(harness, "ROOT", self.root), \
             mock.patch.object(harness.sys, "platform", "win32"), \
             mock.patch.object(harness, "run_case") as run, \
             mock.patch.object(harness.subprocess, "Popen") as process:
            result = harness.main(self.args + ["--dry-run"])
        self.assertEqual(result, 0)
        expected = {
            f"PLAN: {release} / {driver} / {system} / {preset}"
            for release in ("stable", "nightly")
            for driver in ("vulkan", "d3d12")
            for system, preset in (("sfc", "sfc.slangp"), ("sfc", generic.name), ("psx", generic.name))
        }
        lines = output.getvalue().splitlines()
        self.assertCountEqual(lines[:-1], expected)
        self.assertEqual(lines[-1], "Dry run: 12 cases; RetroArch was not launched.")
        run.assert_not_called()
        process.assert_not_called()
        self.assertFalse((self.root / "var").exists())

    def test_repeat_alternates_preset_order_and_summarizes_passing_samples(self):
        """Run alternating serial rounds and retain incomplete timing coverage."""
        (self.preset_dir / "sfc-alt.slangp").touch()
        self.load_config_file()
        elapsed = iter((4.0, 8.0, 12.0, 6.0))

        def run_case(executable, cfg, driver, system, preset, timeout, log_path,
                     *, allow_format_xfail, timing_path):
            """Supply deterministic observations without launching RetroArch."""
            seconds = next(elapsed)
            observations = [{"event": "shader_start", "seconds": 1.0}]
            if seconds != 12.0:
                observations.append({"event": "audio_start", "seconds": seconds - 1})
            timing_path.write_text(json.dumps({
                "elapsed_seconds": seconds, "observations": observations,
            }), encoding="utf-8")
            return "PASS", []

        args = self.args + [
            "--release", "stable", "--driver", "vulkan", "--system", "sfc", "--repeat", "2",
            "--preset", "sfc.slangp", "--preset", "sfc-alt.slangp",
        ]
        with contextlib.redirect_stdout(io.StringIO()), \
             mock.patch.object(harness, "ROOT", self.root), \
             mock.patch.object(harness, "run_case", side_effect=run_case) as run:
            self.assertEqual(harness.main(args), 0)
        self.assertEqual([call.args[4].name for call in run.call_args_list],
                         ["sfc.slangp", "sfc-alt.slangp", "sfc-alt.slangp", "sfc.slangp"])
        report_path, = self.root.glob("var/retroarch-test-logs/*/repeat-summary.json")
        presets = json.loads(report_path.read_text(encoding="utf-8"))["presets"]
        self.assertEqual(presets["sfc.slangp"]["startup_seconds"],
                         {"count": 2, "median": 5.0, "min": 4.0, "max": 6.0})
        self.assertEqual(presets["sfc-alt.slangp"]["first_shader_to_audio_seconds"],
                         {"count": 1, "median": 6.0, "min": 6.0, "max": 6.0})

    def test_runs_store_logs_in_separate_persistent_var_directories(self):
        """Retain each run's logs outside the replaceable build output."""
        self.load_config_file()

        def run_case(*args, allow_format_xfail=False):
            """Record a completed case in the requested log path."""
            self.assertFalse(allow_format_xfail)
            args[-1].write_text("case log", encoding="utf-8")
            return "PASS", []

        with contextlib.redirect_stdout(io.StringIO()), \
             mock.patch.object(harness, "ROOT", self.root), \
             mock.patch.object(harness, "run_case", side_effect=run_case):
            args = self.args + ["--release", "stable", "--driver", "vulkan"]
            self.assertEqual(harness.main(args), 0)
            self.assertEqual(harness.main(args), 0)

        log_root = self.root / "var" / "retroarch-test-logs"
        runs = list(log_root.iterdir())
        self.assertEqual(len(runs), 2)
        for run in runs:
            self.assertEqual((run / "0001-stable-vulkan.log").read_text(encoding="utf-8"), "case log")
        self.assertFalse((self.root / "out").exists())

    def test_dry_run_honors_focused_unmapped_selection_and_reports_warnings(self):
        """Preview an explicitly selected unmapped preset on the requested system."""
        (self.preset_dir / "unmapped.slangp").touch()
        self.load_config_file()
        output, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(stderr), \
             mock.patch.object(harness, "ROOT", self.root), \
             mock.patch.object(harness, "run_case") as run:
            result = harness.main(self.args + [
                "--dry-run", "--release", "stable",
                "--driver", "vulkan", "--system", "sfc", "--preset", "unmapped.slangp",
            ])
        self.assertEqual(result, 0)
        self.assertEqual(output.getvalue().splitlines(), [
            "PLAN: stable / vulkan / sfc / unmapped.slangp",
            "Dry run: 1 cases; RetroArch was not launched.",
        ])
        self.assertIn("WARNING: preset unmapped.slangp", stderr.getvalue())
        self.assertFalse((self.root / "out").exists())
        run.assert_not_called()

    def test_dry_run_rejects_invalid_or_empty_selection(self):
        """Preserve normal selection errors when previewing."""
        self.load_config_file()
        for extra, message in (
            (["--system", "missing"], "unknown system"),
            (["--preset", "missing.slangp"], "unknown preset"),
        ):
            stderr = io.StringIO()
            with self.subTest(extra=extra), contextlib.redirect_stderr(stderr), \
                 mock.patch.object(harness, "run_case") as run:
                result = harness.main(self.args + ["--dry-run"] + extra)
            self.assertEqual(result, 3)
            self.assertIn(message, stderr.getvalue())
            run.assert_not_called()
        self.portable["systems"]["sfc"]["presets"] = []
        self.load_config_file()
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr), mock.patch.object(harness, "run_case") as run:
            result = harness.main(self.args + ["--dry-run"])
        self.assertEqual(result, 3)
        self.assertIn("selection contains no presets", stderr.getvalue())
        run.assert_not_called()

    def test_generic_presets_run_on_every_system_and_support_focus(self):
        """Generic presets run once per system, including systems without mappings."""
        generic = self.preset_dir / "aaa-generic-rgb.slangp"
        generic.touch()
        (self.root / "other-core").touch()
        (self.root / "other-content").touch()
        self.portable["systems"]["sfc"]["presets"] = ["*"]
        self.config["systems"]["psx"] = {"core": "other-core", "content": "other-content"}
        self.load_config_file()
        args = self.args + ["--serial-releases"]
        with mock.patch.object(harness, "ROOT", self.root), \
             mock.patch.object(harness.sys, "platform", "win32"), \
             mock.patch.object(harness, "run_case", return_value=("PASS", [])) as run:
            self.assertEqual(harness.main(args), 0)
            generic_cases = {
                (call.args[0].name, call.args[2], call.args[3]["core"].name)
                for call in run.call_args_list if call.args[4] == generic
            }
            self.assertEqual(generic_cases, {
                (release, driver, core)
                for release in ("stable", "nightly")
                for driver in ("vulkan", "d3d12")
                for core in ("core", "other-core")
            })
            self.assertEqual(run.call_count, 12)
            run.reset_mock()
            focused = args + ["--release", "stable", "--driver", "vulkan"]
            self.portable["systems"]["psx"] = {"presets": ["aaa-generic*"]}
            self.load_config_file()
            self.assertEqual(harness.main(focused + ["--preset", generic.name]), 0)
            self.assertEqual(run.call_count, 2)
            run.reset_mock()
            self.assertEqual(harness.main(focused + ["--system", "psx", "--preset", generic.name]), 0)
            self.assertEqual(run.call_count, 1)
            self.assertEqual(run.call_args.args[3]["core"], self.root / "other-core")
            self.assertEqual(run.call_args.args[4], generic)
            run.reset_mock()
            self.assertEqual(harness.main(focused + ["--system", "sfc"]), 0)
            self.assertCountEqual([call.args[4] for call in run.call_args_list], [generic, self.preset])
            run.reset_mock()
            self.assertEqual(harness.main(focused + ["--preset", self.preset.name]), 0)
            self.assertEqual(run.call_count, 1)
            self.assertEqual(run.call_args.args[4], self.preset)

    def test_ambiguous_system_specific_preset_is_rejected(self):
        """Report non-generic presets that match multiple systems."""
        self.portable["systems"]["sfc"]["presets"] = ["*"]
        self.portable["systems"]["other"] = self.portable["systems"]["sfc"].copy()
        with self.assertRaisesRegex(ValueError, "matched: sfc, other"):
            self.load()

    def test_log_reports_only_video_failure_markers(self):
        """Ignore unrelated errors while retaining the specified video failure lines."""
        failures = [
            "[ERROR] [Slang] Failed to compile.",
            "[ERROR] [Vulkan] Failed to create preset.",
            "[ERROR] D3DCompile failed.",
            "[ERROR] [GLCore] Failed to compile.",
        ]
        text = "\n".join([
            "[ERROR] [Environ] GET_VARIABLE: Invalid value.",
            "[WARN] [Input] falling back to stock device.",
            *failures,
            '[DEBUG] [Audio] Started audio driver "xaudio" (is_shutdown=false)',
        ])
        self.assertEqual(harness.inspect_log(text), (failures, True))
        self.assertEqual(harness.inspect_log("[ERROR] [Audio] Failed."), ([], False))

    def test_video_failure_prefixes_need_no_description(self):
        """Recognize each failure prefix regardless of the following description."""
        for prefix in (
            "[ERROR] [Slang]",
            "[ERROR] [Vulkan]",
            "[ERROR] D3DCompile",
            "[ERROR] [GLCore]",
        ):
            for suffix in ("", " unexpected diagnostic", ": different failure"):
                with self.subTest(prefix=prefix, suffix=suffix):
                    line = prefix + suffix
                    self.assertEqual(harness.inspect_log(line), ([line], False))

    def test_log_recognizes_audio_start_formats_not_shutdown(self):
        """Recognize observed RetroArch audio-start formats without shader success markers."""
        for marker in (
            '[DEBUG] [Audio] Started audio driver "xaudio" (is_shutdown=false)',
            '[DEBUG] [Audio] Started audio driver: "wasapi".',
            '[DEBUG] [Audio] Started audio driver: alsa (new detail)',
            '[DEBUG] [Audio] Started audio driver',
        ):
            with self.subTest(marker=marker):
                self.assertEqual(harness.inspect_log(marker), ([], True))
        for marker in (
            '[DEBUG] [Audio] Started audio driver "xaudio" (is_shutdown=true)',
            '[DEBUG] [Audio] Started audio driver: wasapi (is_shutdown = TRUE)',
            '[INFO] [Audio] Starting threaded audio driver...',
        ):
            with self.subTest(marker=marker):
                self.assertEqual(harness.inspect_log(marker), ([], False))

    def test_timing_observes_complete_lines_once(self):
        """Do not timestamp partial markers until their line is complete."""
        observations = []
        text = '[INFO] [Slang] Compiling shader: "first.slang"\n[INFO] [Slang] Compil'
        count = harness.observe_timing(text, 0, 1.0, observations)
        self.assertEqual(observations, [{"event": "shader_start", "shader": "first.slang", "seconds": 1.0}])
        text += (
            'ed "first.slang" with rslc.\n'
            "[INFO] [Slang] Using the compiler's HLSL and its tables directly.\n"
            '[INFO] [Video] Found display server: "win32".\n'
            '[DEBUG] [Audio] Started audio driver "xaudio" (is_shutdown=false)\n'
        )
        count = harness.observe_timing(text, count, 2.0, observations)
        self.assertEqual(count, 5)
        self.assertEqual(observations[1:], [
            {"event": "rslc_complete", "shader": "first.slang", "seconds": 2.0},
            {"event": "hlsl_start", "seconds": 2.0},
            {"event": "display_server_found", "server": "win32", "seconds": 2.0},
            {"event": "audio_start", "seconds": 2.0},
        ])

    def test_timing_records_natural_exit(self):
        """Record a process exit without attributing a harness termination to it."""
        log_path = self.root / "case.log"
        timing_path = self.root / "case.timings.json"
        process = mock.Mock()
        process.poll.return_value = 3221225725
        log_path.write_text('[INFO] [Slang] Compiling shader: "noise.slang"\n', encoding="utf-8")
        with mock.patch.object(harness.subprocess, "Popen", return_value=process):
            result, _ = harness.run_case(
                self.root / "nightly", self.root / "d3d12", "d3d12",
                {"core": self.root / "core", "content": self.root / "content"},
                self.preset, 1, log_path, timing_path=timing_path,
            )
        timing = json.loads(timing_path.read_text(encoding="utf-8"))
        self.assertEqual(result, "ERROR")
        self.assertEqual(timing["result"], "ERROR")
        self.assertEqual(timing["process_exit_code"], 3221225725)
        self.assertEqual(timing["observations"][0]["shader"], "noise.slang")
        process.terminate.assert_not_called()

    def test_timing_timeout_has_no_natural_exit(self):
        """Treat the final shader interval as censored when the harness stops it."""
        log_path = self.root / "case.log"
        timing_path = self.root / "case.timings.json"
        process = mock.Mock()
        process.poll.return_value = None
        log_path.write_text('[INFO] [Slang] Compiling shader: "filter.slang"', encoding="utf-8")
        with mock.patch.object(harness.subprocess, "Popen", return_value=process):
            result, _ = harness.run_case(
                self.root / "stable", self.root / "d3d12", "d3d12",
                {"core": self.root / "core", "content": self.root / "content"},
                self.preset, 0, log_path, timing_path=timing_path,
            )
        timing = json.loads(timing_path.read_text(encoding="utf-8"))
        self.assertEqual(result, "TIMEOUT")
        self.assertIsNone(timing["process_exit_code"])
        self.assertEqual(timing["observations"][0]["shader"], "filter.slang")
        process.terminate.assert_called_once()

    def test_stage_cue_copies_referenced_tracks(self):
        """Keep CUE track paths and bytes available within the isolated content copy."""
        cue = self.root / "disc.cue"
        (self.root / "tracks").mkdir()
        (self.root / "tracks" / "track 1.bin").write_bytes(b"track one")
        (self.root / "track2.bin").write_bytes(b"track two")
        cue.write_text('FILE "tracks\\track 1.bin" BINARY\nFILE track2.bin BINARY\n', encoding="utf-8")
        destination = self.root / "staged"
        destination.mkdir()
        self.assertEqual(harness.stage_content(cue, destination), destination / "disc.cue")
        self.assertEqual((destination / "disc.cue").read_bytes(), cue.read_bytes())
        self.assertEqual((destination / "tracks" / "track 1.bin").read_bytes(), b"track one")
        self.assertEqual((destination / "track2.bin").read_bytes(), b"track two")
        cue.write_text('FILE "../outside.bin" BINARY\n', encoding="utf-8")
        with self.assertRaises(ValueError):
            harness.stage_content(cue, destination)

    def test_run_case_uses_requested_inputs_and_prioritizes_final_errors(self):
        """Pass requested inputs and prioritize final shader errors."""

        log_path = self.root / "case.log"
        process = mock.Mock()
        process.poll.side_effect = [None, None]

        def start(command, cwd, stdout, stderr):
            """Start the mocked process and create its initial log."""

            self.assertEqual(cwd, self.root)
            self.assertEqual(stderr, subprocess.STDOUT)
            self.assertTrue(stdout.name.endswith(".process.log"))
            self.assertEqual(command[command.index("--set-shader") + 1], str(self.preset))
            self.assertEqual(command[command.index("--config") + 1], str(self.root / "vulkan"))
            content_argument = Path(command[command.index("-L") + 2])
            self.assertEqual(command[command.index("-L") + 1], str(self.root / "core"))
            self.assertNotEqual(content_argument, self.root / "content")
            self.assertEqual(content_argument.name, "content")
            self.assertTrue(content_argument.is_file())
            override = Path(command[command.index("--appendconfig") + 1]).read_text()
            self.assertIn('video_driver = "vulkan"', override)
            self.assertIn('config_save_on_exit = "false"', override)
            log_path.write_text(
                '[ERROR] [Environ] GET_VARIABLE: Invalid value.\n'
                '[DEBUG] [Audio] Started audio driver "test" (is_shutdown=false)\n',
                encoding="utf-8",
            )
            return process

        def finish(timeout):
            """Append a final compile error after the mock process exits."""

            with log_path.open("a", encoding="utf-8") as stream:
                stream.write("[ERROR] [Slang] Compile failed.\n")

        process.wait.side_effect = finish
        with mock.patch.object(harness.subprocess, "Popen", side_effect=start):
            result, errors = harness.run_case(
                self.root / "stable", self.root / "vulkan", "vulkan",
                {"core": self.root / "core", "content": self.root / "content"},
                self.preset, 1, log_path,
            )
        self.assertEqual(result, "FAIL")
        self.assertEqual(errors, ["[ERROR] [Slang] Compile failed."])
        process.terminate.assert_called_once()

    def test_timeout_terminates_only_the_launched_process(self):
        """Terminate the launched process after a timeout."""

        process = mock.Mock()
        process.poll.return_value = None
        process.wait.side_effect = [subprocess.TimeoutExpired("retroarch", 5), None]
        with mock.patch.object(harness.subprocess, "Popen", return_value=process):
            result, _ = harness.run_case(
                self.root / "stable", self.root / "vulkan", "vulkan",
                {"core": self.root / "core", "content": self.root / "content"},
                self.preset, 0, self.root / "missing.log",
            )
        self.assertEqual(result, "TIMEOUT")
        process.terminate.assert_called_once()
        process.kill.assert_called_once()

    def test_termination_error_kills_and_reaps_owned_process(self):
        """Do not release ownership while a failed termination leaves the child alive."""
        process = mock.Mock()
        process.poll.return_value = None
        process.terminate.side_effect = OSError("termination failed")
        with mock.patch.object(harness.subprocess, "Popen", return_value=process):
            with self.assertRaisesRegex(OSError, "failed to terminate RetroArch cleanly"):
                harness.run_case(
                    self.root / "stable", self.root / "vulkan", "vulkan",
                    {"core": self.root / "core", "content": self.root / "content"},
                    self.preset, 0, self.root / "missing.log",
                )
        process.kill.assert_called_once()
        process.wait.assert_called_once()

    def test_run_case_stops_at_audio_start_without_shader_success_marker(self):
        """Stop after audio startup if no video failure was logged."""

        log_path = self.root / "case.log"
        process = mock.Mock()
        process.poll.return_value = None

        def start(command, cwd, stdout, stderr):
            """Start the mocked process and write a confirmed success log."""

            self.assertEqual(stderr, subprocess.STDOUT)
            log_path.write_text(
                '[DEBUG] [Audio] Started audio driver: "test".\n',
                encoding="utf-8",
            )
            return process

        with mock.patch.object(harness.subprocess, "Popen", side_effect=start), \
             mock.patch.object(harness.time, "sleep") as sleep:
            result, errors = harness.run_case(
                self.root / "nightly", self.root / "d3d12", "d3d12",
                {"core": self.root / "core", "content": self.root / "content"},
                self.preset, 1, log_path,
            )
        self.assertEqual((result, errors), ("PASS", []))
        process.terminate.assert_called_once()
        sleep.assert_not_called()

    def test_nightly_format_failure_is_expected_only_without_other_failures(self):
        """Report known nightly format errors without concealing other errors."""
        log_path = self.root / "case.log"
        known = '[ERROR] [Slang] Failed to find format "R16G16_SFLOAT".'
        other = "[ERROR] [Slang] rslc rejected the vertex stage: expected a type, got dvec4"
        ready = '[DEBUG] [Audio] Started audio driver: "test".'
        for enabled, text, expected in (
            (True, f"{known}\n{ready}\n", "XFAIL"),
            (False, f"{known}\n{ready}\n", "FAIL"),
            (True, f"{known}\n{other}\n{ready}\n", "FAIL"),
            (True, f'{known}\n[ERROR] [Vulkan] Failed to compile shader: "test".\n', "FAIL"),
            (True, f'[ERROR] [Slang] Failed to find format "R16G16B16A16_SFLOAT".\n{ready}\n', "FAIL"),
            (True, f"{ready}\n", "PASS"),
        ):
            with self.subTest(enabled=enabled, expected=expected):
                log_path.write_text(text, encoding="utf-8")
                process = mock.Mock()
                process.poll.return_value = None
                with mock.patch.object(harness.subprocess, "Popen", return_value=process):
                    result, _ = harness.run_case(
                        self.root / "nightly", self.root / "vulkan", "vulkan",
                        {"core": self.root / "core", "content": self.root / "content"},
                        self.preset, 1, log_path, allow_format_xfail=enabled,
                    )
                self.assertEqual(result, expected)

    def test_known_format_error_does_not_stop_before_later_errors(self):
        """Continue after the known metadata error to observe later failures."""
        log_path = self.root / "case.log"
        known = '[ERROR] [Slang] Failed to find format "R16G16_SFLOAT".'
        other = "[ERROR] [Slang] rslc rejected the vertex stage."
        log_path.write_text(known + "\n", encoding="utf-8")
        process = mock.Mock()
        process.poll.return_value = None

        def append_error(_delay):
            """Simulate a later shader compiler failure."""
            with log_path.open("a", encoding="utf-8") as stream:
                stream.write(other + "\n")

        with mock.patch.object(harness.subprocess, "Popen", return_value=process), \
             mock.patch.object(harness.time, "sleep", side_effect=append_error) as sleep:
            result, errors = harness.run_case(
                self.root / "nightly", self.root / "vulkan", "vulkan",
                {"core": self.root / "core", "content": self.root / "content"},
                self.preset, 1, log_path, allow_format_xfail=True,
            )
        self.assertEqual((result, errors), ("FAIL", [known, other]))
        sleep.assert_called_once()

    def test_all_affected_two_channel_formats_are_expected(self):
        """Recognize each format affected by the nightly lookup defect."""
        log_path = self.root / "case.log"
        ready = '[DEBUG] [Audio] Started audio driver: "test".'
        for channels in ("R16G16", "R32G32"):
            for kind in ("UINT", "SINT", "SFLOAT"):
                with self.subTest(channels=channels, kind=kind):
                    error = f'[ERROR] [Slang] Failed to find format "{channels}_{kind}".'
                    log_path.write_text(f"{error}\n{ready}\n", encoding="utf-8")
                    process = mock.Mock()
                    process.poll.return_value = None
                    with mock.patch.object(harness.subprocess, "Popen", return_value=process):
                        result, errors = harness.run_case(
                            self.root / "nightly", self.root / "vulkan", "vulkan",
                            {"core": self.root / "core", "content": self.root / "content"},
                            self.preset, 1, log_path, allow_format_xfail=True,
                        )
                    self.assertEqual((result, errors), ("XFAIL", [error]))

    def test_partial_format_error_waits_for_the_complete_line(self):
        """Do not misclassify a known error while RetroArch is writing it."""
        log_path = self.root / "case.log"
        log_path.write_text('[ERROR] [Slang] Failed to find format "R16G', encoding="utf-8")
        process = mock.Mock()
        process.poll.return_value = None

        def finish_line(_delay):
            """Finish the diagnostic and report audio startup."""
            with log_path.open("a", encoding="utf-8") as stream:
                stream.write('16_SFLOAT".\n[DEBUG] [Audio] Started audio driver: "test".\n')

        with mock.patch.object(harness.subprocess, "Popen", return_value=process), \
             mock.patch.object(harness.time, "sleep", side_effect=finish_line) as sleep:
            result, errors = harness.run_case(
                self.root / "nightly", self.root / "vulkan", "vulkan",
                {"core": self.root / "core", "content": self.root / "content"},
                self.preset, 1, log_path, allow_format_xfail=True,
            )
        self.assertEqual((result, errors), (
            "XFAIL", ['[ERROR] [Slang] Failed to find format "R16G16_SFLOAT".']
        ))
        sleep.assert_called_once()

    def test_expected_format_error_does_not_hide_timeout_or_exit(self):
        """A known diagnostic is not enough to excuse an incomplete run."""
        log_path = self.root / "case.log"
        log_path.write_text('[ERROR] [Slang] Failed to find format "R32G32_UINT".\n', encoding="utf-8")
        for timeout, poll, expected in ((0, None, "TIMEOUT"), (1, 1, "ERROR")):
            with self.subTest(expected=expected):
                process = mock.Mock()
                process.poll.return_value = poll
                with mock.patch.object(harness.subprocess, "Popen", return_value=process):
                    result, _ = harness.run_case(
                        self.root / "nightly", self.root / "vulkan", "vulkan",
                        {"core": self.root / "core", "content": self.root / "content"},
                        self.preset, timeout, log_path, allow_format_xfail=True,
                    )
                self.assertEqual(result, expected)

    def test_main_reports_expected_format_failures_and_preserves_other_failures(self):
        """Summarize expected failures without suppressing independent errors."""
        self.load_config_file()
        known = '[ERROR] [Slang] Failed to find format "R16G16_SFLOAT".'
        cases = (
            ("XFAIL", [known], 0, "XFAIL=1"),
            ("FAIL", [known, "[ERROR] [Slang] rslc rejected the vertex stage."], 1, "FAIL=1"),
        )
        for result, errors, expected_exit, summary in cases:
            with self.subTest(result=result):
                output = io.StringIO()
                with contextlib.redirect_stdout(output), mock.patch.object(harness, "ROOT", self.root), \
                     mock.patch.object(harness, "run_case", return_value=(result, errors)) as run:
                    exit_code = harness.main(self.args + ["--release", "nightly", "--driver", "vulkan",
                                                          "--verbose"])
                self.assertEqual(exit_code, expected_exit)
                self.assertIn(summary, output.getvalue())
                self.assertIn("XFAIL:", output.getvalue())
                self.assertIn(known, output.getvalue())
                self.assertTrue(run.call_args.kwargs["allow_format_xfail"])

    def test_main_compact_and_verbose_results(self):
        """Only show successful case details when verbose output is requested."""
        self.load_config_file()
        args = self.args + ["--release", "stable", "--driver", "vulkan"]
        for verbose in (False, True):
            with self.subTest(verbose=verbose):
                output = io.StringIO()
                with contextlib.redirect_stdout(output), mock.patch.object(harness, "ROOT", self.root), \
                     mock.patch.object(harness, "run_case", return_value=("PASS", [])):
                    result = harness.main(args + (["--verbose"] if verbose else []))
                self.assertEqual(result, 0)
                self.assertIn("Summary: PASS=1", output.getvalue())
                self.assertEqual("RUN: stable" in output.getvalue(), verbose)
                self.assertEqual("PASS: stable" in output.getvalue(), verbose)

    def test_exited_process_with_audio_start_is_error(self):
        """Do not treat an already-exited process as a successful fast exit."""
        log_path = self.root / "case.log"
        log_path.write_text('[DEBUG] [Audio] Started audio driver: "test".\n', encoding="utf-8")
        process = mock.Mock()
        process.poll.return_value = 1
        with mock.patch.object(harness.subprocess, "Popen", return_value=process):
            result, _ = harness.run_case(
                self.root / "nightly", self.root / "d3d12", "d3d12",
                {"core": self.root / "core", "content": self.root / "content"},
                self.preset, 1, log_path,
            )
        self.assertEqual(result, "ERROR")
        process.terminate.assert_not_called()

    def test_main_runs_all_releases_and_drivers_for_each_preset(self):
        """Run each preset across every release and video driver."""

        self.load()
        second = self.preset_dir / "sfc2.slangp"
        second.touch()
        with mock.patch.object(harness, "ROOT", self.root), \
             mock.patch.object(harness.sys, "platform", "win32"), \
             mock.patch.object(harness, "run_case", return_value=("PASS", [])) as run:
            result = harness.main(self.args + ["--serial-releases"])
        self.assertEqual(result, 0)
        self.assertEqual(run.call_count, 8)
        self.assertEqual({call.args[0].name for call in run.call_args_list}, {"stable", "nightly"})
        self.assertEqual({call.args[2] for call in run.call_args_list}, {"vulkan", "d3d12"})
        self.assertEqual({call.args[4] for call in run.call_args_list}, {self.preset, second})

    def test_release_lanes_overlap_without_overlapping_same_release(self):
        """Parallel lanes overlap while each release stays serial across drivers."""
        (self.root / "content.sfc").write_bytes(b"fixture")
        self.config["systems"]["sfc"]["content"] = "content.sfc"
        self.load_config_file()
        barrier = threading.Barrier(2)
        mutex = threading.Lock()
        active = {"stable": 0, "nightly": 0}
        maximum = {"stable": 0, "nightly": 0, "total": 0}
        started = set()

        def run(executable, cfg, driver, system, preset, timeout, log_path, allow_format_xfail=False):
            """Record concurrent executions and force both lanes to meet."""
            release = executable.name
            with mutex:
                active[release] += 1
                maximum[release] = max(maximum[release], active[release])
                maximum["total"] = max(maximum["total"], sum(active.values()))
                first = release not in started
                started.add(release)
            if first:
                barrier.wait(timeout=5)
            time.sleep(0.05)
            with mutex:
                active[release] -= 1
            return ("TIMEOUT", []) if release == "stable" and driver == "vulkan" else ("PASS", [])

        output = io.StringIO()
        with contextlib.redirect_stdout(output), mock.patch.object(harness, "ROOT", self.root), \
             mock.patch.object(harness.sys, "platform", "win32"), \
             mock.patch.object(harness, "run_case", side_effect=run):
            result = harness.main(self.args)
        self.assertEqual(result, 2)
        self.assertEqual(maximum, {"stable": 1, "nightly": 1, "total": 2})
        self.assertIn("PASS=3, XFAIL=0, FAIL=0, TIMEOUT=1, ERROR=0", output.getvalue())

    def test_serial_releases_override_parallel_default(self):
        """Keep arbitrary content serial when the fallback is requested."""
        self.load_config_file()
        lock = threading.Lock()
        active = 0
        maximum = 0

        def run(*args, **kwargs):
            """Track concurrent cases while preserving normal result reporting."""
            nonlocal active, maximum
            with lock:
                active += 1
                maximum = max(maximum, active)
            time.sleep(0.02)
            with lock:
                active -= 1
            return "PASS", []

        with contextlib.redirect_stdout(io.StringIO()), \
             mock.patch.object(harness, "ROOT", self.root), \
             mock.patch.object(harness.sys, "platform", "win32"), \
             mock.patch.object(harness, "run_case", side_effect=run):
            result = harness.main(self.args + ["--serial-releases"])
        self.assertEqual(result, 0)
        self.assertEqual(maximum, 1)

    def test_cross_process_release_lock_timeout_and_recovery(self):
        """A second process cannot acquire an occupied lane and can acquire it after exit."""
        script = (
            "import importlib.util,sys,time; from pathlib import Path; "
            "s=importlib.util.spec_from_file_location('harness',sys.argv[1]); "
            "m=importlib.util.module_from_spec(s); s.loader.exec_module(m); "
            "m.LOCK_ROOT=Path(sys.argv[2]); "
            "lock=m.resource_locks(['release:stable'],5); lock.__enter__(); "
            "print('ready',flush=True); time.sleep(1); lock.__exit__(None,None,None)"
        )
        process = subprocess.Popen(
            [sys.executable, "-c", script, str(HARNESS_PATH.resolve()), str(harness.LOCK_ROOT)],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        try:
            self.assertEqual(process.stdout.readline().strip(), "ready")
            with self.assertRaisesRegex(TimeoutError, "release:stable"):
                with harness.resource_locks(["release:stable"], timeout=0.1):
                    self.fail("occupied lane was acquired")
            _, stderr = process.communicate(timeout=10)
            self.assertEqual(process.returncode, 0, stderr)
            with harness.resource_locks(["release:stable"], timeout=1):
                pass
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()

    def test_cross_process_path_locks_detect_nested_paths_but_allow_siblings(self):
        """Nested mutable paths conflict across processes without serializing siblings."""
        parent = self.root / "shared"
        nested = parent / "nested"
        sibling = self.root / "other"
        script = (
            "import importlib.util,sys,time; from pathlib import Path; "
            "s=importlib.util.spec_from_file_location('harness',sys.argv[1]); "
            "m=importlib.util.module_from_spec(s); s.loader.exec_module(m); "
            "m.LOCK_ROOT=Path(sys.argv[2]); "
            "lock=m.resource_locks(m.path_locks([Path(sys.argv[3])]),5); lock.__enter__(); "
            "print('ready',flush=True); time.sleep(1); lock.__exit__(None,None,None)"
        )
        process = subprocess.Popen(
            [sys.executable, "-c", script, str(HARNESS_PATH.resolve()), str(harness.LOCK_ROOT), str(nested)],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        try:
            self.assertEqual(process.stdout.readline().strip(), "ready")
            with harness.resource_locks(harness.path_locks([sibling]), timeout=0.1):
                pass
            with self.assertRaises(TimeoutError):
                with harness.resource_locks(harness.path_locks([parent]), timeout=0.1):
                    self.fail("overlapping directory was acquired")
            _, stderr = process.communicate(timeout=10)
            self.assertEqual(process.returncode, 0, stderr)
            with harness.resource_locks(harness.path_locks([parent]), timeout=1):
                pass
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()

    def test_broker_cancels_pending_acquisition_after_cleanup(self):
        """A waiting broker request does not delay supervisor shutdown."""
        broker = harness.ReleaseLockBroker()
        configuration = broker.start()
        attempted = threading.Event()
        real_lock_file = harness.lock_file

        def lock_file(stream, exclusive):
            """Record the broker's attempt before trying the actual lock."""
            attempted.set()
            return real_lock_file(stream, exclusive)

        script = """
import importlib.util
import json
import sys
spec = importlib.util.spec_from_file_location('harness', sys.argv[1])
harness = importlib.util.module_from_spec(spec)
spec.loader.exec_module(harness)
harness.LOCK_BROKER = json.loads(sys.argv[2])
try:
    with harness.owned_resource_locks({'release:stable': True}):
        raise RuntimeError('occupied lane was acquired')
except OSError:
    sys.exit(3)
"""
        process = None
        try:
            with harness.resource_locks(["release:stable"]), \
                 mock.patch.object(harness, "lock_file", side_effect=lock_file):
                process = subprocess.Popen(
                    [sys.executable, "-c", script, str(HARNESS_PATH.resolve()), configuration],
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                )
                self.assertTrue(attempted.wait(5), "broker did not attempt the occupied lock")
                broker.close()
                stdout, stderr = process.communicate(timeout=5)
                self.assertEqual(process.returncode, 3, stdout + stderr)
        finally:
            if not broker.finished.is_set():
                broker.close()
            if process is not None and process.poll() is None:
                process.kill()
                process.wait()

    def test_broker_reports_lock_release_failure(self):
        """Do not report a successful case if the broker fails to release its lock."""
        broker = harness.ReleaseLockBroker()
        configuration = json.loads(broker.start())
        real_lock_file = harness.lock_file

        def lock_file(stream, exclusive):
            """Release the actual lock before simulating a reported failure."""
            unlock = real_lock_file(stream, exclusive)

            def fail_release():
                """Simulate a lock-release error."""
                unlock()
                raise OSError("simulated unlock error")
            return fail_release

        try:
            with mock.patch.object(harness, "LOCK_BROKER", configuration), \
                 mock.patch.object(harness, "lock_file", side_effect=lock_file):
                with self.assertRaisesRegex(OSError, "simulated unlock error"):
                    with harness.owned_resource_locks({"release:stable": True}):
                        pass
        finally:
            broker.close()

    def test_ownership_records_distinguish_shared_and_exclusive_paths(self):
        """Stale records block overlapping exclusive paths, but not shared ancestors."""
        with harness.lease_record({"ancestor": False, "installation-a": True}):
            with harness.lease_record({"ancestor": False, "installation-b": True}):
                pass
            with self.assertRaisesRegex(OSError, "abandoned RetroArch ownership record"):
                with harness.lease_record({"ancestor": True}):
                    self.fail("exclusive access must not bypass an ownership record")

    def test_broker_ownership_record_survives_unexpected_error(self):
        """A broker failure cannot silently erase evidence of a possibly live child."""
        with self.assertRaisesRegex(RuntimeError, "simulated broker failure"):
            with harness.lease_record({"release:stable": True}, preserve_on_error=True):
                raise RuntimeError("simulated broker failure")
        with self.assertRaisesRegex(OSError, "abandoned RetroArch ownership record"):
            with harness.lease_record({"release:stable": True}):
                self.fail("the failed broker's ownership record must remain")

    def test_broker_preserves_abandoned_lease_when_cleanup_unconfirmed(self):
        """A disconnected scheduler cannot silently clear unconfirmed ownership."""
        broker = harness.ReleaseLockBroker(preserve_abandoned=True)
        configuration = json.loads(broker.start())
        try:
            with harness.socket.create_connection(("127.0.0.1", configuration["port"]), timeout=5) as connection:
                harness.send_lock_message(connection, {
                    "token": configuration["token"], "names": {"release:stable": True},
                })
                self.assertEqual(harness.receive_lock_message(connection), {"acquired": True})
            with contextlib.redirect_stderr(io.StringIO()):
                broker.close()
            with self.assertRaisesRegex(OSError, "abandoned RetroArch ownership record"):
                with harness.owned_resource_locks({"release:stable": True}):
                    self.fail("unconfirmed ownership must prevent another case from starting")
            with harness.owned_resource_locks({"release:nightly": True}):
                pass
        finally:
            if not broker.finished.is_set():
                broker.close()

    def test_two_harness_invocations_respect_release_limits_after_errors(self):
        """Two harness processes retain both release ceilings through error and timeout results."""
        (self.root / "content.sfc").write_bytes(b"fixture")
        self.config["systems"]["sfc"]["content"] = "content.sfc"
        self.load_config_file()
        script = """
import importlib.util
import json
import os
import sys
import time
from pathlib import Path
from unittest import mock
spec = importlib.util.spec_from_file_location("harness", sys.argv[1])
harness = importlib.util.module_from_spec(spec)
spec.loader.exec_module(harness)
from scripts import unittest_process_guard as guard
harness.ROOT = Path(sys.argv[2])
harness.LOCK_ROOT = Path(sys.argv[3])
if guard.GUARD_ENV not in os.environ:
    print("ready", flush=True)
    sys.stdin.readline()
    sys.exit(harness.supervise_retroarch(Path(__file__), sys.argv[1:]))
guard.enter_guard()
harness.enter_lock_broker()
def run(executable, cfg, driver, system, preset, timeout, log_path, allow_format_xfail=False):
    start = time.monotonic()
    time.sleep(0.35)
    log_path.with_suffix(".event.json").write_text(json.dumps({
        "release": executable.name, "start": start, "end": time.monotonic(),
    }))
    if executable.name == "stable":
        raise OSError("simulated launch failure")
    return "TIMEOUT", []
with mock.patch.object(harness, "run_case", side_effect=run):
    status = harness.main(["--config", sys.argv[4], "--portable-config", sys.argv[5],
                           "--driver", "vulkan", "--parallel-releases"])
sys.exit(status)
"""
        script_path = self.root / "two-harnesses.py"
        script_path.write_text(script, encoding="utf-8")
        processes = []
        try:
            for _ in range(2):
                process = subprocess.Popen(
                    [sys.executable, str(script_path), str(HARNESS_PATH.resolve()), str(self.root),
                     str(harness.LOCK_ROOT), str(self.config_path), str(self.portable_path)],
                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                )
                processes.append(process)
            for process in processes:
                self.assertEqual(process.stdout.readline().strip(), "ready")
            for process in processes:
                process.stdin.write("\n")
                process.stdin.flush()
            for process in processes:
                stdout, stderr = process.communicate(timeout=15)
                self.assertEqual(process.returncode, 3, stderr)
                self.assertIn("TIMEOUT=1, ERROR=1", stdout)
            events = [json.loads(path.read_text(encoding="utf-8")) for path in
                      (self.root / "var" / "retroarch-test-logs").rglob("*.event.json")]
            self.assertEqual(len(events), 4)
            for release in ("stable", "nightly"):
                selected = sorted((event for event in events if event["release"] == release),
                                  key=lambda event: event["start"])
                self.assertEqual(len(selected), 2)
                self.assertLessEqual(selected[0]["end"], selected[1]["start"])
            self.assertTrue(any(
                first["release"] != second["release"]
                and max(first["start"], second["start"]) < min(first["end"], second["end"])
                for first in events for second in events
            ))
        finally:
            for process in processes:
                if process.poll() is None:
                    process.kill()
                    process.wait()

    def test_interruption_releases_lane_without_stopping_unowned_process(self):
        """Interrupt the supervisor and verify its child and lane are cleaned up."""
        self.load_config_file()
        pid_path = self.root / "owned-pid"
        script_path = self.root / "guarded-harness.py"
        child_code = (
            "import os,time; from pathlib import Path; "
            f"Path({str(pid_path)!r}).write_text(str(os.getpid())); time.sleep(30)"
        )
        script_path.write_text(f"""
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
from unittest import mock
sys.path.insert(0, {str(HARNESS_PATH.resolve().parents[2])!r})
from scripts import unittest_process_guard as guard
spec = importlib.util.spec_from_file_location('harness', {str(HARNESS_PATH.resolve())!r})
harness = importlib.util.module_from_spec(spec)
spec.loader.exec_module(harness)
harness.ROOT = Path({str(self.root)!r})
harness.LOCK_ROOT = Path({str(harness.LOCK_ROOT)!r})
if guard.GUARD_ENV not in os.environ:
    sys.exit(harness.supervise_retroarch(Path(__file__), []))
guard.enter_guard()
harness.enter_lock_broker()
def run(*args, **kwargs):
    child = subprocess.Popen([sys.executable, '-c', {child_code!r}])
    child.wait()
    return 'PASS', []
with mock.patch.object(harness, 'run_case', side_effect=run):
    sys.exit(harness.main(['--config', {str(self.config_path)!r},
                           '--portable-config', {str(self.portable_path)!r},
                           '--release', 'stable', '--driver', 'vulkan']))
""", encoding="utf-8")
        flags = ({"creationflags": subprocess.CREATE_NEW_CONSOLE | subprocess.CREATE_NEW_PROCESS_GROUP}
                 if sys.platform == "win32" else {"start_new_session": True})
        unowned = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
        process = subprocess.Popen([sys.executable, str(script_path)], cwd=HARNESS_PATH.resolve().parents[2],
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, **flags)
        try:
            deadline = time.monotonic() + 15
            while not pid_path.is_file() and time.monotonic() < deadline:
                time.sleep(0.02)
            self.assertTrue(pid_path.is_file(), "owned child did not start")
            pid = int(pid_path.read_text(encoding="utf-8"))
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
            self.assertIsNone(unowned.poll())
            with harness.resource_locks(["release:stable"], timeout=1):
                pass
            self.assert_process_exited(pid)
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()
            if unowned.poll() is None:
                unowned.kill()
                unowned.wait()

    def test_scheduler_crash_keeps_lane_until_owned_child_is_reaped(self):
        """A crashed scheduler cannot release its lane while its child still runs."""
        self.load_config_file()
        pid_path = self.root / "crash-child-pid"
        cleanup_started = self.root / "cleanup-started"
        permit_cleanup = self.root / "permit-cleanup"
        script_path = self.root / "crashing-harness.py"
        child_code = (
            "import os,time; from pathlib import Path; "
            f"Path({str(pid_path)!r}).write_text(str(os.getpid())); time.sleep(30)"
        )
        script_path.write_text(f"""
import importlib.util
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
from unittest import mock
sys.path.insert(0, {str(HARNESS_PATH.resolve().parents[2])!r})
from scripts import unittest_process_guard as guard
spec = importlib.util.spec_from_file_location('harness', {str(HARNESS_PATH.resolve())!r})
harness = importlib.util.module_from_spec(spec)
spec.loader.exec_module(harness)
harness.ROOT = Path({str(self.root)!r})
harness.LOCK_ROOT = Path({str(harness.LOCK_ROOT)!r})
if guard.GUARD_ENV not in os.environ:
    def pause_cleanup():
        Path({str(cleanup_started)!r}).touch()
        deadline = time.monotonic() + 20
        while not Path({str(permit_cleanup)!r}).exists():
            if time.monotonic() >= deadline:
                raise RuntimeError('cleanup was not released')
            time.sleep(0.02)
    if os.name == 'nt':
        original = guard.WindowsJob.terminate
        def delayed(job):
            pause_cleanup()
            return original(job)
        guard.WindowsJob.terminate = delayed
    else:
        original = os.killpg
        def delayed(pid, sig):
            if sig == signal.SIGKILL:
                pause_cleanup()
            return original(pid, sig)
        os.killpg = delayed
    sys.exit(harness.supervise_retroarch(Path(__file__), []))
guard.enter_guard()
harness.enter_lock_broker()
def run(*args, **kwargs):
    child = subprocess.Popen([sys.executable, '-c', {child_code!r}])
    deadline = time.monotonic() + 15
    while not Path({str(pid_path)!r}).is_file():
        if time.monotonic() >= deadline:
            raise RuntimeError('child did not start')
        time.sleep(0.02)
    os._exit(23)
with mock.patch.object(harness, 'run_case', side_effect=run):
    sys.exit(harness.main(['--config', {str(self.config_path)!r},
                           '--portable-config', {str(self.portable_path)!r},
                           '--release', 'stable', '--driver', 'vulkan']))
""", encoding="utf-8")
        unowned = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
        process = subprocess.Popen([sys.executable, str(script_path)], cwd=HARNESS_PATH.resolve().parents[2],
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try:
            deadline = time.monotonic() + 15
            while not cleanup_started.is_file() and time.monotonic() < deadline:
                time.sleep(0.02)
            self.assertTrue(cleanup_started.is_file(), "supervisor did not detect the scheduler crash")
            pid = int(pid_path.read_text(encoding="utf-8"))
            with self.assertRaisesRegex(TimeoutError, "release:stable"):
                with harness.resource_locks(["release:stable"], timeout=0.2):
                    self.fail("lane released before the owned process was terminated")
            self.assertIsNone(unowned.poll())
            permit_cleanup.touch()
            stdout, stderr = process.communicate(timeout=20)
            self.assertEqual(process.returncode, 23, stdout + stderr)
            self.assert_process_exited(pid)
            self.assertIsNone(unowned.poll())
            with harness.resource_locks(["release:stable"], timeout=1):
                pass
        finally:
            permit_cleanup.touch()
            if process.poll() is None:
                process.kill()
                process.wait()
            if unowned.poll() is None:
                unowned.kill()
                unowned.wait()

    def test_supervisor_crash_keeps_lane_until_owned_child_exits(self):
        """A killed supervisor must not admit another case while its child may run."""
        self.run_forced_owner_crash("supervisor")

    def test_guardian_crash_stops_owned_processes(self):
        """An unexpectedly killed guardian stops the owned process tree."""
        self.run_forced_owner_crash("guardian")

    def run_forced_owner_crash(self, victim):
        """Exercise forced termination of the supervisor or its lock guardian."""
        self.load_config_file()
        pid_path = self.root / "supervisor-crash-child"
        scheduler_path = self.root / "supervisor-crash-scheduler"
        job_path = self.root / "supervisor-crash-job"
        guardian_path = self.root / "supervisor-crash-guardian"
        supervisor_path = self.root / "supervisor-crash-supervisor"
        script_path = self.root / "supervisor-crash.py"
        child_code = (
            "import os,time; from pathlib import Path; "
            f"Path({str(pid_path)!r}).write_text(str(os.getpid())); time.sleep(30)"
        )
        script_path.write_text(f"""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
from unittest import mock
sys.path.insert(0, {str(HARNESS_PATH.resolve().parents[2])!r})
from scripts import unittest_process_guard as guard
spec = importlib.util.spec_from_file_location('harness', {str(HARNESS_PATH.resolve())!r})
harness = importlib.util.module_from_spec(spec)
spec.loader.exec_module(harness)
harness.ROOT = Path({str(self.root)!r})
harness.LOCK_ROOT = Path({str(harness.LOCK_ROOT)!r})
if guard.GUARD_ENV not in os.environ:
    Path({str(supervisor_path)!r}).write_text(str(os.getpid()))
    original_supervise = guard.supervise
    def remember_guardian(*args, **kwargs):
        configuration = json.loads(kwargs['environment_overrides'][harness.LOCK_BROKER_ENV])
        Path({str(guardian_path)!r}).write_text(str(configuration['pid']))
        return original_supervise(*args, **kwargs)
    guard.supervise = remember_guardian
    if os.name == 'nt':
        original = guard.WindowsJob.__init__
        def remember_job(job, name=None):
            original(job, name)
            if name is None:
                Path({str(job_path)!r}).write_text(job.name)
        guard.WindowsJob.__init__ = remember_job
    sys.exit(harness.supervise_retroarch(Path(__file__), []))
guard.enter_guard()
harness.enter_lock_broker()
Path({str(scheduler_path)!r}).write_text(str(os.getpid()))
def run(*args, **kwargs):
    child = subprocess.Popen([sys.executable, '-c', {child_code!r}])
    child.wait()
    return 'PASS', []
with mock.patch.object(harness, 'run_case', side_effect=run):
    sys.exit(harness.main(['--config', {str(self.config_path)!r},
                           '--portable-config', {str(self.portable_path)!r},
                           '--release', 'stable', '--driver', 'vulkan']))
""", encoding="utf-8")
        contender = """
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
spec = importlib.util.spec_from_file_location('harness', sys.argv[1])
harness = importlib.util.module_from_spec(spec)
spec.loader.exec_module(harness)
harness.LOCK_ROOT = Path(sys.argv[2])
pid = int(sys.argv[3])
print('ready', flush=True)
with harness.owned_resource_locks(['release:stable']):
    if os.name == 'nt':
        import ctypes
        from ctypes import wintypes
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
        kernel.OpenProcess.restype = wintypes.HANDLE
        kernel.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
        kernel.WaitForSingleObject.restype = wintypes.DWORD
        kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
        handle = kernel.OpenProcess(0x100000, False, pid)
        if handle:
            running = kernel.WaitForSingleObject(handle, 0) == 258
            kernel.CloseHandle(handle)
        else:
            error = ctypes.get_last_error()
            if error != 87:
                raise ctypes.WinError(error)
            running = False
    else:
        if sys.platform == 'cygwin':
            state = subprocess.run(['ps', '-p', str(pid)], capture_output=True, text=True, check=False)
            running = len(state.stdout.splitlines()) > 1 and '<defunct>' not in state.stdout
        else:
            state = subprocess.run(['ps', '-o', 'stat=', '-p', str(pid)],
                                   capture_output=True, text=True, check=False)
            running = bool(state.stdout.strip() and not state.stdout.strip().startswith('Z'))
    print(json.dumps({'running': running}), flush=True)
"""
        owner = subprocess.Popen([sys.executable, str(script_path)], cwd=HARNESS_PATH.resolve().parents[2],
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        unowned = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
        challenger = None
        job_handle = None
        guardian_handle = None
        supervisor_handle = None
        child_handle = None
        guardian_pid = None
        supervisor_pid = None
        guardian_suspended = False
        supervisor_suspended = False
        kernel = None
        ntdll = None
        scheduler_pid = None
        try:
            deadline = time.monotonic() + 15
            while not pid_path.is_file() and time.monotonic() < deadline:
                time.sleep(0.02)
            self.assertTrue(pid_path.is_file(), "owned child did not start")
            child_pid = int(pid_path.read_text(encoding="utf-8"))
            scheduler_pid = int(scheduler_path.read_text(encoding="utf-8"))
            guardian_pid = int(guardian_path.read_text(encoding="utf-8"))
            supervisor_pid = int(supervisor_path.read_text(encoding="utf-8"))
            if sys.platform == "win32":
                import ctypes
                from ctypes import wintypes
                kernel = ctypes.WinDLL("kernel32", use_last_error=True)
                kernel.OpenJobObjectW.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR)
                kernel.OpenJobObjectW.restype = wintypes.HANDLE
                kernel.TerminateJobObject.argtypes = (wintypes.HANDLE, wintypes.UINT)
                kernel.TerminateJobObject.restype = wintypes.BOOL
                kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
                kernel.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
                kernel.OpenProcess.restype = wintypes.HANDLE
                kernel.TerminateProcess.argtypes = (wintypes.HANDLE, wintypes.UINT)
                kernel.TerminateProcess.restype = wintypes.BOOL
                kernel.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
                kernel.WaitForSingleObject.restype = wintypes.DWORD
                ntdll = ctypes.WinDLL("ntdll")
                ntdll.NtSuspendProcess.argtypes = (wintypes.HANDLE,)
                ntdll.NtSuspendProcess.restype = ctypes.c_long
                ntdll.NtResumeProcess.argtypes = (wintypes.HANDLE,)
                ntdll.NtResumeProcess.restype = ctypes.c_long
                job_handle = kernel.OpenJobObjectW(0x000C, False, job_path.read_text(encoding="utf-8"))
                if not job_handle:
                    raise ctypes.WinError(ctypes.get_last_error())
                guardian_handle = kernel.OpenProcess(0x100801, False, guardian_pid)
                if not guardian_handle:
                    raise ctypes.WinError(ctypes.get_last_error())
                supervisor_handle = kernel.OpenProcess(0x0801, False, supervisor_pid)
                if not supervisor_handle:
                    raise ctypes.WinError(ctypes.get_last_error())
                child_handle = kernel.OpenProcess(0x100000, False, child_pid)
                if not child_handle:
                    raise ctypes.WinError(ctypes.get_last_error())
            with self.assertRaisesRegex(TimeoutError, "release:stable"):
                with harness.resource_locks(["release:stable"], timeout=0.3):
                    self.fail("lane was not held before the supervisor was stopped")
            if victim == "supervisor":
                challenger = subprocess.Popen(
                    [sys.executable, "-c", contender, str(HARNESS_PATH.resolve()), str(harness.LOCK_ROOT),
                     str(child_pid)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                )
                self.assertEqual(challenger.stdout.readline().strip(), "ready")
                if guardian_handle:
                    self.assertEqual(ntdll.NtSuspendProcess(guardian_handle), 0)
                else:
                    os.kill(guardian_pid, signal.SIGSTOP)
                guardian_suspended = True
                if supervisor_handle:
                    self.assertTrue(kernel.TerminateProcess(supervisor_handle, 1))
                else:
                    os.kill(supervisor_pid, signal.SIGKILL)
                owner.wait(timeout=10)
                self.assertTrue(self.process_is_running(guardian_pid), "guardian exited while suspended")
                self.assertTrue(self.process_is_running(child_pid))
                self.assertIsNone(unowned.poll())
                with self.assertRaisesRegex(TimeoutError, "release:stable"):
                    with harness.resource_locks(["release:stable"], timeout=0.3):
                        self.fail("lane released while guardian cleanup was paused")
                if guardian_handle:
                    self.assertEqual(ntdll.NtResumeProcess(guardian_handle), 0)
                else:
                    os.kill(guardian_pid, signal.SIGCONT)
                guardian_suspended = False
                stdout, stderr = challenger.communicate(timeout=15)
                if child_handle:
                    self.assertNotEqual(challenger.returncode, 0, stdout + stderr)
                    self.assertIn("abandoned RetroArch ownership record", stderr)
                    self.assertEqual(kernel.WaitForSingleObject(child_handle, 10000), 0)
                else:
                    self.assertEqual(challenger.returncode, 0, stdout + stderr)
                    self.assertFalse(json.loads(stdout.strip())["running"],
                                     "the lane was released before the owned child exited")
            else:
                if guardian_handle:
                    self.assertEqual(ntdll.NtSuspendProcess(supervisor_handle), 0)
                    supervisor_suspended = True
                    self.assertTrue(kernel.TerminateProcess(guardian_handle, 1))
                    self.assertEqual(kernel.WaitForSingleObject(guardian_handle, 10000), 0)
                    self.assertTrue(self.process_is_running(child_pid))
                else:
                    os.kill(guardian_pid, signal.SIGKILL)
                    deadline = time.monotonic() + 10
                    while self.process_is_running(guardian_pid) and time.monotonic() < deadline:
                        time.sleep(0.02)
                    self.assertFalse(self.process_is_running(guardian_pid))
                broker = harness.ReleaseLockBroker()
                configuration = json.loads(broker.start())
                try:
                    with mock.patch.object(harness, "LOCK_BROKER", configuration):
                        with self.assertRaisesRegex(OSError, "abandoned RetroArch ownership record"):
                            with harness.owned_resource_locks({"release:stable": True}):
                                self.fail("a stale lease must prevent another case from starting")
                        with harness.owned_resource_locks({"release:nightly": True}):
                            pass
                finally:
                    broker.close()
                if supervisor_suspended:
                    self.assertEqual(ntdll.NtResumeProcess(supervisor_handle), 0)
                    supervisor_suspended = False
                stdout, stderr = owner.communicate(timeout=20)
                self.assertNotEqual(owner.returncode, 0, stdout + stderr)
                self.assertIn("guardian", stderr.lower())
            self.assert_process_exited(child_pid)
            self.assertIsNone(unowned.poll())
            records = list((harness.LOCK_ROOT / "leases").glob("*.json"))
            if victim == "guardian" or (victim == "supervisor" and child_handle):
                self.assertEqual(len(records), 1)
                records[0].unlink()
                with harness.owned_resource_locks(["release:stable"]):
                    pass
            else:
                self.assertEqual(records, [])
        finally:
            if supervisor_suspended:
                ntdll.NtResumeProcess(supervisor_handle)
            if guardian_suspended:
                if guardian_handle:
                    ntdll.NtResumeProcess(guardian_handle)
                elif guardian_pid is not None:
                    os.kill(guardian_pid, signal.SIGCONT)
            if owner.poll() is None:
                if supervisor_handle:
                    kernel.TerminateProcess(supervisor_handle, 1)
                elif supervisor_pid is not None and sys.platform != "win32":
                    try:
                        os.kill(supervisor_pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                owner.kill()
                owner.wait()
            if challenger is not None and challenger.poll() is None:
                challenger.kill()
                challenger.wait()
            if challenger is not None:
                challenger.stdout.close()
                challenger.stderr.close()
            if job_handle:
                kernel.TerminateJobObject(job_handle, 1)
                kernel.CloseHandle(job_handle)
            if guardian_handle:
                kernel.CloseHandle(guardian_handle)
            elif scheduler_pid is not None and sys.platform != "win32":
                try:
                    os.killpg(scheduler_pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            if supervisor_handle:
                kernel.CloseHandle(supervisor_handle)
            if child_handle:
                kernel.CloseHandle(child_handle)
            owner.stdout.close()
            owner.stderr.close()
            if unowned.poll() is None:
                unowned.kill()
                unowned.wait()

    def test_release_isolation_rejects_shared_installation_and_system_directory(self):
        """Reject shared mutable installation and system paths before any case starts."""
        self.config["retroarch"]["nightly"] = self.config["retroarch"]["stable"]
        self.load_config_file()
        with contextlib.redirect_stderr(io.StringIO()), mock.patch.object(harness, "run_case") as run:
            self.assertEqual(harness.main(self.args), 3)
            run.assert_not_called()
        self.config["retroarch"]["nightly"] = "nightly-installation/nightly"
        self.load_config_file()
        (self.root / "vulkan").write_text(f'system_directory = "{self.root / "shared-system"}"\n',
                                          encoding="utf-8")
        with contextlib.redirect_stderr(io.StringIO()), mock.patch.object(harness, "run_case") as run:
            self.assertEqual(harness.main(self.args), 3)
            run.assert_not_called()

    def test_parallel_releases_default_to_all_content(self):
        """Default release lanes overlap even when content has no known extension."""
        self.load_config_file()
        barrier = threading.Barrier(2)
        lock = threading.Lock()
        active = {"stable": 0, "nightly": 0}
        maximum = 0
        started = set()

        def run(executable, *args, **kwargs):
            """Wait for both release lanes to run on arbitrary content."""
            nonlocal maximum
            release = executable.name
            with lock:
                active[release] += 1
                maximum = max(maximum, sum(active.values()))
                first = release not in started
                started.add(release)
            if first:
                barrier.wait(timeout=5)
            time.sleep(0.02)
            with lock:
                active[release] -= 1
            return "PASS", []

        with contextlib.redirect_stdout(io.StringIO()), \
             mock.patch.object(harness, "ROOT", self.root), \
             mock.patch.object(harness.sys, "platform", "win32"), \
             mock.patch.object(harness, "run_case", side_effect=run):
            self.assertEqual(harness.main(self.args), 0)
        self.assertEqual(maximum, 2)

    def test_any_content_and_writable_directories_are_isolated(self):
        """Launch with a private copy of arbitrary content and runtime directories."""
        content = self.root / "game.rom"
        content.write_bytes(b"fixture")
        config_dir = self.root / "config-input"
        config_dir.mkdir()
        (config_dir / "settings.cfg").write_text("config input", encoding="utf-8")
        options = self.root / "core-input.cfg"
        options.write_text("core input", encoding="utf-8")
        (self.root / "vulkan").write_text(
            f'rgui_config_directory = "{config_dir}"\ncore_options_path = "{options}"\n', encoding="utf-8")
        process = mock.Mock()
        process.poll.return_value = None

        def start(command, cwd, stdout, stderr):
            """Inspect the temporary launch inputs while they exist."""
            copied = Path(command[-1])
            self.assertNotEqual(copied, content)
            self.assertEqual(copied.read_bytes(), b"fixture")
            override = Path(command[command.index("--appendconfig") + 1]).read_text(encoding="utf-8")
            for key in ("savefile_directory", "savestate_directory", "cache_directory",
                        "screenshot_directory", "playlist_directory"):
                match = re.search(rf'^{key} = "([^"]+)"$', override, re.MULTILINE)
                self.assertIsNotNone(match)
                self.assertTrue(Path(match.group(1)).is_dir())
            config_match = re.search(r'^rgui_config_directory = "([^"]+)"$', override, re.MULTILINE)
            options_match = re.search(r'^core_options_path = "([^"]+)"$', override, re.MULTILINE)
            self.assertIsNotNone(config_match)
            self.assertIsNotNone(options_match)
            copied_config = Path(config_match.group(1)) / "settings.cfg"
            copied_options = Path(options_match.group(1))
            self.assertEqual(copied_config.read_text(encoding="utf-8"), "config input")
            self.assertEqual(copied_options.read_text(encoding="utf-8"), "core input")
            copied_config.write_text("changed", encoding="utf-8")
            copied_options.write_text("changed", encoding="utf-8")
            (self.root / "case.log").write_text('[DEBUG] [Audio] Started audio driver\n', encoding="utf-8")
            return process

        with mock.patch.object(harness.subprocess, "Popen", side_effect=start):
            self.assertEqual(harness.run_case(
                self.root / "stable", self.root / "vulkan", "vulkan",
                {"core": self.root / "core", "content": content}, self.preset, 1, self.root / "case.log",
            ), ("PASS", []))
        self.assertEqual(content.read_bytes(), b"fixture")
        self.assertEqual((config_dir / "settings.cfg").read_text(encoding="utf-8"), "config input")
        self.assertEqual(options.read_text(encoding="utf-8"), "core input")

    def test_both_backends_dry_run_previews_retroarch_and_librashader(self):
        """Preview every timing-profile size/mode pair alongside RetroArch."""
        self.load_config_file()
        profiles = [{
            "id": 1,
            "name": "sfc",
            "modes": [
                {
                    "name": "ntsc",
                    "pixel_clock_hz": 60098,
                    "field_clocks": {
                        "progressive": {"even": 1000, "odd": 1000},
                        "interlaced": {"even": 1000, "odd": 1000},
                    },
                    "field_rates_hz": {
                        "progressive": {"even": 60.09847, "odd": 60.09914},
                        "interlaced": {"even": 59.86996, "odd": 60.09847},
                    },
                },
                {
                    "name": "pal",
                    "pixel_clock_hz": 50000,
                    "field_clocks": {
                        "progressive": {"even": 1000, "odd": 1000},
                        "interlaced": {"even": 1000, "odd": 1000},
                    },
                    "field_rates_hz": {
                        "progressive": {"even": 50.00697891, "odd": 50.00697891},
                        "interlaced": {"even": 49.84721220, "odd": 50.00650889},
                    },
                },
                {
                    "name": "palm",
                    "pixel_clock_hz": 60098,
                    "field_clocks": {
                        "progressive": {"even": 1000, "odd": 1000},
                        "interlaced": {"even": 1000, "odd": 1000},
                    },
                    "field_rates_hz": {
                        "progressive": {"even": 60.03243, "odd": 60.03310},
                        "interlaced": {"even": 59.80417, "odd": 60.03243},
                    },
                },
                {
                    "name": "paln",
                    "pixel_clock_hz": 50000,
                    "field_clocks": {
                        "progressive": {"even": 1000, "odd": 1000},
                        "interlaced": {"even": 1000, "odd": 1000},
                    },
                    "field_rates_hz": {
                        "progressive": {"even": 50.50271050, "odd": 50.50271050},
                        "interlaced": {"even": 50.34135998, "odd": 50.50223581},
                    },
                },
            ],
            "output_modes": [
                {
                    "size": [320, 240],
                    "interlaced": False,
                    "timing_modes": ["ntsc", "pal", "palm", "paln"],
                },
                {"size": [320, 480], "interlaced": True, "timing_modes": ["ntsc"]},
            ],
            "remaps": [
                {"region_select": "525", "value": 2, "from": "ntsc", "to": "palm"},
                {"region_select": "625", "value": 4, "from": "pal", "to": "paln"},
            ],
        }]
        cli, _ = self.setup_librashader_files(profiles)
        fixture = self.root / "tests" / "share" / "pixmaps" / "sfc" / "ntsc_320x240.png"
        fixture.parent.mkdir(parents=True)
        fixture.touch()
        output = io.StringIO()
        args = self.args + [
            "--backend", "both", "--librashader-cli", str(cli), "--dry-run",
            "--release", "stable", "--driver", "vulkan",
        ]
        with contextlib.redirect_stdout(output), \
             mock.patch.object(harness, "ROOT", self.root), \
             mock.patch.object(harness, "run_case") as retroarch_run, \
             mock.patch.object(harness, "run_librashader_case") as librashader_run:
            result = harness.main(args)
        self.assertEqual(result, 0)
        self.assertEqual(output.getvalue().splitlines(), [
            "PLAN: stable / vulkan / sfc / sfc.slangp",
            f"PLAN: librashader / vulkan / sfc / sfc.slangp / sfc/ntsc / 320x240 / 60.10 FPS / image={fixture} / params=TIMING_MODE=0,REGION_SELECT_525=0,REGION_SELECT_625=0",
            f"PLAN: librashader / vulkan / sfc / sfc.slangp / sfc/pal / 320x240 / 50.01 FPS / image={self.root / 'external' / 'librashader' / 'triangle.png'} / params=TIMING_MODE=0,REGION_SELECT_525=0,REGION_SELECT_625=0",
            f"PLAN: librashader / vulkan / sfc / sfc.slangp / sfc/palm / 320x240 / 60.03 FPS / image={self.root / 'external' / 'librashader' / 'triangle.png'} / params=TIMING_MODE=3,REGION_SELECT_525=3,REGION_SELECT_625=0",
            f"PLAN: librashader / vulkan / sfc / sfc.slangp / sfc/paln / 320x240 / 50.50 FPS / image={self.root / 'external' / 'librashader' / 'triangle.png'} / params=TIMING_MODE=4,REGION_SELECT_525=0,REGION_SELECT_625=5",
            f"PLAN: librashader / vulkan / sfc / sfc.slangp / sfc/ntsc / 320x480 / 59.98 FPS / image={self.root / 'external' / 'librashader' / 'triangle.png'} / params=TIMING_MODE=0,REGION_SELECT_525=0,REGION_SELECT_625=0",
            "Dry run: 1 RetroArch cases and 5 librashader cases; no compiler was launched.",
        ])
        retroarch_run.assert_not_called()
        librashader_run.assert_not_called()
        self.assertFalse((self.root / "var").exists())

    def test_librashader_runs_once_per_driver_not_per_retroarch_release(self):
        """Run both backends without duplicating librashader cases per release."""
        self.load_config_file()
        cli, _ = self.setup_librashader_files()
        with contextlib.redirect_stdout(io.StringIO()), \
             mock.patch.object(harness, "ROOT", self.root), \
             mock.patch.object(harness.sys, "platform", "win32"), \
             mock.patch.object(harness, "run_case", return_value=("PASS", [])) as retroarch_run, \
             mock.patch.object(
                 harness, "run_librashader_case", return_value=("PASS", [])
             ) as librashader_run:
            result = harness.main(
                 self.args + ["--backend", "both", "--librashader-cli", str(cli), "--serial-releases"]
            )
        self.assertEqual(result, 0)
        self.assertEqual(retroarch_run.call_count, 4)
        self.assertEqual(librashader_run.call_count, 2)
        self.assertEqual(
            {call.args[2] for call in librashader_run.call_args_list},
            {"vulkan", "d3d12"},
        )
        self.assertEqual({call.args[7] for call in librashader_run.call_args_list}, {60.1})

    def test_librashader_workers_bound_cases_and_preserve_results(self):
        """Parallel cases overlap without exceeding the bound or sharing outputs and caches."""
        self.load_config_file()
        cli, _ = self.setup_librashader_files()
        for index in range(2, 5):
            (self.preset_dir / f"sfc{index}.slangp").write_text("TIMING_PROFILE = 1.0\n", encoding="utf-8")
        args = self.args + ["--backend", "librashader", "--librashader-cli", str(cli),
                            "--driver", "vulkan", "--timings", "--verbose"]
        results = []
        for workers in (1, 2, 4, None):
            effective_workers = workers or 4
            lock = threading.Lock()
            barrier = threading.Barrier(effective_workers)
            active = 0
            maximum = 0
            calls = []

            def render(*args, **kwargs):
                """Record live renders and create their distinct output artifacts."""
                nonlocal active, maximum
                with lock:
                    active += 1
                    maximum = max(maximum, active)
                    ordinal = len(calls)
                    calls.append((args, kwargs))
                try:
                    if effective_workers > 1 and ordinal < effective_workers:
                        barrier.wait(timeout=10)
                    time.sleep(0.03)
                    output_path, log_path = args[5:7]
                    output_path.parent.mkdir(parents=True, exist_ok=True)
                    output_path.write_bytes(b"fixture")
                    log_path.write_text("fixture", encoding="utf-8")
                    kwargs["timing_path"].write_text("{}", encoding="utf-8")
                    return "PASS", []
                finally:
                    with lock:
                        active -= 1

            output = io.StringIO()
            with self.parallel_librashader_test_platform(), contextlib.redirect_stdout(output), \
                 mock.patch.object(harness, "ROOT", self.root), \
                 mock.patch.object(harness, "run_librashader_case", side_effect=render):
                worker_args = args if workers is None else args + ["--librashader-workers", str(workers)]
                self.assertEqual(harness.main(worker_args), 0)
            self.assertEqual(maximum, effective_workers)
            self.assertEqual(len(calls), 4)
            for position in (5, 6):
                paths = [call_args[position] for call_args, _ in calls]
                self.assertEqual(len(set(paths)), 4)
                self.assertTrue(all(path.is_file() for path in paths))
            self.assertEqual(len({call_kwargs["timing_path"] for _, call_kwargs in calls}), 4)
            if effective_workers == 1:
                self.assertTrue(all("environment" not in call_kwargs for _, call_kwargs in calls))
            else:
                environments = [call_kwargs["environment"] for _, call_kwargs in calls]
                key = "USERPROFILE" if os.name == "nt" else ("HOME" if sys.platform == "darwin" else "XDG_CACHE_HOME")
                self.assertEqual(len({environment[key] for environment in environments}), effective_workers)
                self.assertTrue(all(not Path(environment[key]).exists() for environment in environments))
            results.append(sorted(line.split(" (log:", 1)[0] for line in output.getvalue().splitlines()
                                  if line.startswith("PASS: librashader")))
        self.assertEqual(results[0], results[1])

    def test_librashader_default_workers_respect_platform_cache_support(self):
        """Use serial librashader execution on MSYS-like platforms."""
        for platform, expected in (("win32", 5), ("linux", 5), ("cygwin", 1), ("msys", 1)):
            with self.subTest(platform=platform), mock.patch.object(harness.sys, "platform", platform):
                self.assertEqual(harness.default_librashader_workers(), expected)

    def test_librashader_worker_validation(self):
        """Reject invalid worker counts and controls used without the backend."""
        for args, message in (
            (["--librashader-workers", "0"], "must be a positive integer"),
            (["--librashader-workers", "-1"], "must be a positive integer"),
            (["--librashader-workers", "2"], "requires --backend"),
        ):
            with self.subTest(args=args), contextlib.redirect_stderr(io.StringIO()) as stderr:
                self.assertEqual(harness.main(args), 3)
                self.assertIn(message, stderr.getvalue())
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as exc:
            harness.main(["--librashader-workers", "invalid"])
        self.assertEqual(exc.exception.code, 2)

    @unittest.skipUnless(sys.platform == "cygwin", "MSYS/Cygwin platform check")
    def test_msys_parallel_librashader_is_rejected_during_dry_run(self):
        """Do not claim MSYS/Cygwin can isolate the native Windows CLI cache."""
        self.load_config_file()
        cli, _ = self.setup_librashader_files()
        with contextlib.redirect_stderr(io.StringIO()) as stderr, mock.patch.object(harness, "ROOT", self.root):
            self.assertEqual(harness.main(
                self.args + ["--backend", "librashader", "--librashader-cli", str(cli),
                             "--librashader-workers", "2", "--dry-run"]
            ), 3)
        self.assertIn("cache isolation is unsupported", stderr.getvalue())
        self.assertFalse((self.root / "var").exists())

    @unittest.skipUnless(os.name == "nt", "Windows known-folder verification")
    def test_parallel_librashader_rejects_unisolated_windows_cache(self):
        """Do not start concurrent renders if Windows ignores the private profile."""
        probe = subprocess.CompletedProcess([], 0, json.dumps([str(self.root), str(self.root)]), "")
        with mock.patch.object(harness.subprocess, "run", return_value=probe):
            with self.assertRaisesRegex(ValueError, "known folders do not resolve inside"):
                harness.private_librashader_environment(self.root / "private")

    def test_librashader_cache_isolation_failure_prevents_launch(self):
        """A cache setup error aborts before any compiler process starts."""
        self.load_config_file()
        cli, _ = self.setup_librashader_files()
        with self.parallel_librashader_test_platform(), contextlib.redirect_stderr(io.StringIO()) as stderr, \
             mock.patch.object(harness, "ROOT", self.root), \
             mock.patch.object(harness, "private_librashader_environment", side_effect=ValueError("unsafe cache")), \
             mock.patch.object(harness, "run_librashader_case") as render:
            self.assertEqual(harness.main(
                self.args + ["--backend", "librashader", "--librashader-cli", str(cli),
                             "--librashader-workers", "2"]
            ), 3)
            render.assert_not_called()
        self.assertIn("unsafe cache", stderr.getvalue())
        run_root = self.root / "var" / "librashader-test-runs"
        self.assertFalse(list(run_root.rglob(".librashader-cache-*")))

    def test_parallel_librashader_comparisons_keep_pairs_together(self):
        """Each timing case renders its matching reference before comparison."""
        self.load_config_file()
        cli, image = self.setup_librashader_files()
        database = self.root / "presetdata" / "timing-profiles.json"
        profiles = json.loads(database.read_text(encoding="utf-8"))
        profile = profiles["profiles"][0]
        profile["modes"].append({**profile["modes"][0], "name": "pal"})
        profile["output_modes"][0]["timing_modes"].append("pal")
        database.write_text(json.dumps(profiles), encoding="utf-8")
        reference = self.preset_dir / "reference.slangp"
        reference.write_text("TIMING_PROFILE = 1.0\n", encoding="utf-8")
        args = self.args + [
            "--backend", "librashader", "--librashader-cli", str(cli), "--librashader-workers", "2",
            "--driver", "vulkan", "--system", "sfc", "--preset", self.preset.name,
            "--compare-preset", reference.name,
        ]
        barrier = threading.Barrier(2)
        lock = threading.Lock()
        calls = []

        def render(*args, **kwargs):
            """Record each paired render and fail one reference."""
            with lock:
                calls.append((threading.get_ident(), args, kwargs))
            if args[3] == self.preset:
                barrier.wait(timeout=10)
            if args[3] == reference and "-pal-" in args[5].name:
                return "FAIL", ["reference failed"]
            return "PASS", []

        output = io.StringIO()
        with self.parallel_librashader_test_platform(), contextlib.redirect_stdout(output), \
             mock.patch.object(harness, "ROOT", self.root), \
             mock.patch.object(harness, "run_librashader_case", side_effect=render), \
             mock.patch.object(harness, "compare_center_spots",
                               return_value=((0.1, 0.2, 0.3), (0.1, 0.2, 0.3), 0.0)) as compare:
            self.assertEqual(harness.main(args), 1)
        self.assertEqual(len(calls), 4)
        self.assertEqual(compare.call_count, 1)
        self.assertIn("Summary: PASS=4, XFAIL=0, FAIL=1", output.getvalue())
        for mode in ("ntsc", "pal"):
            paired = [call for call in calls if f"-{mode}-" in call[1][5].name]
            self.assertEqual([call[1][3] for call in paired], [self.preset, reference])
            self.assertEqual(paired[0][0], paired[1][0])
            self.assertIs(paired[0][2]["environment"], paired[1][2]["environment"])
            self.assertEqual(paired[0][1][1], image)
            self.assertEqual(paired[0][1][7:9], paired[1][1][7:9])
            self.assertNotEqual(paired[0][1][5], paired[1][1][5])

    def test_parallel_intermediate_sequences_propagate_errors(self):
        """Parallel cases retain serial stage order and all error classifications."""
        self.load_config_file()
        cli, image = self.setup_librashader_files()
        image.write_bytes(
            b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
            + (800).to_bytes(4, "big") + (600).to_bytes(4, "big")
        )
        self.preset.write_text(
            "TIMING_PROFILE = 1.0\nshaders = 3\n"
            "shader0 = a.slang\nshader1 = b.slang\nshader2 = c.slang\n", encoding="utf-8",
        )
        (self.preset_dir / "sfc2.slangp").write_text(self.preset.read_text(encoding="utf-8"), encoding="utf-8")
        args = self.args + ["--backend", "librashader", "--librashader-cli", str(cli),
                            "--driver", "vulkan", "--librashader-workers", "2", "--intermediates"]
        lock = threading.Lock()
        calls = []

        def render(*args, **kwargs):
            """Inject independent render and timeout errors into stage sequences."""
            with lock:
                calls.append(args[5])
            if args[5].parent.name.startswith("0001-") and args[5].name == "001-b.png":
                raise OSError("render failed")
            if args[5].parent.name.startswith("0002-") and args[5].name == "000-a.png":
                return "TIMEOUT", ["render timed out"]
            return "PASS", []

        output = io.StringIO()
        with self.parallel_librashader_test_platform(), contextlib.redirect_stdout(output), \
             mock.patch.object(harness, "ROOT", self.root), \
             mock.patch.object(harness, "run_librashader_case", side_effect=render):
            self.assertEqual(harness.main(args), 3)
        self.assertIn("Summary: PASS=4, XFAIL=0, FAIL=0, TIMEOUT=1, ERROR=1", output.getvalue())
        self.assertIn("render failed", output.getvalue())
        self.assertIn("render timed out", output.getvalue())
        for prefix in ("0001-", "0002-"):
            paths = [path for path in calls if path.parent.name.startswith(prefix)]
            self.assertEqual([path.name for path in paths], ["002-c.png", "001-b.png", "000-a.png"])
            self.assertEqual(len({path.parent for path in paths}), 1)
        self.assertEqual(len(set(calls)), 6)

    @unittest.skipIf(sys.platform == "cygwin", "parallel cache isolation is unsupported under MSYS/Cygwin")
    def test_parallel_librashader_interruption_stops_workers(self):
        """Interrupting parallel renders stops owned children but not unrelated processes."""
        self.load_config_file()
        cli, _ = self.setup_librashader_files()
        (self.preset_dir / "sfc2.slangp").write_text("TIMING_PROFILE = 1.0\n", encoding="utf-8")
        script_path = self.root / "parallel-librashader-interrupt.py"
        script_path.write_text(f"""
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import time
from unittest import mock
sys.path.insert(0, {str(HARNESS_PATH.resolve().parents[2])!r})
from scripts import unittest_process_guard as guard
spec = importlib.util.spec_from_file_location('harness', {str(HARNESS_PATH.resolve())!r})
harness = importlib.util.module_from_spec(spec)
spec.loader.exec_module(harness)
harness.ROOT = Path({str(self.root)!r})
harness.LOCK_ROOT = Path({str(harness.LOCK_ROOT)!r})
if guard.GUARD_ENV not in os.environ:
    sys.exit(harness.supervise_retroarch(Path(__file__), []))
guard.enter_guard()
harness.enter_lock_broker()
def render(*args, **kwargs):
    marker = Path({str(self.root)!r}) / ('render-pid-' + args[3].stem)
    code = "import os,time; from pathlib import Path; Path(%r).write_text(str(os.getpid())); time.sleep(30)" % str(marker)
    child = subprocess.Popen([sys.executable, '-c', code])
    child.wait()
    return 'PASS', []
with mock.patch.object(harness, 'run_librashader_case', side_effect=render):
    sys.exit(harness.main({self.args!r} + [
        '--backend', 'librashader', '--librashader-cli', {str(cli)!r},
        '--driver', 'vulkan', '--librashader-workers', '2',
    ]))
""", encoding="utf-8")
        flags = ({"creationflags": subprocess.CREATE_NEW_CONSOLE | subprocess.CREATE_NEW_PROCESS_GROUP}
                 if sys.platform == "win32" else {"start_new_session": True})
        unowned = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
        owner = subprocess.Popen([sys.executable, str(script_path)], cwd=HARNESS_PATH.resolve().parents[2],
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, **flags)
        try:
            markers = [self.root / f"render-pid-{preset}" for preset in ("sfc", "sfc2")]
            deadline = time.monotonic() + 15
            while not all(marker.is_file() for marker in markers) and time.monotonic() < deadline:
                time.sleep(0.02)
            self.assertTrue(all(marker.is_file() for marker in markers), "parallel workers did not start")
            pids = [int(marker.read_text(encoding="utf-8")) for marker in markers]
            if sys.platform == "win32":
                sender = """
import ctypes, sys
k = ctypes.WinDLL('kernel32', use_last_error=True)
k.FreeConsole()
if not k.AttachConsole(int(sys.argv[1])): raise ctypes.WinError(ctypes.get_last_error())
if not k.GenerateConsoleCtrlEvent(1, int(sys.argv[1])): raise ctypes.WinError(ctypes.get_last_error())
"""
                subprocess.run([sys.executable, "-c", sender, str(owner.pid)],
                               check=True, capture_output=True, text=True, timeout=10)
            else:
                owner.send_signal(signal.SIGINT)
            stdout, stderr = owner.communicate(timeout=20)
            self.assertEqual(owner.returncode, 130, stdout + stderr)
            for pid in pids:
                deadline = time.monotonic() + 10
                while self.process_is_running(pid) and time.monotonic() < deadline:
                    time.sleep(0.02)
                self.assert_process_exited(pid)
            self.assertIsNone(unowned.poll())
        finally:
            if owner.poll() is None:
                owner.kill()
                owner.wait()
            if unowned.poll() is None:
                unowned.kill()
                unowned.wait()

    def test_ciede2000_reference_values(self):
        """Match published CIEDE2000 examples, including hue wrapping and zero chroma."""
        cases = (
            ((50.0, 2.6772, -79.7751), (50.0, 0.0, -82.7485), 2.0425),
            ((50.0, 3.1571, -77.2803), (50.0, 0.0, -82.7485), 2.8615),
            ((50.0, 0.0, 0.0), (50.0, -1.0, 2.0), 2.3669),
            ((50.0, 2.49, -0.001), (50.0, -2.49, 0.0011), 7.2195),
        )
        for first, second, expected in cases:
            with self.subTest(first=first, second=second):
                self.assertAlmostEqual(harness.ciede2000(first, second), expected, places=4)
                self.assertAlmostEqual(harness.ciede2000(second, first), expected, places=4)
        self.assertAlmostEqual(harness.ciede2000(cases[0][0], cases[0][0]), 0.0)
        self.assertAlmostEqual(harness.srgb_to_lab((1.0, 1.0, 1.0))[0], 100.0, places=4)
        self.assertAlmostEqual(harness.srgb_to_lab((0.0, 0.0, 0.0))[0], 0.0, places=4)

    def test_preset_comparison_runs_matched_cases_and_enforces_threshold(self):
        """Compare paired renders with identical inputs and fail above the threshold."""
        self.preset_dir.joinpath("consumer").mkdir()
        self.preset = self.preset.rename(self.preset_dir / "consumer" / "sfc.slangp")
        self.portable["systems"]["sfc"]["presets"] = ["consumer/*"]
        self.portable_path.write_text(json.dumps(self.portable), encoding="utf-8")
        cli, image = self.setup_librashader_files()
        reference = self.preset_dir / "consumer" / "reference.slangp"
        reference.write_text("TIMING_PROFILE = 1.0\n", encoding="utf-8")
        args = self.args + [
            "--backend", "librashader", "--librashader-cli", str(cli),
            "--driver", "vulkan", "--system", "sfc", "--preset", r"consumer\sfc.slangp",
            "--compare-preset", r"consumer\reference.slangp",
        ]
        for delta, expected in ((1.0, 0), (1.00001, 1)):
            with self.subTest(delta=delta), contextlib.redirect_stdout(io.StringIO()), \
                 mock.patch.object(harness, "ROOT", self.root), \
                 mock.patch.object(harness, "run_librashader_case", return_value=("PASS", [])) as render, \
                 mock.patch.object(harness, "compare_center_spots",
                                   return_value=((0.1, 0.2, 0.3), (0.2, 0.3, 0.4), delta)):
                self.assertEqual(harness.main(args), expected)
                self.assertEqual(render.call_count, 2)
                candidate, baseline = render.call_args_list
                self.assertEqual(candidate.args[3], self.preset)
                self.assertEqual(baseline.args[3], reference)
                self.assertEqual(candidate.args[1], image)
                self.assertEqual(candidate.args[1:3], baseline.args[1:3])
                self.assertEqual(candidate.args[7:9], baseline.args[7:9])
                self.assertFalse(candidate.kwargs["spot_check"])
                self.assertFalse(baseline.kwargs["spot_check"])
        comparisons = list((self.root / "var" / "librashader-test-runs").rglob("*-comparison.json"))
        self.assertEqual(len(comparisons), 2)
        self.assertEqual({json.loads(path.read_text(encoding="utf-8"))["delta_e_2000"]
                          for path in comparisons}, {1.0, 1.00001})

    def test_preset_comparison_rejects_mismatched_profiles_and_reports_failed_render(self):
        """Do not compare mismatched timing cases or accept a failed reference render."""
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(harness.main(["--compare-preset", ""]), 3)
        self.portable_path.write_text(json.dumps(self.portable), encoding="utf-8")
        cli, _ = self.setup_librashader_files()
        reference = self.preset_dir / "reference.slangp"
        reference.write_text("TIMING_PROFILE = 2.0\n", encoding="utf-8")
        args = self.args + [
            "--backend", "librashader", "--librashader-cli", str(cli),
            "--driver", "vulkan", "--system", "sfc", "--preset", self.preset.name,
            "--compare-preset", reference.name,
        ]
        with contextlib.redirect_stderr(io.StringIO()), mock.patch.object(harness, "ROOT", self.root), \
             mock.patch.object(harness, "run_librashader_case") as render:
            self.assertEqual(harness.main(args), 3)
            render.assert_not_called()
        reference.write_text("TIMING_PROFILE = 1.0\n", encoding="utf-8")
        with contextlib.redirect_stdout(io.StringIO()), mock.patch.object(harness, "ROOT", self.root), \
             mock.patch.object(harness, "run_librashader_case",
                               side_effect=[("PASS", []), ("FAIL", ["render failed"])]), \
             mock.patch.object(harness, "compare_center_spots") as compare:
            self.assertEqual(harness.main(args), 1)
            compare.assert_not_called()

    @unittest.skipUnless(shutil.which("magick"), "ImageMagick is required for PNG spot tests")
    def test_color_comparison_measures_center_and_rejects_mismatched_dimensions(self):
        """Ignore the border and alpha while measuring the average center color."""
        reference = self.root / "reference.png"
        candidate = self.root / "candidate.png"
        for path, border in ((reference, "black"), (candidate, "white")):
            subprocess.run([
                "magick", "-size", "100x100", f"xc:{border}", "-fill", "rgb(80,40,20)",
                "-draw", "rectangle 45,45 54,54", str(path),
            ], check=True, capture_output=True)
        subprocess.run(["magick", str(candidate), "-alpha", "on", "-channel", "A",
                        "-evaluate", "set", "0", "+channel", str(candidate)],
                       check=True, capture_output=True)
        first, second, delta = harness.compare_center_spots(reference, candidate, 10)
        self.assertAlmostEqual(delta, 0.0, places=7)
        self.assertAlmostEqual(first[0], 80.0 / 255.0, places=5)
        self.assertEqual(first, second)
        subprocess.run([
            "magick", str(candidate), "-fill", "rgb(200,40,20)",
            "-draw", "rectangle 45,45 54,54", str(candidate),
        ], check=True, capture_output=True)
        self.assertGreater(harness.compare_center_spots(reference, candidate, 10)[2], 1.0)
        subprocess.run(["magick", "-size", "99x100", "xc:white", str(candidate)],
                       check=True, capture_output=True)
        with self.assertRaisesRegex(ValueError, "different dimensions"):
            harness.compare_center_spots(reference, candidate, 10)

    def test_librashader_only_needs_no_local_retroarch_configuration(self):
        """Run librashader using portable mappings without RetroArch paths or logs."""
        self.portable_path.write_text(json.dumps(self.portable), encoding="utf-8")
        cli, _ = self.setup_librashader_files()
        with contextlib.redirect_stdout(io.StringIO()), \
             mock.patch.object(harness, "ROOT", self.root), \
             mock.patch.object(harness, "run_case") as retroarch_run, \
             mock.patch.object(
                 harness, "run_librashader_case", return_value=("PASS", [])
             ) as librashader_run:
            result = harness.main(
                self.args + ["--backend", "librashader", "--librashader-cli", str(cli),
                             "--driver", "vulkan", "--release", "stable"]
            )
        self.assertEqual(result, 0)
        retroarch_run.assert_not_called()
        self.assertEqual(librashader_run.call_count, 1)
        self.assertEqual(librashader_run.call_args.args[3], self.preset)
        self.assertFalse((self.root / "var" / "retroarch-test-logs").exists())

    def test_intermediate_renders_keep_prefixes_and_continue_after_failure(self):
        """Render the full preset then each cumulative prefix, with unique filenames."""
        self.portable_path.write_text(json.dumps(self.portable), encoding="utf-8")
        cli, image = self.setup_librashader_files()
        image.write_bytes(
            b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
            + (800).to_bytes(4, "big") + (600).to_bytes(4, "big")
        )
        self.preset.write_text(
            'TIMING_PROFILE = 1.0\nshaders = "3"\n'
            'shader0 = "../a/frameh.slang"\nshader1 = ..\\b\\frameh.slang\n'
            'scale_type1 = absolute\nscale1 = 2048.0\n'
            'shader2 = ../bezel.slang\ntextures = "BORDER"\nBORDER = "..\\border.png"\n',
            encoding="utf-8",
        )
        args = self.args + [
            "--backend", "librashader", "--librashader-cli", str(cli),
            "--driver", "vulkan", "--intermediates",
        ]
        output = io.StringIO()
        with contextlib.redirect_stdout(output), mock.patch.object(harness, "ROOT", self.root), \
             mock.patch.object(harness, "run_librashader_case") as render:
            self.assertEqual(harness.main(args + ["--dry-run"]), 0)
            self.assertIn(
                "stages: 002-bezel 1920x1080, 001-frameh 2048x2048, 000-frameh 800x600",
                output.getvalue(),
            )
            self.assertFalse((self.root / "var").exists())
            render.assert_not_called()
            render.side_effect = [("FAIL", ["dark"]), ("PASS", []), ("PASS", [])]
            self.assertEqual(harness.main(args), 1)

        calls = render.call_args_list
        self.assertEqual([call.kwargs.get("spot_check", True) for call in calls], [True, False, False])
        self.assertEqual([call.kwargs.get("remove_alpha", False) for call in calls], [False, True, True])
        self.assertEqual(
            [call.kwargs.get("dimensions", harness.LIBRASHADER_VIEWPORT) for call in calls],
            [(1920, 1080), (2048, 2048), (800, 600)],
        )
        self.assertEqual(calls[0].args[3], self.preset)
        self.assertEqual([call.args[1] for call in calls], [image] * 3)
        self.assertEqual(
            [call.args[5].name for call in calls],
            ["002-bezel.png", "001-frameh.png", "000-frameh.png"],
        )
        self.assertEqual(len({call.args[5].parent for call in calls}), 1)
        prefix = calls[1].args[3].read_text(encoding="utf-8")
        self.assertIn("shaders = 2\n", prefix)
        self.assertIn(f'shader0 = "{(self.preset.parent / "../a/frameh.slang").resolve()}"', prefix)
        self.assertIn(f'BORDER = "{(self.preset.parent / "../border.png").resolve()}"', prefix)
        self.assertIn("scale_type_x0 = absolute\nscale_type_y0 = absolute\nscale_x0 = 800\nscale_y0 = 600", prefix)
        self.assertIn("scale_x1 = 2048\nscale_y1 = 2048", prefix)
        self.assertNotIn("scale_type1 = absolute", prefix)
        self.assertNotIn("shader2 =", prefix)
        self.assertIn("TIMING_PROFILE = 1.0", prefix)
        self.assertIn("Summary: PASS=2, XFAIL=0, FAIL=1", output.getvalue())

    def test_intermediate_rejects_missing_passes_and_references(self):
        """Reject ambiguous pass lists rather than silently omitting stages."""
        for contents in ('shaders = 2\nshader0 = a.slang\n', '#reference "base.slangp"\n'):
            with self.subTest(contents=contents):
                self.preset.write_text(contents, encoding="utf-8")
                with self.assertRaises(ValueError):
                    harness.preset_shader_stages(self.preset)

    def test_intermediate_stage_dimensions_follow_preset_scaling(self):
        """Resolve per-axis, common, original, viewport, default and absolute sizes."""
        self.preset.write_text(
            "scale_type0 = source\nscale0 = 0.5\n"
            "scale_type_x1 = source\nscale_x1 = 2\nscale_type_y1 = absolute\nscale_y1 = 3.9\n"
            "scale_type_x2 = viewport\nscale_type_y2 = original\nscale_x2 = 0.5\nscale_y2 = 0.5\n"
            "scale_type3 = source\nscale_type_x3 = absolute\nscale3 = 2\nscale_x3 = 100\n"
            "scale_type4 = absolute\nscale4 = 20000\n",
            encoding="utf-8",
        )
        self.assertEqual(
            harness.preset_stage_sizes(self.preset, 6, (11, 9), (100, 81)),
            [(6, 5), (12, 3), (50, 5), (100, 10), (16384, 16384), (16384, 16384)],
        )

    def test_intermediate_pass_skips_dark_failure_but_reports_luminance(self):
        """Retain dark data outputs without treating them as failed final pictures."""
        output = self.root / "result.png"
        output.write_bytes(
            b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
            + (123).to_bytes(4, "big") + (456).to_bytes(4, "big")
        )
        log = self.root / "result.log"
        with mock.patch.object(
            harness.subprocess, "run",
            return_value=subprocess.CompletedProcess(["librashader-cli"], 0, "", ""),
        ) as run, mock.patch.object(harness, "center_spot_luminance", return_value=0.0):
            result, errors = harness.run_librashader_case(
                self.root / "cli", self.root / "input.png", "d3d12", self.preset, 10,
                output, log, 60.0, spot_check=False, dimensions=(123, 456),
            )
        self.assertEqual((result, errors), ("PASS", []))
        self.assertNotIn("--passes-enabled", run.call_args.args[0])
        self.assertIn("Center spot luminance: 0.0", log.read_text(encoding="utf-8"))
        with mock.patch.object(
            harness.subprocess, "run",
            return_value=subprocess.CompletedProcess(["librashader-cli"], 0, "", ""),
        ), mock.patch.object(harness, "center_spot_luminance") as spot:
            result, errors = harness.run_librashader_case(
                self.root / "cli", self.root / "input.png", "d3d12", self.preset, 10,
                output, log, 60.0, spot_check=False, dimensions=(123, 455),
            )
        self.assertEqual(result, "ERROR")
        self.assertTrue(any("dimensions 123x456 do not match 123x455" in error for error in errors))
        spot.assert_not_called()

    def test_final_spot_requires_luminance_strictly_above_one_percent(self):
        """A final picture exactly at the threshold is not a pass."""
        output = self.root / "result.png"
        output.write_bytes(
            b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
            + (1920).to_bytes(4, "big") + (1080).to_bytes(4, "big")
        )
        with mock.patch.object(
            harness.subprocess, "run",
            return_value=subprocess.CompletedProcess(["librashader-cli"], 0, "", ""),
        ), mock.patch.object(harness, "center_spot_luminance", return_value=0.01):
            result, errors = harness.run_librashader_case(
                self.root / "cli", self.root / "input.png", "d3d12", self.preset, 10,
                output, self.root / "result.log", 60.0,
            )
        self.assertEqual(result, "FAIL")
        self.assertTrue(any("not greater than 1%" in error for error in errors))

    def test_final_render_rejects_wrong_output_dimensions(self):
        """A bright final render must still have the requested viewport size."""
        output = self.root / "result.png"
        output.write_bytes(
            b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
            + (800).to_bytes(4, "big") + (600).to_bytes(4, "big")
        )
        with mock.patch.object(
            harness.subprocess, "run",
            return_value=subprocess.CompletedProcess(["librashader-cli"], 0, "", ""),
        ), mock.patch.object(harness, "center_spot_luminance", return_value=0.5) as spot:
            result, errors = harness.run_librashader_case(
                self.root / "cli", self.root / "input.png", "vulkan", self.preset, 10,
                output, self.root / "result.log", 60.0,
            )
        self.assertEqual(result, "ERROR")
        self.assertTrue(any("dimensions 800x600 do not match 1920x1080" in error for error in errors))
        spot.assert_not_called()

    def test_librashader_only_supports_explicit_system_without_portable_mappings(self):
        """Use an explicit system with standalone generic presets and no local config."""
        self.portable["systems"] = {}
        self.preset.rename(self.preset_dir / "aaa-generic-bezel.slangp")
        self.preset = self.preset_dir / "aaa-generic-bezel.slangp"
        self.portable_path.write_text(json.dumps(self.portable), encoding="utf-8")
        cli, _ = self.setup_librashader_files()
        output = io.StringIO()
        with contextlib.redirect_stdout(output), mock.patch.object(harness, "ROOT", self.root):
            result = harness.main(
                self.args + ["--backend", "librashader", "--librashader-cli", str(cli),
                             "--system", "sfc", "--driver", "vulkan", "--dry-run"]
            )
        self.assertEqual(result, 0)
        self.assertIn("0 RetroArch cases and 1 librashader cases", output.getvalue())
        self.assertIn("aaa-generic-bezel.slangp", output.getvalue())

    def test_librashader_prefers_preset_profile_and_falls_back_for_standalone(self):
        """Use the selected preset's profile, or its system profile when absent."""
        self.setup_librashader_files(preset_profile="2.0")
        with mock.patch.object(harness, "ROOT", self.root):
            self.assertEqual(harness.preset_timing_profile_id(self.preset, "sfc"), 2)
            self.preset.write_text("", encoding="utf-8")
            self.assertEqual(harness.preset_timing_profile_id(self.preset, "sfc"), 1)

    def test_librashader_fixtures_follow_the_preset_timing_profile(self):
        """Use the fixture folder of the system that owns the preset's profile."""
        for system, identifier in (("sfc", 1), ("generic", 3)):
            base = self.root / "presetdata" / "params" / "sys" / system / "base.json"
            base.parent.mkdir(parents=True, exist_ok=True)
            base.write_text(json.dumps({"parameters": {"TIMING_PROFILE": float(identifier)}}),
                            encoding="utf-8")
        with mock.patch.object(harness, "ROOT", self.root):
            self.assertEqual(harness.fixture_system(3, "sfc"), "generic")
            self.assertEqual(harness.fixture_system(1, "sfc"), "sfc")
            self.assertEqual(harness.fixture_system(9, "sfc"), "sfc")

    def test_librashader_fps_uses_profile_field_rates(self):
        """Average and round the timing database's explicit field rates."""
        repository = HARNESS_PATH.resolve().parents[2]
        profiles = harness.load_timing_profiles(repository / "presetdata" / "timing-profiles.json")
        fallback_image = self.root / "triangle.png"
        profile_cases = harness.profile_input_cases(profiles[1], "sfc", fallback_image)
        rates = {
            (case["mode_name"], case["size"], case["frames_per_second"])
            for case in profile_cases
        }
        self.assertIn(("ntsc", (256, 224), 60.1), rates)
        self.assertIn(("pal", (256, 224), 50.01), rates)
        self.assertIn(("ntsc", (256, 448), 59.98), rates)

    def test_librashader_profiles_define_rates_for_supported_output_scans(self):
        """Every timing database output mode has explicit rates for its scan type."""
        repository = HARNESS_PATH.resolve().parents[2]
        profiles = harness.load_timing_profiles(repository / "presetdata" / "timing-profiles.json")
        fallback_image = self.root / "triangle.png"
        for profile in profiles.values():
            with self.subTest(profile=profile["name"]):
                cases = harness.profile_input_cases(profile, "sfc", fallback_image)
                self.assertTrue(cases)

    def test_arcade_cases_render_at_each_fixture_rate_and_aspect(self):
        """Arcade cases pass the fixture's size, unrounded rate and source aspect to the CLI."""
        cases = harness.arcade_input_cases()
        inputs = {(case["size"], case["frames_per_second"], case["aspect_ratio"]) for case in cases}
        self.assertIn(((320, 224), 59.185606, 4 / 3), inputs)
        self.assertIn(((320, 224), 59.185606, 3 / 4), inputs)
        self.assertEqual([case["rotation"] for case in cases if case["aspect_ratio"] == 3 / 4], [1])
        self.assertIn(((320, 224), 59.185606, 3 / 2), inputs)
        self.assertIn(((1024, 768), 60.0, 4 / 3), inputs)
        self.assertEqual(len(inputs), 9)
        self.assertTrue(all(case["image"].is_file() for case in cases))

        with mock.patch.object(harness.subprocess, "run",
                               return_value=subprocess.CompletedProcess([], 1, "", "no render")) as run:
            harness.run_librashader_case(
                self.root / "cli", cases[0]["image"], "vulkan", self.preset, 10,
                self.root / "arcade.png", self.root / "arcade.log", 59.185606, aspect_ratio=3 / 4, rotation=1,
            )
        command = run.call_args.args[0]
        self.assertEqual(command[command.index("--frames-per-second") + 1], "59.185606")
        self.assertEqual(command[command.index("--aspect-ratio") + 1], "0.75")
        self.assertEqual(command[command.index("--rotation") + 1], "1")

    def test_librashader_case_requires_png_and_reports_cli_failures(self):
        """Accept rendered PNGs and surface a nonzero CLI diagnostic."""
        cli = self.root / "librashader-cli"
        image = self.root / "triangle.png"
        output = self.root / "result.png"
        log = self.root / "result.log"

        def successful_render(command, **kwargs):
            """Write a PNG header as the CLI's rendered output."""
            Path(command[command.index("--out") + 1]).write_bytes(
                b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
                + (1920).to_bytes(4, "big") + (1080).to_bytes(4, "big")
            )
            return subprocess.CompletedProcess(command, 0, "", "")

        with mock.patch.object(harness, "ROOT", self.root), \
             mock.patch.object(harness.subprocess, "run", side_effect=successful_render) as run, \
             mock.patch.object(harness, "center_spot_luminance", return_value=0.5):
            result, errors = harness.run_librashader_case(
                cli, image, "d3d12", self.preset, 10, output, log, 59.94,
                {"TIMING_MODE": 3.0, "REGION_SELECT_525": 3.0, "REGION_SELECT_625": 0.0},
            )
        self.assertEqual((result, errors), ("PASS", []))
        command = run.call_args.args[0]
        self.assertIn("--runtime", command)
        self.assertEqual(command[command.index("--runtime") + 1], "d3d12")
        self.assertEqual(command[command.index("--frame") + 1], "1")
        self.assertEqual(command[command.index("--dimensions") + 1], "1920x1080")
        self.assertEqual(command[command.index("--frames-per-second") + 1], "59.94")
        self.assertEqual(
            command[command.index("--params") + 1],
            "TIMING_MODE=3,REGION_SELECT_525=3,REGION_SELECT_625=0",
        )
        self.assertTrue(log.is_file())

        with mock.patch.object(
            harness.subprocess, "run",
            return_value=subprocess.CompletedProcess(["librashader-cli"], 1, "", "shader failed"),
        ):
            result, errors = harness.run_librashader_case(
                cli, image, "vulkan", self.preset, 10,
                self.root / "failed.png", self.root / "failed.log", 50.0,
            )
        self.assertEqual(result, "FAIL")
        self.assertIn("shader failed", errors)

    def test_librashader_reports_spot_measurement_errors(self):
        """Report a missing image tool as an error rather than accepting the render."""
        output = self.root / "result.png"
        output.write_bytes(
            b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
            + (1920).to_bytes(4, "big") + (1080).to_bytes(4, "big")
        )
        with mock.patch.object(
            harness.subprocess, "run",
            return_value=subprocess.CompletedProcess(["librashader-cli"], 0, "", ""),
        ), mock.patch.object(harness, "center_spot_luminance", side_effect=FileNotFoundError("magick")):
            result, errors = harness.run_librashader_case(
                self.root / "cli", self.root / "input.png", "d3d12", self.preset, 10,
                output, self.root / "result.log", 60.0,
            )
        self.assertEqual(result, "ERROR")
        self.assertTrue(any("magick" in error for error in errors))

    @unittest.skipUnless(shutil.which("magick"), "ImageMagick is required for PNG tests")
    def test_intermediate_discards_alpha_without_compositing(self):
        """Preserve transparent RGB in intermediate PNGs and leave final output alone."""
        output = self.root / "result.png"
        subprocess.run(
            ["magick", "-size", "10x10", "xc:rgba(80,40,20,0)", str(output)],
            check=True, capture_output=True,
        )
        original = output.read_bytes()
        real_run = subprocess.run

        def run_command(command, **kwargs):
            """Run ImageMagick while simulating the CLI render."""
            if command[0] == "magick":
                return real_run(command, **kwargs)
            return subprocess.CompletedProcess(command, 0, "", "")

        with mock.patch.object(harness.subprocess, "run", side_effect=run_command):
            result, errors = harness.run_librashader_case(
                self.root / "cli", self.root / "input.png", "d3d12", self.preset, 10,
                output, self.root / "result.log", 60.0, spot_check=False,
                dimensions=(10, 10), remove_alpha=True,
            )
        self.assertEqual((result, errors), ("PASS", []))
        converted = subprocess.run(
            ["magick", str(output), "-format", "%[pixel:p{0,0}]", "info:"],
            check=True, capture_output=True, text=True,
        ).stdout
        self.assertEqual(converted, "srgb(80,40,20)")

        output.write_bytes(original)
        with mock.patch.object(harness.subprocess, "run", side_effect=run_command):
            result, errors = harness.run_librashader_case(
                self.root / "cli", self.root / "input.png", "d3d12", self.preset, 10,
                output, self.root / "final.log", 60.0, dimensions=(10, 10),
            )
        self.assertEqual((result, errors), ("PASS", []))
        self.assertEqual(output.read_bytes(), original)

    def test_intermediate_alpha_removal_failure_is_reported(self):
        """A conversion failure leaves the render intact and reports an error."""
        output = self.root / "result.png"
        original = (
            b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
            + (10).to_bytes(4, "big") + (10).to_bytes(4, "big")
        )
        output.write_bytes(original)

        def run_command(command, **kwargs):
            """Simulate a successful render followed by a failed conversion."""
            if command[0] == "magick":
                return subprocess.CompletedProcess(command, 1, "", "conversion failed")
            return subprocess.CompletedProcess(command, 0, "", "")

        log = self.root / "result.log"
        with mock.patch.object(harness.subprocess, "run", side_effect=run_command), \
             mock.patch.object(harness, "center_spot_luminance", return_value=0.5):
            result, errors = harness.run_librashader_case(
                self.root / "cli", self.root / "input.png", "d3d12", self.preset, 10,
                output, log, 60.0, spot_check=False, dimensions=(10, 10), remove_alpha=True,
            )
        self.assertEqual(result, "ERROR")
        self.assertTrue(any("conversion failed" in error for error in errors))
        self.assertIn("conversion failed", log.read_text(encoding="utf-8"))
        self.assertEqual(output.read_bytes(), original)

    @unittest.skipUnless(shutil.which("magick"), "ImageMagick is required for PNG spot tests")
    def test_librashader_center_spot_threshold_and_invalid_png(self):
        """Check the central spot, strict threshold, logging, and unreadable outputs."""
        output = self.root / "result.png"
        log = self.root / "result.log"
        cases = (
            ("white bezel", "white", ["-fill", "black", "-draw", "rectangle 45,45 54,54"], "FAIL"),
            ("below threshold", "rgb(2,2,2)", [], "FAIL"),
            ("above threshold", "rgb(3,3,3)", [], "PASS"),
        )
        for name, background, drawing, expected in cases:
            with self.subTest(name=name):
                subprocess.run(
                    ["magick", "-size", "100x100", f"xc:{background}", *drawing, str(output)],
                    check=True, capture_output=True,
                )
                render = subprocess.CompletedProcess(["librashader-cli"], 0, "", "")
                real_run = subprocess.run

                def run_command(command, **kwargs):
                    """Run ImageMagick but simulate the librashader render."""
                    if command[0] == "magick":
                        return real_run(command, **kwargs)
                    return render

                with mock.patch.object(harness.subprocess, "run", side_effect=run_command):
                    result, errors = harness.run_librashader_case(
                        self.root / "cli", self.root / "input.png", "d3d12", self.preset,
                        10, output, log, 60.0, dimensions=(100, 100),
                    )
                self.assertEqual(result, expected)
                self.assertIn("Center spot luminance:", log.read_text(encoding="utf-8"))
                if expected == "FAIL":
                    self.assertTrue(any("not greater than 1%" in error for error in errors))

        output.write_bytes(b"\x89PNG\r\n\x1a\n")
        real_run = subprocess.run

        def run_command(command, **kwargs):
            """Run ImageMagick but simulate the librashader render."""
            if command[0] == "magick":
                return real_run(command, **kwargs)
            return subprocess.CompletedProcess(command, 0, "", "")

        with mock.patch.object(harness.subprocess, "run", side_effect=run_command):
            result, errors = harness.run_librashader_case(
                self.root / "cli", self.root / "input.png", "d3d12", self.preset,
                10, output, log, 60.0,
            )
        self.assertEqual(result, "ERROR")
        self.assertTrue(any("Could not validate output dimensions" in error for error in errors))

    def test_exited_process_without_success_is_error(self):
        """Report an unexpected process exit as an error."""

        process = mock.Mock()
        process.poll.return_value = 1
        with mock.patch.object(harness.subprocess, "Popen", return_value=process):
            result, _ = harness.run_case(
                self.root / "stable", self.root / "vulkan", "vulkan",
                {"core": self.root / "core", "content": self.root / "content"},
                self.preset, 1, self.root / "missing.log",
            )
        self.assertEqual(result, "ERROR")
        process.terminate.assert_not_called()


if __name__ == "__main__":
    unittest.main()
