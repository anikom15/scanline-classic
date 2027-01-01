"""Tests for full and trimmed distribution build workflows."""

import contextlib
import importlib.util
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest import mock

import build


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("build_trim", ROOT / "build-trim.py")
build_trim = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(build_trim)


class BuildTests(unittest.TestCase):
    """Test isolated build preparation, normalization, and orchestration."""

    def test_pro_hr_preset_derives_from_professional_source(self):
        """High-resolution presets reuse professional routes and TVL settings."""
        source = {
            "filename": "famicom",
            "type": "professional",
            "pipelines": [
                "send/sys/rf-transmit.json",
                "send/disp/cv-sd.json",
                "disp/crt-cv-sd.json",
            ],
            "parameter_sets": ["disp/trinitron.json", "disp/tvl-p-9.json"],
        }
        derived = build.derive_pro_hr_preset(source)
        self.assertEqual(derived["filename"], "famicom")
        self.assertEqual(derived["type"], "pro-hr")
        self.assertIn("disp/crt-cv-hr.json", derived["pipelines"])
        self.assertNotIn("disp/crt-cv-sd.json", derived["pipelines"])
        self.assertIn("disp/tvl-p-9-hr.json", derived["parameter_sets"])
        self.assertNotIn("disp/tvl-p-9.json", derived["parameter_sets"])

    def test_beam_pipelines_require_mipmapped_input(self):
        """The temporary beam mip-count workaround requires full mip chains."""
        pipelines = ROOT / "presetdata" / "pipelines"
        beam_shaders = {"beam", "beam-vga"}
        found = set()
        for path in pipelines.rglob("*.json"):
            pipeline = json.loads(path.read_text(encoding="utf-8"))
            for name, shader in pipeline.get("shaders", {}).items():
                if shader in beam_shaders:
                    found.add(shader)
                    self.assertIs(pipeline.get("options", {}).get(name, {}).get("mipmap_input"), True, path)
        self.assertTrue({"beam", "beam-vga"}.issubset(found))

    def test_prepare_out_copies_sources_without_ide_prototypes(self):
        """Only runtime shader sources and requested top-level files are copied."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            include = root / "shaders" / "include"
            include.mkdir(parents=True)
            (include / "filter-taps.inc").write_text("prototype", encoding="utf-8")
            references = ("p64-real.inc", "p64-width.inc", "p64-profile.inc", "p64-raster.inc",
                          "p64-sampling.inc", "p64-phase.inc", "p64-phase-fast.inc")
            for name in references:
                (include / name).write_text("reference", encoding="utf-8")
            (include / "runtime.inc").write_text("runtime", encoding="utf-8")
            (root / "README.md").write_text("readme", encoding="utf-8")
            out = root / "out"
            out.mkdir()
            (out / "stale").write_text("stale", encoding="utf-8")
            with mock.patch.multiple(build, ROOT=str(root), OUT=str(out),
                                     PRESETS_OUT=str(out / "presets"),
                                     top_files=["README.md"], top_dirs=["shaders"]):
                build.prepare_out_folder()
            self.assertTrue((out / "presets").is_dir())
            self.assertFalse((out / "stale").exists())
            self.assertFalse((out / "shaders" / "include" / "filter-taps.inc").exists())
            for name in references:
                self.assertFalse((out / "shaders" / "include" / name).exists(), name)
            self.assertEqual((out / "shaders" / "include" / "runtime.inc").read_text(), "runtime")
            self.assertEqual((out / "README.md").read_text(), "readme")

    def test_normalize_preset_paths_and_final_scale_only(self):
        """Normalize legacy references without removing earlier-pass scaling."""
        with tempfile.TemporaryDirectory() as directory:
            preset = Path(directory) / "example.slangp"
            preset.write_text(
                "shaders = 2\nshader0 = ../../../shaders/a.slang\n"
                "scale_type0 = source\nscale_type1 = viewport\nscale_type_x1 = source\n",
                encoding="utf-8",
            )
            with mock.patch.object(build, "PRESETS_OUT", directory):
                build.normalize_flat_preset_paths()
            text = preset.read_text(encoding="utf-8")
            self.assertIn("shader0 = ..\\..\\shaders/a.slang", text)
            self.assertIn("scale_type0 = source", text)
            self.assertNotIn("scale_type1 =", text)
            self.assertNotIn("scale_type_x1 =", text)

    def test_run_presetgen_retries_locked_input_with_staged_shaders(self):
        """Generate each input and wait before retrying the one that hit a lock."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            data = root / "presetdata"
            (data / "input" / "nested").mkdir(parents=True)
            (data / "input" / "one.json").write_text("{}", encoding="utf-8")
            (data / "input" / "nested" / "two.JSON").write_text("{}", encoding="utf-8")
            (data / "presetgen.json").write_text(
                json.dumps({"pipeline_root": "pipelines", "parameter_root": "params"}),
                encoding="utf-8",
            )
            out = root / "out"
            (out / "shaders").mkdir(parents=True)
            (out / "shaders" / "generated.inc").write_text("generated", encoding="utf-8")
            captured = []

            def run(command, *, check, **kwargs):
                """Inspect the staged configuration while its temporary directory exists."""
                self.assertTrue(check)
                config = json.loads(Path(command[command.index("--config") + 1]).read_text())
                self.assertEqual((Path(config["root_path"]) / "generated.inc").read_text(), "generated")
                self.assertEqual(config["pipeline_root"], str(data / "pipelines"))
                name = Path(command[command.index("--input") + 1]).name
                captured.append(name)
                if name == "one.json" and captured.count(name) == 1:
                    raise subprocess.CalledProcessError(
                        1, command,
                        stderr="PermissionError: [WinError 5] Access is denied: "
                        "'C:\\\\out\\\\shaders\\\\.shader-copy.lock'\n",
                    )
                return subprocess.CompletedProcess(command, 0, stderr="")

            with mock.patch.multiple(build, ROOT=str(root), OUT=str(out), PRESETDATA=str(data)), \
                 mock.patch.object(build, "get_python_executable", return_value="python"), \
                 mock.patch.object(build.subprocess, "run", side_effect=run), \
                 mock.patch.object(build.time, "sleep") as wait:
                build.run_presetgen(jobs=2)
            self.assertCountEqual(captured, ["one.json", "one.json", "two.JSON"])
            wait.assert_called_once_with(0.1)

    def test_build_rejects_strict_structure_without_shader_lint(self):
        """Invalid lint combinations fail before output is modified."""
        with mock.patch.object(build.sys, "argv", ["build.py", "--strict-structure"]), \
             mock.patch.object(build, "prepare_out_folder") as prepare, \
             contextlib.redirect_stdout(io.StringIO()), \
             self.assertRaises(SystemExit) as caught:
            build.main()
        self.assertEqual(caught.exception.code, 2)
        prepare.assert_not_called()

    def test_lint_subprocess_failure_stops_build(self):
        """A failing linter must not be reported as a successful build."""
        with mock.patch.object(build, "get_python_executable", return_value="python"), \
             mock.patch.object(build.subprocess, "run", side_effect=subprocess.CalledProcessError(1, "lint")), \
             contextlib.redirect_stdout(io.StringIO()), \
             self.assertRaises(SystemExit) as caught:
            build.run_python_lint()
        self.assertEqual(caught.exception.code, 1)


class TrimBuildTests(unittest.TestCase):
    """Test trim rules and the resulting isolated distribution."""

    def test_trim_rules_keep_examples_and_apply_patterns(self):
        """Rule matches cannot remove documented example presets."""
        with tempfile.TemporaryDirectory() as directory:
            rules_path = Path(directory) / "rules.txt"
            rules_path.write_text("# comment\n\n*\n", encoding="utf-8")
            rules = build_trim.load_trim_rules(rules_path)
        self.assertEqual(rules, ["*"])
        for name in ("sfc.slangp", "snes-rgb.slangp", "aaa-generic.slangp"):
            self.assertFalse(build_trim.should_remove_preset(Path(name), rules))
        self.assertTrue(build_trim.should_remove_preset(Path("psx.slangp"), rules))

    def test_copy_and_trim_preserves_source_and_rewrites_presets(self):
        """Trimming removes selected assets only from the copied distribution."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            out = root / "out"
            preset_dir = out / "presets" / "consumer"
            preset_dir.mkdir(parents=True)
            (preset_dir / "sfc.slangp").write_text("image = mask.png\n", encoding="utf-8")
            (preset_dir / "psx.slangp").write_text("image = mask.png\n", encoding="utf-8")
            (out / "doc").mkdir()
            (out / "doc" / "PARAMETERS.md").write_text("keep", encoding="utf-8")
            (out / "doc" / "other.md").write_text("remove", encoding="utf-8")
            (out / "share").mkdir()
            (out / "share" / "mask.png").write_bytes(b"png")
            (out / "share" / "mask.jpg").write_bytes(b"jpg")
            rules = root / "rules.txt"
            rules.write_text("psx*\n", encoding="utf-8")
            trimmed = root / "trimmed"
            with mock.patch.multiple(build_trim, OUT=out, OUT_TRIM=trimmed, TRIM_RULES_FILE=rules), \
                 contextlib.redirect_stdout(io.StringIO()):
                build_trim.copy_and_trim()
            self.assertEqual((preset_dir / "sfc.slangp").read_text(), "image = mask.png\n")
            self.assertTrue((preset_dir / "psx.slangp").exists())
            self.assertEqual((trimmed / "presets" / "consumer" / "sfc.slangp").read_text(),
                             "image = mask.jpg\n")
            self.assertFalse((trimmed / "presets" / "consumer" / "psx.slangp").exists())
            self.assertFalse((trimmed / "share" / "mask.png").exists())
            self.assertTrue((trimmed / "share" / "mask.jpg").exists())
            self.assertTrue((trimmed / "doc" / "PARAMETERS.md").exists())
            self.assertFalse((trimmed / "doc" / "other.md").exists())

    def test_missing_source_exits_with_failure(self):
        """A trim build with no full distribution exits nonzero."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with mock.patch.multiple(build_trim, OUT=root / "missing", OUT_TRIM=root / "trimmed"), \
                 contextlib.redirect_stdout(io.StringIO()), \
                 self.assertRaises(SystemExit) as caught:
                build_trim.copy_and_trim()
        self.assertEqual(caught.exception.code, 1)


if __name__ == "__main__":
    unittest.main()
