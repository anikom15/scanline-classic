"""Tests for standalone shader compilation preset inputs."""

import importlib.util
import json
from pathlib import Path
import re
import tempfile
import unittest
from unittest import mock

from jsonschema import validate
from scripts import generate_timing_profiles


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "build_shader_presets", ROOT / "tests" / "harness" / "build-shader-presets.py"
)
harness = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(harness)


class ShaderCompilationPresetTests(unittest.TestCase):
    """Verify coverage and the generated standalone preset structure."""

    def test_release_and_driver_options_are_isolated(self):
        """Each generated target uses its explicit shader options."""
        catalog = harness.load_catalog()
        selected = ["bezel.slang"]
        expected = {
            "stable-vulkan": "#define OPTION_STABLE_HDR 0\n#define ENABLE_MIPMAPPING\n",
            "stable-d3d12": "#define OPTION_STABLE_HDR 0\n",
            "nightly-vulkan": "#define ENABLE_MIPMAPPING\n#define ENABLEHDR_PRESENT\n",
            "nightly-d3d12": "#define ENABLE_MIPMAPPING\n#define ENABLEHDR_PRESENT\n",
        }
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            for target, options in expected.items():
                with self.subTest(target=target):
                    target_output = output / target
                    (target_output / "config").mkdir(parents=True)
                    (target_output / "config" / "options.cfg").write_text("stale\n", encoding="utf-8")
                    harness.build_presets(catalog, selected, target_output, harness.OPTIONS / f"{target}.cfg")
                    self.assertEqual((target_output / "config" / "options.cfg").read_text(encoding="utf-8"), options)
                    self.assertTrue((target_output / "presets" / "shaders" /
                                     "aaa-generic-bezel.slangp").is_file())
                    portable = json.loads((ROOT / ".vscode" /
                                           f"retroarch.shaders-{target}.json").read_text(encoding="utf-8"))
                    self.assertEqual((ROOT / ".vscode" / portable["preset_dir"]).resolve(),
                                     (ROOT / "var" / "shader-compilation" / target / "presets").resolve())

    def test_cli_selects_only_requested_release_driver_pairs(self):
        """Repeatable selectors choose the corresponding independent config."""
        with mock.patch.object(harness, "build_presets") as generate:
            result = harness.main(["--shader", "bezel.slang", "--release", "stable", "--driver", "vulkan"])
        self.assertEqual(result, 0)
        generate.assert_called_once_with(mock.ANY, ["bezel.slang"], harness.OUTPUT / "stable-vulkan",
                                         harness.OPTIONS / "stable-vulkan.cfg")

    def test_catalog_covers_each_shader_and_its_sampler_dependencies(self):
        """Every source shader has one harness and all named samplers are supplied."""
        catalog = harness.load_catalog()
        shaders = {path.relative_to(ROOT / "shaders").as_posix()
                   for path in (ROOT / "shaders").rglob("*.slang")}
        self.assertEqual(set(catalog), shaders)
        sampler_pattern = re.compile(r"\buniform\s+[iu]?sampler\w*\s+(\w+)")
        for shader, dependencies in catalog.items():
            with self.subTest(shader=shader):
                source = (ROOT / "shaders" / shader).read_text(encoding="utf-8")
                samplers = set(sampler_pattern.findall(source))
                supplied = {"Source", "Original", *dependencies}
                supplied.update(name + "Feedback" for name in dependencies)
                self.assertFalse(samplers - supplied, samplers - supplied)

    def test_all_generated_inputs_are_valid_and_have_one_subject(self):
        """Generate schema-valid inputs with only stock stubs before each subject."""
        catalog = harness.load_catalog()
        preset_schema = json.loads((ROOT / "external" / "presetgen" / "preset.schema.json").read_text())
        pipeline_schema = json.loads(
            (ROOT / "external" / "presetgen" / "pipelines" / "pipeline.schema.json").read_text()
        )
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            for shader, dependencies in catalog.items():
                with self.subTest(shader=shader):
                    input_path = harness.write_inputs(output, shader, dependencies)
                    preset = json.loads(input_path.read_text(encoding="utf-8"))
                    validate(preset, preset_schema)
                    if shader == harness.MENU_BASE:
                        self.assertEqual(preset["pipelines"], [])
                        continue
                    self.assertEqual(len(preset["pipelines"]), 1)
                    pipeline = json.loads((output / "pipelines" / preset["pipelines"][0]).read_text())
                    validate(pipeline, pipeline_schema)
                    stages = pipeline["shaders"]
                    self.assertEqual(list(stages.values())[-1], shader)
                    self.assertTrue(all(value == "stock" for value in list(stages.values())[:-1]))
                    aliases = {options["alias"] for key, options in pipeline["options"].items()
                               if key.startswith("stub-")}
                    self.assertEqual(aliases, {name for name in dependencies
                                               if name != "BORDER" and not name.endswith("Feedback")})
                    for name in dependencies:
                        if name.endswith("Feedback"):
                            self.assertEqual(pipeline["options"]["subject"]["alias"], name[:-len("Feedback")])
                    if "BORDER" in dependencies:
                        self.assertEqual(pipeline["textures"], ["BORDER"])
                        preset_dir = output / "presets" / "shaders"
                        texture = pipeline["texture_options"]["BORDER"]["source"]
                        self.assertTrue((preset_dir / texture).resolve().is_file())

    def test_presetgen_builds_independent_subjects_and_generated_menu(self):
        """PresetGen produces usable paths and fresh generated includes for representative inputs."""
        catalog = harness.load_catalog()
        selected = ["display-cv.slang", "phosphor-trichrome.slang", harness.MENU_BASE]
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            harness.build_presets(catalog, selected, output)
            for shader in selected:
                preset_path = output / "presets" / "shaders" / (harness.preset_name(shader) + ".slangp")
                text = preset_path.read_text(encoding="utf-8")
                references = re.findall(r"^shader\d+\s*=\s*(.+)$", text, re.MULTILINE)
                self.assertTrue(references)
                for reference in references:
                    self.assertTrue((preset_path.parent / reference.strip().strip('"')).resolve().is_file())
                if shader == harness.MENU_BASE:
                    self.assertEqual(len(references), 1)
                    generated = (preset_path.parent / references[0]).resolve().read_text(encoding="utf-8")
                    self.assertIn("#pragma stage fragment", generated)
                else:
                    self.assertEqual((preset_path.parent / references[-1]).resolve(),
                                     (output / "shaders" / shader).resolve())
            text = (output / "presets" / "shaders" /
                    (harness.preset_name("display-cv.slang") + ".slangp")).read_text(encoding="utf-8")
            for alias in ("InputSignal", "Timing", "DisplaySetupYC"):
                self.assertRegex(text, rf"(?m)^alias\d+\s*=\s*{alias}$")
            generated = output / "shaders" / "include" / "timing-properties.inc"
            self.assertTrue(generated.is_file())
            with tempfile.TemporaryDirectory() as expected_directory:
                generate_timing_profiles.generate_timing_profiles(ROOT, expected_directory)
                expected = Path(expected_directory) / generated.name
                self.assertEqual(generated.read_bytes(), expected.read_bytes())


if __name__ == "__main__":
    unittest.main()
