"""Focused tests for the RetroArch compilation harness."""

import importlib.util
import contextlib
import io
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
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

        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.preset_dir = self.root / "presets"
        self.preset_dir.mkdir()
        self.preset = self.preset_dir / "sfc.slangp"
        self.preset.touch()
        for name in ("stable", "nightly", "vulkan", "d3d12", "core", "content"):
            (self.root / name).touch()
        self.config = {
            "retroarch": {"stable": "stable", "nightly": "nightly"},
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
            "consumer/pceav-send.slangp": "pce",
            "professional/pceav-send.slangp": "pce",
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

    def test_legacy_local_portable_settings_are_rejected(self):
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
        args = self.args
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
            self.assertEqual(command[command.index("-L") + 1:], [str(self.root / "core"), str(self.root / "content")])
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
            result = harness.main(self.args)
        self.assertEqual(result, 0)
        self.assertEqual(run.call_count, 8)
        self.assertEqual({call.args[0].name for call in run.call_args_list}, {"stable", "nightly"})
        self.assertEqual({call.args[2] for call in run.call_args_list}, {"vulkan", "d3d12"})
        self.assertEqual({call.args[4] for call in run.call_args_list}, {self.preset, second})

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
            f"PLAN: librashader / vulkan / sfc / sfc.slangp / sfc/ntsc / 320x240 / 60.10 FPS / image={fixture} / params=TIMING_MODE=0,REGION_SELECT_525=1,REGION_SELECT_625=1",
            f"PLAN: librashader / vulkan / sfc / sfc.slangp / sfc/pal / 320x240 / 50.01 FPS / image={self.root / 'external' / 'librashader' / 'triangle.png'} / params=TIMING_MODE=0,REGION_SELECT_525=1,REGION_SELECT_625=1",
            f"PLAN: librashader / vulkan / sfc / sfc.slangp / sfc/palm / 320x240 / 60.03 FPS / image={self.root / 'external' / 'librashader' / 'triangle.png'} / params=TIMING_MODE=0,REGION_SELECT_525=3,REGION_SELECT_625=1",
            f"PLAN: librashader / vulkan / sfc / sfc.slangp / sfc/paln / 320x240 / 50.50 FPS / image={self.root / 'external' / 'librashader' / 'triangle.png'} / params=TIMING_MODE=0,REGION_SELECT_525=1,REGION_SELECT_625=5",
            f"PLAN: librashader / vulkan / sfc / sfc.slangp / sfc/ntsc / 320x480 / 59.98 FPS / image={self.root / 'external' / 'librashader' / 'triangle.png'} / params=TIMING_MODE=0,REGION_SELECT_525=1,REGION_SELECT_625=1",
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
                self.args + ["--backend", "both", "--librashader-cli", str(cli)]
            )
        self.assertEqual(result, 0)
        self.assertEqual(retroarch_run.call_count, 4)
        self.assertEqual(librashader_run.call_count, 2)
        self.assertEqual(
            {call.args[2] for call in librashader_run.call_args_list},
            {"vulkan", "d3d12"},
        )
        self.assertEqual({call.args[7] for call in librashader_run.call_args_list}, {60.1})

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
                {"TIMING_MODE": 0.0, "REGION_SELECT_525": 3.0, "REGION_SELECT_625": 1.0},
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
            "TIMING_MODE=0,REGION_SELECT_525=3,REGION_SELECT_625=1",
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
