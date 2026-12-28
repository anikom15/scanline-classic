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

    def test_system_setup_variants_match_consumed_precomputations(self):
        """Select only the setup work consumed by each bandlimit/noise route."""
        pipeline_root = ROOT / "presetdata" / "pipelines" / "sys"
        paths = sorted(pipeline_root.glob("*.json"))
        for path in paths:
            with self.subTest(pipeline=path.name):
                pipeline = json.loads(path.read_text(encoding="utf-8"))
                shaders = pipeline["shaders"]
                component_setup = shaders.get("component-setup")
                yc_filter_setup = shaders.get("yc-filter-setup")
                if shaders.get("component") == "sys-ybr":
                    self.assertEqual(component_setup, "send-system-component-setup")
                    names = list(shaders)
                    self.assertLess(names.index("component-setup"), names.index("component"))
                    self.assertEqual(
                        pipeline["options"]["component-setup"]["alias"], "SystemComponentSetup")
                    self.assertEqual(pipeline["options"]["component-setup"]["scale"], [3.0, 1.0])
                else:
                    self.assertIsNone(component_setup)
                has_system_yc_filters = (
                    shaders.get("filter-c") == "sys-yc-chroma-filter"
                    and shaders.get("filter-y") == "sys-yc-luma-filter"
                )
                if has_system_yc_filters:
                    self.assertEqual(yc_filter_setup, "send-system-yc-filter-setup")
                    self.assertEqual(
                        pipeline["options"]["yc-filter-setup"]["alias"], "SystemYCFilterSetup")
                    self.assertEqual(pipeline["options"]["yc-filter-setup"]["scale"], [4.0, 1.0])
                    names = list(shaders)
                    self.assertLess(names.index("yc-filter-setup"), names.index("filter-c"))
                    self.assertLess(names.index("yc-filter-setup"), names.index("filter-y"))
                else:
                    self.assertIsNone(yc_filter_setup)
                setup_shader = shaders.get("system-setup")
                bandlimit_shader = shaders.get("bandlimit")
                if bandlimit_shader == "sys-bandlimit-vga":
                    expected_setup = "send-system-bandlimit-vga-setup"
                elif bandlimit_shader in ("sys-bandlimit", "sys-bandlimit-cv"):
                    noise_shaders = (shaders.get("noise-cv"), shaders.get("noise-txrx"))
                    if "noise-txrx-dsp" in noise_shaders:
                        expected_setup = "send-system-setup"
                    elif "noise-txrx-iq" in noise_shaders:
                        expected_setup = "send-system-bandlimit-setup"
                    else:
                        self.fail(f"{path.name}: no setup variant for {noise_shaders}")
                else:
                    self.assertIsNone(setup_shader)
                    continue

                self.assertEqual(setup_shader, expected_setup)
                names = list(shaders)
                selected_setup = "component-setup" if component_setup else "yc-filter-setup"
                if selected_setup in shaders:
                    self.assertEqual(names.index("system-setup") + 1, names.index(selected_setup))
                    self.assertLess(names.index(selected_setup), names.index("bandlimit"))
                else:
                    self.assertEqual(names.index("system-setup") + 1, names.index("bandlimit"))
                self.assertEqual(pipeline["options"]["system-setup"]["scale"], [3.0, 1.0])
                if "noise-trace" in shaders:
                    self.assertEqual(pipeline["options"]["noise-trace"]["alias"], "SystemInput")

    def test_display_beam_setup_preserves_input_and_precedes_beam(self):
        """The compact beam setup runs after phosphor without replacing its image input."""
        path = ROOT / "presetdata" / "pipelines" / "disp" / "crt-cv-sd-send.json"
        pipeline = json.loads(path.read_text(encoding="utf-8"))
        shaders = pipeline["shaders"]
        names = list(shaders)
        self.assertEqual(shaders["beam-setup"], "send-display-beam-setup")
        self.assertLess(names.index("phosphor"), names.index("beam-setup"))
        self.assertEqual(names.index("beam-setup") + 1, names.index("beam"))
        self.assertEqual(pipeline["options"]["phosphor"]["alias"], "BeamInput")
        self.assertEqual(pipeline["options"]["beam-setup"]["alias"], "DisplayBeamSetup")
        self.assertEqual(pipeline["options"]["beam-setup"]["scale"], [3.0, 1.0])
        self.assertTrue(pipeline["options"]["beam"]["mipmap_input"])

    def test_vga_beam_setup_preserves_input_and_precedes_beam(self):
        """The VGA beam setup transports requested geometry without displacing the image."""
        path = ROOT / "presetdata" / "pipelines" / "disp" / "crt-rgb-vga.json"
        pipeline = json.loads(path.read_text(encoding="utf-8"))
        shaders = pipeline["shaders"]
        names = list(shaders)
        self.assertEqual(shaders["beam-setup"], "send-display-beam-vga-setup")
        self.assertLess(names.index("phosphor"), names.index("beam-setup"))
        self.assertEqual(names.index("beam-setup") + 1, names.index("beam"))
        self.assertEqual(pipeline["options"]["phosphor"]["alias"], "BeamInput")
        self.assertEqual(pipeline["options"]["beam-setup"]["alias"], "DisplayBeamSetup")
        self.assertEqual(pipeline["options"]["beam-setup"]["scale"], [3.0, 1.0])
        self.assertTrue(pipeline["options"]["beam"]["mipmap_input"])

    def test_display_clamp_setup_precedes_image_passes_and_feeds_yc_clamps(self):
        """The setup send must not determine the following clamp image allocation."""
        path = ROOT / "presetdata" / "pipelines" / "disp" / "crt-cv-sd-send.json"
        pipeline = json.loads(path.read_text(encoding="utf-8"))
        shaders = pipeline["shaders"]
        names = list(shaders)
        self.assertEqual(shaders["clamp-setup"], "send-display-clamp-setup")
        self.assertLess(names.index("display-setup-yc"), names.index("clamp-setup"))
        self.assertLess(names.index("clamp-setup"), names.index("prefilter"))
        self.assertLess(names.index("prefilter"), names.index("input"))
        self.assertEqual(names.index("input") + 1, names.index("clamp-y"))
        self.assertLess(names.index("clamp-y"), names.index("clamp-br"))
        self.assertEqual(pipeline["options"]["input"]["alias"], "ClampInput")
        self.assertEqual(pipeline["options"]["clamp-setup"]["alias"], "DisplayClampSetup")
        self.assertEqual(pipeline["options"]["clamp-setup"]["scale"], [7.0, 1.0])

    def test_rgb_clamp_setup_preserves_input_and_native_geometry(self):
        """Both RGB routes select the native setup without losing their image binding."""
        for filename, clamp_shader in (
                ("crt-rgb-sd.json", "display-clamp-rgb"),
                ("crt-rgb-vga.json", "display-clamp-rgb-vga")):
            with self.subTest(pipeline=filename):
                path = ROOT / "presetdata" / "pipelines" / "disp" / filename
                pipeline = json.loads(path.read_text(encoding="utf-8"))
                shaders = pipeline["shaders"]
                names = list(shaders)
                self.assertEqual(shaders["clamp-setup"], "send-display-rgb-clamp-setup")
                self.assertEqual(names.index("input") + 1, names.index("clamp-setup"))
                self.assertEqual(names.index("clamp-setup") + 1, names.index("clamp"))
                self.assertEqual(shaders["clamp"], clamp_shader)
                self.assertEqual(pipeline["options"]["input"]["alias"], "ClampInput")
                self.assertEqual(pipeline["options"]["clamp-setup"]["alias"], "DisplayClampSetup")
                self.assertEqual(pipeline["options"]["clamp-setup"]["scale"], [7.0, 1.0])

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
