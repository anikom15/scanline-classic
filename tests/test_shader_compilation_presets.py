"""Tests for standalone shader compilation preset inputs."""

import importlib.util
import json
from pathlib import Path
import re
import tempfile
import unittest
from unittest import mock

from jsonschema import validate
from harness.quiet import quiet_build
from scripts import generate_timing_profiles


# Repository root, the parent of the tests directory.
ROOT = Path(__file__).resolve().parents[1]
# Spec for the preset build harness, loaded by file path because its name has a hyphen.
SPEC = importlib.util.spec_from_file_location(
    "build_shader_presets", ROOT / "tests" / "harness" / "build-shader-presets.py"
)
# Preset build harness module, executed once when this test module is imported.
harness = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(harness)


class ShaderCompilationPresetTests(unittest.TestCase):
    """Verify coverage and the generated standalone preset structure."""

    def test_famicom_presets_select_requested_routes(self):
        """Each Famicom preset selects its output path, timing, and display."""
        cases = {
            "arcade/nvs": ("famicom-rgb", "crt-rgb-sd", "tvl-a-300", False, False),
            "consumer/famicom": ("famicom-cv-iq", "crt-cv-sd", "tvl-a-300", True, False),
            "consumer/fds_nes": ("famicom-cv", "crt-cv-sd", "tvl-a-300", False, False),
            "professional/famicom": ("famicom-cv-iq", "crt-cv-sd", "tvl-m-400", True, False),
            "professional/fds_nes": ("famicom-cv", "crt-cv-sd", "tvl-m-400", False, False),
            "professional/ftitler": ("ftitler-yc", "crt-yc-sd", "tvl-m-400", False, True),
            "professional/ftitler-composite": ("ftitler-yc", "crt-cv-sd", "tvl-m-400", False, True),
            "professional/ftitler-rf": ("ftitler-yc-iq", "crt-cv-sd", "tvl-m-400", True, True),
        }
        inputs = ROOT / "presetdata" / "input"
        for name, (system, display, tvl, rf, titler) in cases.items():
            with self.subTest(preset=name):
                preset = json.loads((inputs / (name + ".json")).read_text(encoding="utf-8"))
                self.assertIn(f"sys/{system}.json", preset["pipelines"])
                self.assertIn(f"disp/{display}.json", preset["pipelines"])
                self.assertEqual("send/sys/rf-transmit.json" in preset["pipelines"], rf)
                self.assertIn(f"disp/{tvl}.json", preset["parameter_sets"])
                parameters = {}
                for path in preset["parameter_sets"]:
                    data = json.loads((ROOT / "presetdata" / "params" / path).read_text(encoding="utf-8"))
                    parameters.update(data["parameters"])
                self.assertEqual(parameters["TIMING_PROFILE"], 7.0)
                if titler:
                    self.assertEqual(parameters["SYS_GAIN_C"], -3.0)
                if name == "professional/ftitler":
                    self.assertEqual(parameters["SVIDEO"], 1.0)
        self.assertFalse((inputs / "professional" / "famicom-rgb.json").exists())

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
                    with quiet_build():
                        harness.build_presets(catalog, selected, target_output,
                                              harness.OPTIONS / f"{target}.cfg")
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

    def test_send_pipelines_are_granular(self):
        """Each send pipeline contains only the setup payloads used by its route."""
        expected = {
            "sys/rf-transmit.json": {"rf-transmit-setup": "send-system-rf-transmit-setup"},
            "sys/timing.json": {"timing": "send-timing"},
            "sys/rgb.json": {"system-setup": "send-system-setup"},
            "sys/rgb-bandlimit.json": {"system-setup": "send-system-bandlimit-setup"},
            "sys/rgb-yc.json": {
                "system-setup": "send-system-setup",
                "yc-filter-setup": "send-system-yc-filter-setup",
            },
            "sys/rgb-ybr.json": {
                "system-setup": "send-system-setup",
                "component-setup": "send-system-component-setup",
            },
            "sys/rgb-vga.json": {"system-setup": "send-system-bandlimit-vga-setup"},
            "disp/cv-sd.json": {
                "display-setup-yc": "send-display-setup-yc",
                "clamp-setup": "send-display-clamp-setup",
                "beam-setup": "send-display-beam-setup",
            },
            "disp/rgb-sd.json": {
                "clamp-setup": "send-display-clamp-setup",
                "filter-setup": "send-display-rgb-filter-setup",
                "beam-setup": "send-display-beam-setup",
            },
            "disp/rgb-vga.json": {
                "clamp-setup": "send-display-rgb-vga-clamp-setup",
                "filter-setup": "send-display-rgb-vga-filter-setup",
                "beam-setup": "send-display-beam-vga-setup",
            },
        }
        send_root = ROOT / "presetdata" / "pipelines" / "send"
        for relative_path, expected_shaders in expected.items():
            with self.subTest(pipeline=relative_path):
                pipeline = json.loads((send_root / relative_path).read_text(encoding="utf-8"))
                self.assertEqual(pipeline["shaders"], expected_shaders)

        system_routes = {
            "famicom-rgb-ttl.json": None,
            "famicom-rgb.json": "send/sys/rgb.json",
            "famicom-cv.json": "send/sys/rgb.json",
            "famicom-cv-iq.json": "send/sys/rgb.json",
            "ftitler-yc.json": "send/sys/rgb-ybr.json",
            "ftitler-yc-iq.json": "send/sys/rgb-ybr.json",
            "pce-cv-send.json": "send/sys/rgb.json",
            "pce-cv-iq-send.json": "send/sys/rgb-bandlimit.json",
            "rgb-ttl.json": None,
            "rgb-vga.json": "send/sys/rgb-vga.json",
            "rgb-ybr-cv-iq.json": "send/sys/rgb-ybr.json",
            "rgb-ybr-cv.json": "send/sys/rgb-ybr.json",
            "rgb-ybr-yc.json": "send/sys/rgb-ybr.json",
            "rgb-yc-cv-iq.json": "send/sys/rgb-yc.json",
            "rgb-yc-cv.json": "send/sys/rgb-yc.json",
            "rgb-yc.json": "send/sys/rgb-yc.json",
            "rgb.json": "send/sys/rgb.json",
        }
        for path in sorted((ROOT / "presetdata" / "pipelines" / "sys").glob("*.json")):
            with self.subTest(system_pipeline=path.name):
                pipeline = json.loads(path.read_text(encoding="utf-8"))
                shaders = pipeline["shaders"]
                self.assertFalse(any(value.startswith("send-") for value in shaders.values()))
                if path.name in system_routes:
                    self.assertEqual(shaders["frame"], "frameh-fetch")
                    self.assertNotIn("parameters", pipeline)
                expected_send = system_routes.get(path.name)
                if expected_send:
                    send = json.loads(
                        (ROOT / "presetdata" / "pipelines" / expected_send).read_text(encoding="utf-8"))
                    expected_setup = (
                        "send-system-bandlimit-vga-setup"
                        if expected_send.endswith("rgb-vga.json")
                        else "send-system-bandlimit-setup"
                        if expected_send.endswith("rgb-bandlimit.json")
                        else "send-system-setup"
                    )
                    self.assertIn(expected_setup, send["shaders"].values())

    def test_preset_send_pipelines_precede_frameh_and_match_routes(self):
        """Every fetch-based FrameH route selects its exact pre-FrameH sidebands."""
        system_sends = {
            "famicom-rgb": "send/sys/rgb.json",
            "famicom-cv": "send/sys/rgb.json",
            "famicom-cv-iq": "send/sys/rgb.json",
            "ftitler-yc": "send/sys/rgb-ybr.json",
            "ftitler-yc-iq": "send/sys/rgb-ybr.json",
            "pce-cv-send": "send/sys/rgb.json",
            "pce-cv-iq-send": "send/sys/rgb-bandlimit.json",
            "rgb-vga": "send/sys/rgb-vga.json",
            "rgb-ybr-cv-iq": "send/sys/rgb-ybr.json",
            "rgb-ybr-cv": "send/sys/rgb-ybr.json",
            "rgb-ybr-yc": "send/sys/rgb-ybr.json",
            "rgb-yc-cv-iq": "send/sys/rgb-yc.json",
            "rgb-yc-cv": "send/sys/rgb-yc.json",
            "rgb-yc": "send/sys/rgb-yc.json",
            "rgb": "send/sys/rgb.json",
            "rgb-jamma": "send/sys/rgb.json",
        }
        display_sends = {
            "crt-cv-sd": "send/disp/cv-sd.json",
            "crt-yc-sd": "send/disp/cv-sd.json",
            "crt-rgb-sd": "send/disp/rgb-sd.json",
            "crt-rgb-med": "send/disp/rgb-sd.json",
            "crt-rgb-hi": "send/disp/rgb-sd.json",
            "crt-rgb-vga": "send/disp/rgb-vga.json",
        }
        input_root = ROOT / "presetdata" / "input"
        for path in sorted(input_root.rglob("*.json")):
            preset = json.loads(path.read_text(encoding="utf-8"))
            pipelines = preset.get("pipelines", [])
            sys_ref = next((name for name in pipelines if name.startswith("sys/")), None)
            if sys_ref is None:
                continue
            system = json.loads(
                (ROOT / "presetdata" / "pipelines" / sys_ref).read_text(encoding="utf-8"))
            self.assertEqual(system["shaders"]["frame"], "frameh-fetch", path.as_posix())

            sys_name = Path(sys_ref).stem
            disp_ref = next((name for name in pipelines if name.startswith("disp/")), None)
            disp_name = Path(disp_ref).stem if disp_ref else None
            # Arcade General presets take their Timing from the arcade send.
            expected_sends = ["send/sys/timing-arcade.json" if sys_name == "rgb-jamma"
                              else "send/sys/timing.json"]
            if sys_name in system_sends:
                expected_sends.append(system_sends[sys_name])
            if "sys-iq-filter" in system["shaders"].values():
                expected_sends.append("send/sys/rf-transmit.json")
            if disp_name in display_sends:
                expected_sends.append(display_sends[disp_name])
            actual_sends = [name for name in pipelines if name.startswith("send/")]
            self.assertEqual(actual_sends, expected_sends, path.as_posix())
            self.assertLess(max(pipelines.index(name) for name in actual_sends),
                            pipelines.index(sys_ref))
            if sys_name == "pce-cv-iq-send":
                self.assertEqual(system["options"]["iq-cv"]["alias"], "InputSignal")

    def test_bandlimit_consumes_the_preceding_image_as_source(self):
        """Bandlimit image bindings follow the adjacent image pass and need no old sampler alias."""
        expected_predecessors = {
            "sys-bandlimit": "noise-trace",
            "sys-bandlimit-vga": "noise-trace",
            "sys-bandlimit-cv": "sum",
        }
        catalog = harness.load_catalog()
        for path in sorted((ROOT / "presetdata" / "pipelines" / "sys").glob("*.json")):
            pipeline = json.loads(path.read_text(encoding="utf-8"))
            shaders = pipeline["shaders"]
            for stage, shader in shaders.items():
                if shader not in expected_predecessors:
                    continue
                with self.subTest(pipeline=path.name, stage=stage):
                    names = list(shaders)
                    expected = expected_predecessors[shader]
                    if shader == "sys-bandlimit-cv" and shaders.get("special") == "famicom-special":
                        expected = "noise-trace"
                    self.assertEqual(names[names.index(stage) - 1],
                                     expected)
                    self.assertEqual(set(catalog[shader + ".slang"]), {"SystemSetup", "Timing"})
                    self.assertNotIn("SystemInput", {
                        options.get("alias") for options in pipeline.get("options", {}).values()
                    })

    def test_display_beam_setup_does_not_query_future_image_size(self):
        """Beam setup sends stay independent of image passes that run after FrameH."""
        for send_file, image_file, send_shader, beam_shader in (
                ("cv-sd.json", "crt-cv-sd.json", "send-display-beam-setup", "beam"),
                ("rgb-vga.json", "crt-rgb-vga.json", "send-display-beam-vga-setup", "beam-vga")):
            with self.subTest(route=send_file):
                send = json.loads(
                    (ROOT / "presetdata" / "pipelines" / "send" / "disp" / send_file).read_text(
                        encoding="utf-8"))
                image = json.loads(
                    (ROOT / "presetdata" / "pipelines" / "disp" / image_file).read_text(
                        encoding="utf-8"))
                self.assertEqual(send["shaders"]["beam-setup"], send_shader)
                self.assertEqual(send["options"]["beam-setup"]["alias"], "DisplayBeamSetup")
                self.assertEqual(send["options"]["beam-setup"]["scale"], [3.0, 1.0])
                self.assertNotIn("beam-setup", image["shaders"])
                self.assertNotIn("alias", image.get("options", {}).get("phosphor", {}))
                self.assertTrue(image["options"]["beam"]["mipmap_input"])
                source = (ROOT / "shaders" / (send_shader + ".slang")).read_text(encoding="utf-8")
                self.assertNotIn("BeamInputSize", source)
                self.assertNotIn("vec4 SourceSize;", source)
                beam_source = (ROOT / "shaders" / (beam_shader + ".slang")).read_text(encoding="utf-8")
                self.assertIn("uniform sampler2D Source;", beam_source)
                self.assertIn("vec4 SourceSize;", beam_source)
                self.assertNotIn("BeamInput", beam_source)

    def test_display_setup_sends_are_outside_image_pipeline(self):
        """CV setup sends retain named outputs while the consumer image stages remain ordered."""
        send = json.loads(
            (ROOT / "presetdata" / "pipelines" / "send" / "disp" / "cv-sd.json").read_text(
                encoding="utf-8"))
        image = json.loads(
            (ROOT / "presetdata" / "pipelines" / "disp" / "crt-cv-sd.json").read_text(
                encoding="utf-8"))
        self.assertEqual(send["shaders"]["display-setup-yc"], "send-display-setup-yc")
        self.assertEqual(send["options"]["display-setup-yc"]["alias"], "DisplaySetupYC")
        self.assertEqual(send["options"]["display-setup-yc"]["scale"], [512.0, 1.0])
        self.assertEqual(send["options"]["clamp-setup"]["alias"], "DisplayClampSetup")
        self.assertEqual(send["options"]["clamp-setup"]["scale"], [7.0, 1.0])
        self.assertNotIn("display-setup-yc", image["shaders"])
        self.assertNotIn("clamp-setup", image["shaders"])
        for image_file in ("crt-cv-sd.json", "crt-yc-sd.json"):
            with self.subTest(route=image_file):
                image = json.loads(
                    (ROOT / "presetdata" / "pipelines" / "disp" / image_file).read_text(
                        encoding="utf-8"))
                names = list(image["shaders"])
                shaders = image["shaders"]
                start = names.index("input")
                end = names.index("filter") + 1
                self.assertEqual([shaders[name] for name in names[start:end]], [
                    "display-input-yc", "limiter-yc", "display-yc-demod", "display-clamp-ybr",
                    "display-yc-sharpen-amp", "display-ybr-filter"])
                self.assertEqual(
                    sum(value.startswith("display-clamp-") for value in shaders.values()), 1)
                self.assertNotIn("alias", image["options"].get("input", {}))
                if image_file == "crt-cv-sd.json":
                    self.assertEqual(shaders[names[0]], "display-cv")

    def test_arcade_working_texture_holds_a_high_res_field(self):
        """The arcade bandlimit output holds the largest working field, 2^21 samples, in a 2048 x 1024 texture."""
        system = json.loads((ROOT / "presetdata" / "pipelines" / "sys" / "rgb-jamma.json").read_text(
            encoding="utf-8"))
        width, height = system["options"]["bandlimit"]["scale"]
        self.assertGreaterEqual(width * height, 2**21)
        self.assertEqual((width, height), (2048.0, 1024.0))

    def test_rgb_setup_sends_preserve_clamp_input_and_filter_domain(self):
        """RGB setup sends are separated from image stages without changing their aliases."""
        for image_file, send_file, clamp_shader, filter_shader, setup_shader in (
                ("crt-rgb-sd.json", "rgb-sd.json", "display-clamp-rgb",
                 "display-rgb-filter", "send-display-rgb-filter-setup"),
                ("crt-rgb-vga.json", "rgb-vga.json", "display-clamp-rgb-vga",
                 "display-rgb-vga-filter", "send-display-rgb-vga-filter-setup")):
            with self.subTest(route=image_file):
                image = json.loads(
                    (ROOT / "presetdata" / "pipelines" / "disp" / image_file).read_text(
                        encoding="utf-8"))
                send = json.loads(
                    (ROOT / "presetdata" / "pipelines" / "send" / "disp" / send_file).read_text(
                        encoding="utf-8"))
                names = list(image["shaders"])
                self.assertNotIn("clamp-setup", image["shaders"])
                self.assertNotIn("filter-setup", image["shaders"])
                self.assertEqual(image["shaders"]["clamp"], clamp_shader)
                self.assertEqual(image["shaders"]["filter"], filter_shader)
                self.assertEqual(names.index("input") + 1, names.index("clamp"))
                self.assertEqual(names.index("clamp") + 1, names.index("filter"))
                self.assertEqual(image["options"]["input"]["alias"], "ClampInput")
                self.assertEqual(image["options"]["clamp"]["alias"], "RGBFilterInput")
                self.assertEqual(image["options"]["filter"]["scale"], [2048.0, 512.0])
                self.assertEqual(send["shaders"]["filter-setup"], setup_shader)
                self.assertEqual(send["options"]["clamp-setup"]["alias"], "DisplayClampSetup")
                self.assertEqual(send["options"]["filter-setup"]["alias"], "FilterSetup")
                self.assertEqual(send["options"]["filter-setup"]["scale"], [256.0, 1.0])
                expected_clamp_setup = (
                    "send-display-rgb-vga-clamp-setup"
                    if image_file == "crt-rgb-vga.json"
                    else "send-display-clamp-setup")
                self.assertEqual(send["shaders"]["clamp-setup"], expected_clamp_setup)
                clamp_source = (ROOT / "shaders" / (expected_clamp_setup + ".slang")).read_text(
                    encoding="utf-8")
                expected_native_domain = (
                    "Timing, config.TimingSize.xy, true,"
                    if image_file == "crt-rgb-vga.json"
                    else "Timing, config.TimingSize.xy, false,")
                self.assertIn(expected_native_domain, clamp_source)
                source = (ROOT / "shaders" / (filter_shader + ".slang")).read_text(encoding="utf-8")
                self.assertIn("uniform sampler2D RGBFilterInput;", source)
                self.assertIn("uniform sampler2D FilterSetup;", source)
                self.assertIn("vec4 RGBFilterInputSize;", source)

    def test_presetgen_builds_independent_subjects_and_generated_menu(self):
        """PresetGen produces usable paths and fresh generated includes for representative inputs."""
        catalog = harness.load_catalog()
        selected = ["display-cv.slang", "phosphor-trichrome.slang", harness.MENU_BASE]
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            with quiet_build():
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
