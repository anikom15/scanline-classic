"""Vulkan checks of production resampling and precomputation arithmetic."""

from fractions import Fraction
import math
import os
from pathlib import Path
import random
import re
import struct
import unittest
import json
import hashlib
import tempfile
import importlib.util

from experiments.harness import pseudo64_profile_geometry_experiment as geometry
from experiments.harness import pseudo64_field_phase_experiment as field_phase
from experiments.harness import pseudo64_field_rate_experiment as field_rate
from experiments.harness import pseudo64_raster_experiment as raster
from experiments.harness import pseudo64_width_experiment as width
from harness import consumer_precision
from harness import famicom_waveform
from harness import presentation_filter
from harness import timing_texture
from harness import vulkan_compute


def _field_clock_sum(mode_index, height, frame_count, field_odd):
    """Derive one generated profile field's line-clock sum from timing JSON."""
    data = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(encoding="utf-8"))
    if mode_index == 0:
        return 0, width.profiles()[0][1]
    profile_modes = [mode for profile in data["profiles"] for mode in profile["modes"]]
    mode = profile_modes[mode_index - 1]
    threshold = mode["raster"].get("interlace_height_threshold")
    scan = "interlaced" if threshold is not None and height > threshold else "progressive"
    first = 1 if mode["first_field"] == "odd" else 0
    odd = (frame_count % 2 + first + (1 if field_odd > 0.5 else 0)) % 2 != 0
    parity = "odd" if odd else "even"
    line_count = mode["field_lines"][scan][parity]
    pair = mode.get("line_clocks")
    def clock_value(value):
        """Convert an integer or rational clock count to a fraction."""
        if isinstance(value, list):
            return Fraction(value[0], value[1])
        return Fraction(value)
    if pair:
        odd_clock = clock_value(pair["odd"])
        even_clock = clock_value(pair["even"])
        clocks = Fraction(line_count // 2) * (odd_clock + even_clock)
        if line_count % 2:
            clocks += odd_clock
        nominal = clock_value(mode["clocks_per_line"])
    else:
        clocks = Fraction(line_count) * clock_value(mode["clocks_per_line"])
        nominal = clock_value(mode["clocks_per_line"])
    for override in mode.get("line_overrides", []):
        if override["scan"] == scan and override["field"] == parity and line_count >= override["line"]:
            original = clock_value(pair["odd" if override["line"] % 2 else "even"]) if pair \
                else clock_value(mode["clocks_per_line"])
            clocks += Fraction(override["clocks"]) - original
    if clocks.denominator != 1 or nominal.denominator != 1:
        raise ValueError(f"Unsupported fractional field clock sum in mode {mode_index}")
    return clocks.numerator, nominal.numerator


def _generated_presentation_include():
    """Generate and stage the presentation implementation beside timing profiles."""
    generator = raster.ROOT / "scripts" / "generate_timing_profiles.py"
    profiles = raster.ROOT / "presetdata" / "timing-profiles.json"
    spec = importlib.util.spec_from_file_location("presentation_timing_generator", generator)
    if spec is None or spec.loader is None:
        raise RuntimeError("Cannot load timing-profile generator")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    data = json.loads(profiles.read_text(encoding="utf-8"))
    _, sources = module.generate_source_parts(data)
    content = sources["timing-presentation.inc"].encode("utf-8")
    directory = vulkan_compute.CACHE / (
        "timing-presentation-" + hashlib.sha256(content).hexdigest())
    output = directory / "timing-presentation.inc"
    directory.mkdir(parents=True, exist_ok=True)
    if not output.is_file():
        with tempfile.TemporaryDirectory(prefix="timing-presentation-", dir=vulkan_compute.CACHE) as temporary:
            staged = Path(temporary) / output.name
            staged.write_bytes(content)
            vulkan_compute.publish(staged, output)
    if output.read_bytes() != content:
        raise RuntimeError(f"Cached timing-presentation include is invalid: {output}")
    return directory


def _preset_presentation_cases(vga_only=False):
    """Resolve shipped RGB preset parameters and documented source modes."""
    data = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(encoding="utf-8"))
    result = []
    presets = [("computer", "teradrive"), ("computer", "pckd863g")]
    if not vga_only:
        presets.extend(("professional", name) for name in
                       ("sfc-rgb", "psx-rgb", "generic-rgb", "md-rgb", "neogeo-rgb"))
    dsp = (raster.ROOT / "shaders" / "include" / "dsp.inc").read_text(encoding="utf-8")
    output_rate = re.search(r"const\s+float\s+DSP_SD_OUTPUT_FS\s*=\s*([0-9.eE+-]+)\s*;", dsp)
    if output_rate is None:
        raise ValueError("Cannot determine the SD output sample rate")
    sd_rate = float(output_rate.group(1)) / 1e6
    for category, preset_name in presets:
        preset = json.loads((raster.ROOT / "presetdata" / "input" / category /
                             (preset_name + ".json")).read_text(encoding="utf-8"))
        parameters = {}
        for name in preset["parameter_sets"]:
            parameter_set = json.loads((raster.ROOT / "presetdata" / "params" / name).read_text(encoding="utf-8"))
            parameters.update(parameter_set["parameters"])
        parameters.update(preset["parameter_overrides"])
        profile_id = parameters["TIMING_PROFILE"]
        vga = "disp/crt-rgb-vga.json" in preset["pipelines"]
        pipeline_name = "crt-rgb-vga.json" if vga else "crt-rgb-sd.json"
        if "disp/" + pipeline_name not in preset["pipelines"]:
            raise ValueError(f"{preset_name}: expected RGB display pipeline")
        rate = parameters["VGA_OUTPUT_FS"] if vga else sd_rate
        pipeline = json.loads((raster.ROOT / "presetdata" / "pipelines" /
                               "disp" / pipeline_name).read_text(encoding="utf-8"))
        texture_size = pipeline["options"]["filter"]["scale"]
        mode_index = 0
        for profile in data["profiles"]:
            for mode in profile["modes"]:
                mode_index += 1
                if profile["id"] != profile_id:
                    continue
                for output in profile["output_modes"]:
                    if mode["name"] in output["timing_modes"]:
                        result.append((preset_name, mode_index, *output["size"], rate, *texture_size))
    return result


def _selected_profile_mode(profile, size, fps, region_525, region_625, timing_mode):
    """Evaluate the JSON selection rules independently of the generated shader."""
    modes = profile["modes"]
    if timing_mode:
        return modes[int(timing_mode) - 1]["name"]
    f32 = lambda value: raster.float_from_bits(raster.float_bits(float(value)))
    values = {"fps": f32(fps), "width": f32(size[0]), "height": f32(size[1]),
              "area": f32(size[0] * size[1])}
    selected = profile["default"]
    for rule in sorted(profile["rules"], key=lambda item: item["priority"], reverse=True):
        if all((values[key[4:]] >= f32(value) if key.startswith("min_")
                else values[key[4:]] <= f32(value))
               for key, value in rule.items() if key not in ("priority", "mode")):
            selected = rule["mode"]
    for remap in profile["remaps"]:
        region = region_525 if remap["region_select"] == "525" else region_625
        effective = region - 1 if region > 0 else 0
        family_matches = values["fps"] > 55 if remap["region_select"] == "525" else values["fps"] <= 55
        if family_matches and effective == remap["value"] and selected == remap["from"]:
            selected = remap["to"]
    return selected


def _all_preset_presentation_cases():
    """Resolve shipped display pipelines and documented automatic and manual modes."""
    root = raster.ROOT
    profiles = json.loads((root / "presetdata" / "timing-profiles.json").read_text(
        encoding="utf-8"))["profiles"]
    mode_indices = {}
    for profile in profiles:
        for mode in profile["modes"]:
            mode_indices[(profile["id"], mode["name"])] = len(mode_indices) + 1
    defaults = {}
    for path in (root / "shaders" / "menus" / "parameters").glob("*.inc"):
        for name, value in re.findall(r"^#pragma parameter\s+(\w+)\s+\"[^\"]*\"\s+([0-9.eE+-]+)",
                                      path.read_text(encoding="utf-8"), re.MULTILINE):
            defaults.setdefault(name, float(value))
    for filename in ("ccb-service-rgb-filter.inc", "cea-service-video.inc"):
        path = root / "shaders" / "menus" / "parameters" / filename
        defaults.update({name: float(value) for name, value in re.findall(
            r"^#pragma parameter\s+(DISPLAY_(?:CUTOFF|STOPBAND)\w*)\s+\"[^\"]*\"\s+([0-9.eE+-]+)",
            path.read_text(encoding="utf-8"), re.MULTILINE)})
    dsp = (root / "shaders" / "include" / "dsp.inc").read_text(encoding="utf-8")
    match = re.search(r"const\s+float\s+DSP_SD_OUTPUT_FS\s*=\s*([0-9.eE+-]+)\s*;", dsp)
    if match is None:
        raise ValueError("Cannot determine the SD output sample rate")
    sd_rate = float(match.group(1)) / 1e6
    result = []
    for path in sorted((root / "presetdata" / "input").rglob("*.json")):
        preset = json.loads(path.read_text(encoding="utf-8"))
        parameters = dict(defaults)
        for name in preset.get("parameter_sets", []):
            parameters.update(json.loads((root / "presetdata" / "params" / name).read_text(
                encoding="utf-8"))["parameters"])
        parameters.update(preset.get("parameter_overrides", {}))
        displays = [name for name in preset["pipelines"] if name.startswith("disp/")]
        if len(displays) != 1:
            raise ValueError(f"{path}: expected exactly one display pipeline")
        display = displays[0]
        pipeline = json.loads((root / "presetdata" / "pipelines" / display).read_text(encoding="utf-8"))
        texture_size = pipeline["options"]["filter"]["scale"]
        source_size = None
        for pipeline_name in preset["pipelines"]:
            stage = json.loads((root / "presetdata" / "pipelines" / pipeline_name).read_text(encoding="utf-8"))
            for name in stage["shaders"]:
                if pipeline_name == display and name == "filter":
                    break
                option = stage.get("options", {}).get(name, {})
                if option.get("scale_type") == ["absolute", "absolute"]:
                    source_size = tuple(int(value) for value in option["scale"])
                elif "scale_type" in option or "scale" in option:
                    raise ValueError(f"{path}: unsupported pre-filter scale for {pipeline_name}:{name}")
            if pipeline_name == display:
                break
        if source_size is None:
            raise ValueError(f"{path}: cannot determine filter input texture size")
        profile = next(item for item in profiles if item["id"] == parameters["TIMING_PROFILE"])
        vga = display == "disp/crt-rgb-vga.json"
        rate = parameters["VGA_OUTPUT_FS"] if vga else sd_rate
        for output in profile["output_modes"]:
            standards = {mode["standard"] for mode in profile["modes"]
                         if mode["name"] in output["timing_modes"]}
            rates = set()
            if standards & {"ntsc", "palm"}:
                rates.add(59.94)
                if profile["name"] == "pcengine":
                    rates.add(60.0)
            if standards & {"pal", "paln"}:
                rates.add(50.0)
            if "off" in standards:
                rates.add(59.18)
            for fps in sorted(rates):
                regions = {(parameters["REGION_SELECT_525"], parameters["REGION_SELECT_625"])}
                for remap in profile["remaps"]:
                    if remap["region_select"] == "525" and fps > 55:
                        regions.add((remap["value"] + 1.0, parameters["REGION_SELECT_625"]))
                    elif remap["region_select"] == "625" and fps <= 55:
                        regions.add((parameters["REGION_SELECT_525"], remap["value"] + 1.0))
                for region_525, region_625 in sorted(regions):
                    mode_name = _selected_profile_mode(profile, output["size"], fps,
                                                       region_525, region_625, parameters["TIMING_MODE"])
                    if mode_name not in output["timing_modes"]:
                        raise ValueError(f"{path}: automatic mode {mode_name} is not documented for {output['size']}")
                    result.append((path.relative_to(root / "presetdata" / "input").as_posix(), display,
                                   profile["id"], tuple(output["size"]), fps, region_525, region_625,
                                   parameters["TIMING_MODE"], mode_indices[(profile["id"], mode_name)],
                                   rate, tuple(texture_size), parameters, source_size))
                family = {"pal", "paln"} if fps <= 55 else {"off"} if fps == 59.18 else {"ntsc", "palm"}
                for override, mode in enumerate(profile["modes"], 1):
                    if mode["name"] in output["timing_modes"] and mode["standard"] in family:
                        result.append((path.relative_to(root / "presetdata" / "input").as_posix(), display,
                                       profile["id"], tuple(output["size"]), fps,
                                       parameters["REGION_SELECT_525"], parameters["REGION_SELECT_625"],
                                       float(override), mode_indices[(profile["id"], mode["name"])],
                                       rate, tuple(texture_size), parameters, source_size))
    return result


def _profile_presentation_oracle(mode, height, frame, field, texture_size, rate, profiles, vga=False):
    """Calculate whether a profile's presentation fits the texture."""
    profile = profiles[mode - 1]
    threshold = profile["raster"].get("interlace_height_threshold")
    scan = "interlaced" if threshold is not None and height > threshold else "progressive"
    odd = (frame + int(profile["first_field"] == "odd") + int(field > 0.5)) % 2
    parity = "odd" if odd else "even"
    lines = math.ceil(profile["field_lines"][scan][parity])
    nominal = profile["clocks_per_line"]
    pair = profile.get("line_clocks", {"odd": nominal, "even": nominal})
    clocks = [pair["odd" if line % 2 == 0 else "even"] for line in range(lines)]
    for override in profile.get("line_overrides", []):
        if override["scan"] == scan and override["field"] == parity:
            clocks[override["line"] - 1] = override["clocks"]
    output_width = width.oracle(width.Case(mode, raster.float_bits(rate if vga else 0.0),
                                          raster.float_bits(0.0 if vga else rate), not vga, 0))
    product = float(Fraction(max(clocks)) * Fraction.from_float(output_width))
    required = math.ceil(float(Fraction.from_float(product) / nominal))
    return int(texture_size[1] >= lines and texture_size[0] >= required)


def _vga_boundary_rates(case, modes):
    """Find the fit transition among the preset's legal 0.1 MHz UI steps."""
    def fits(tick):
        """Check fit at one 0.1 MHz step."""
        return _profile_presentation_oracle(case[8], case[3][1], 0, 0.0, case[10], tick / 10.0, modes, True)
    if fits(3000):
        return ()
    low, high = 1, 3000
    while low < high:
        middle = (low + high) // 2
        if fits(middle):
            low = middle + 1
        else:
            high = middle
    return tuple(tick / 10.0 for tick in (low - 1, low, low + 1) if 1 <= tick <= 3000)


@unittest.skipUnless(os.environ.get("SCANLINE_VULKAN_TESTS") == "1", "GPU test not requested")
class VulkanConsumerPrecisionTests(unittest.TestCase):
    """Compare production expressions and functions with independent rounding."""

    def test_profile_sampling_and_precomputation(self):
        """Check floor, fraction, nearest sample, sync offset and field length."""
        cases = consumer_precision.cases()
        results, device = consumer_precision.compare(cases)
        self.assertIn("Vulkan GPU", device)
        self.assertEqual(len(results), len(cases))
        for case, actual, _, expected in results:
            with self.subTest(case=case):
                self.assertEqual(actual, expected)

    def test_float_control_loses_discrete_and_deskew_precision(self):
        """Keep independently derived counterexamples for float narrowing."""
        cases = consumer_precision.cases()
        selected = [
            next(case for case in cases if case.label == "mode=0,rate=0.001,line=17"
                 and case.family == 0 and case.x == 0 and case.shift == -(2**-20)),
            next(case for case in cases if case.label == "mode=0,rate=0.001,line=0"
                 and case.family == 0 and case.x == 0 and case.shift == raster.float_from_bits(0x3effffff)),
            next(case for case in cases if case.label == "mode=0,rate=13.5,line=119"
                 and case.family == 0 and case.x == 0 and case.shift == 0),
            next(case for case in cases if case.label == "seed=42031,length-boundary"),
        ]
        results, _ = consumer_precision.compare(selected)
        for index, (_, actual, narrowed, expected) in enumerate(results):
            self.assertEqual(actual, expected)
            self.assertNotEqual(actual[(0, 2, 3, 4)[index]], narrowed[(0, 2, 3, 4)[index]])

    def test_half_rate_does_not_cancel_fp64_rounding(self):
        """A mathematically exact 2:1 ratio can straddle a sample boundary."""
        case = next(case for case in consumer_precision.cases()
                    if case.label == "mode=1,rate=13.5,line=234"
                    and case.family == 0 and case.x == 1 and case.shift == 0)
        [(case, actual, _, expected)], _ = consumer_precision.compare([case])
        self.assertEqual(actual, expected)
        self.assertEqual(raster.float_from_bits(actual[0]), 200627.0)
        self.assertEqual(2 * (case.start + case.x), 200628.0)

    def test_profile_width_to_bounded_field_length(self):
        """Feed profile-derived width to the FP64-free field-length candidate."""
        rates = [raster.float_bits(value) for value in (0.0, -0.0, 0.001, 13.5, 32.0, 54.0)]
        rates.append(0x4290480f)
        cases = [(mode, rate, height)
                 for mode in range(len(width.profiles())) for rate in rates
                 for height in (1, 240, 262, 313)]
        words = [word for mode, rate, height in cases
                 for word in (mode, rate, raster.float_bits(height), 0xdeadbeef, 0xdeadbeef)]
        reference = vulkan_compute.compile_shader(
            Path("integration") / "reference-consumer-length.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"],
        )
        candidate = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-consumer-length.comp",
            [width.generated_width_include(), geometry.generated_geometry_include()],
        )
        raster.require_no_fp64(candidate)
        actual, device = raster.dispatch_words(reference, words, 5)
        proposed, other = raster.dispatch_words(candidate, words, 5)
        self.assertEqual(device, other)
        for index, (mode, rate, height) in enumerate(cases):
            with self.subTest(mode=mode, rate=hex(rate), height=height):
                working = width.oracle(width.Case(mode, rate, 0, False, 0))
                output_width = max(1.0, working * 0.5)
                expected_length = math.ceil(consumer_precision.f64(Fraction.from_float(output_width) * height))
                self.assertEqual(actual[index * 5 + 3], raster.float_bits(expected_length))
                self.assertEqual(proposed[index * 5 + 3], expected_length)
                self.assertEqual(proposed[index * 5 + 4], actual[index * 5 + 4])

    def test_field_length_candidate_rejects_unsupported_inputs(self):
        """Reject invalid modes, sub-kHz rates and unrepresentable endpoints."""
        valid = (1, raster.float_bits(32), raster.float_bits(240))
        cases = [
            (0xffffffff, valid[1], valid[2]),
            (valid[0], 1, valid[2]),
            (valid[0], 0x80000001, valid[2]),
            (valid[0], raster.float_bits(0.0009), valid[2]),
            (valid[0], 0x7f800000, valid[2]),
            (valid[0], 0x7fc00000, valid[2]),
            (valid[0], valid[1], raster.float_bits(0)),
            (valid[0], valid[1], raster.float_bits(1.5)),
            (valid[0], valid[1], raster.float_bits(2**24)),
            (valid[0], valid[1], raster.float_bits(2**23)),
        ]
        words = [word for case in cases for word in (*case, 0, 0)]
        candidate = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-consumer-length.comp",
            [width.generated_width_include(), geometry.generated_geometry_include()],
        )
        raster.require_no_fp64(candidate)
        results, _ = raster.dispatch_words(candidate, words, 5)
        for index, case in enumerate(cases):
            with self.subTest(case=case):
                self.assertEqual(results[index * 5 + 3:index * 5 + 5], [0xffffffff, 0xffffffff])

    def test_profile_exceptional_field_storage_length(self):
        """Compare generated exceptional-field storage lengths with the limb candidate."""
        cases = []
        for mode in range(len(width.profiles())):
            profile_modes = [
                mode_data for profile in json.loads(
                    (raster.ROOT / "presetdata" / "timing-profiles.json").read_text(encoding="utf-8")
                )["profiles"] for mode_data in profile["modes"]
            ]
            if mode == 0:
                realized_heights = (240.0,)
                profile = None
            else:
                profile = profile_modes[mode - 1]
                realized_heights = set()
                progressive = profile["field_lines"].get("progressive")
                if progressive:
                    realized_heights.add(float(progressive["even"]))
                    realized_heights.add(float(progressive["odd"]))
                interlaced = profile["field_lines"].get("interlaced")
                if interlaced:
                    realized_heights.add(float(interlaced["even"] + interlaced["odd"]))
            for height in sorted(realized_heights):
                for frame_count in (0, 1, 7):
                    for field_odd in (0.0, 1.0):
                        field_clocks, nominal = _field_clock_sum(mode, height, frame_count, field_odd)
                        cases.append((mode, raster.float_bits(32.0), raster.float_bits(height),
                                      frame_count, raster.float_bits(field_odd),
                                      raster.float_bits(858.0), nominal, field_clocks))
        words = [word for case in cases for word in (*case, 0)]
        reference = vulkan_compute.compile_shader(
            Path("integration") / "reference-profile-storage.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"],
        )
        candidate = vulkan_compute.compile_shader(
            Path("integration") / "pseudo64-profile-storage.comp",
            [raster.EXPERIMENT_SHADERCASES / "integration",
             width.generated_width_include(), geometry.generated_geometry_include()],
        )
        raster.require_no_fp64(candidate)
        actual, device = raster.dispatch_words(reference, words, 9)
        proposed, other = raster.dispatch_words(candidate, words, 9)
        self.assertEqual(device, other)
        for index, case in enumerate(cases):
            mode, rate, height, frame_count, field_odd, legacy, nominal, field_clocks = case
            with self.subTest(mode=mode, height=raster.float_from_bits(height),
                              frame=frame_count, field=raster.float_from_bits(field_odd), rate=hex(rate)):
                if mode == 0:
                    continue
                candidate_value = raster.float_from_bits(proposed[index * 9 + 8])
                reference_value = raster.float_from_bits(actual[index * 9 + 8])
                self.assertEqual(
                    proposed[index * 9 + 8], actual[index * 9 + 8],
                    f"mode={mode} field_clocks={field_clocks} nominal={nominal} "
                    f"candidate={candidate_value} reference={reference_value}")

    def test_profile_famicom_gate_candidate(self):
        """Compare exact profile-1 NTSC carrier gates with the FP64 reference."""
        cases = []
        for sample_index in tuple(range(0, 256)) + (3412, 3413, 6825):
            for color in range(16):
                for emphasis in range(8):
                    cases.append((sample_index, color, emphasis))
        words = [word for sample_index, color, emphasis in cases
                 for word in (sample_index, color, emphasis, 0, 0)]
        reference = vulkan_compute.compile_shader(
            Path("integration") / "reference-famicom-gate.comp", [])
        candidate = vulkan_compute.compile_shader(
            Path("integration") / "pseudo64-famicom-gate.comp", [])
        raster.require_no_fp64(candidate)
        actual, device = raster.dispatch_words(reference, words, 5)
        proposed, other = raster.dispatch_words(candidate, words, 5)
        self.assertEqual(device, other)
        mismatches = []
        for index, case in enumerate(cases):
            if actual[index * 5 + 3] != proposed[index * 5 + 3]:
                mismatches.append((case, actual[index * 5 + 3], proposed[index * 5 + 3]))
        self.assertEqual(mismatches, [])
        self.assertGreater(len(cases), 30000)

    def test_famicom_profile_phase_and_gates(self):
        """Compare packaged Famicom phase and gates on the documented SFC estimate."""
        profiles = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(
            encoding="utf-8"))["profiles"]
        sfc = next(profile for profile in profiles if profile["name"] == "sfc")
        self.assertEqual([mode["name"] for mode in sfc["modes"]], ["ntsc", "pal", "palm", "paln"])
        self.assertEqual([mode["pixel_clock_multiplier"] for mode in sfc["modes"]],
                         [[6, 1], [24, 5], [6, 1], [6, 1]])
        self.assertEqual([mode["initial_phase_degrees"] for mode in sfc["modes"]], [0, 0, 0, 0])
        cases = []
        for mode, profile in enumerate(sfc["modes"], 1):
            blank = profile["raster"]["horizontal_sync_cycles"] + profile["raster"]["horizontal_back_porch_cycles"]
            top = profile["raster"]["vertical_sync_lines"] + profile["raster"]["vertical_back_porch_lines"]
            for height in (224.0, 448.0):
                active_height = int(height / 2 if height > profile["raster"]["interlace_height_threshold"]
                                    else height)
                for frame in (0, 1, 2, 3, 7, 0xffffffff):
                    for field in (0.0, 1.0):
                        for offset in (-180.0, -90.0, 0.0, 90.0, 180.0):
                            for line in (top, top + 1, top + 80, top + 81,
                                         top + active_height - 2, top + active_height - 1):
                                for column in range(24):
                                    sample = line * profile["clocks_per_line"] + blank + column
                                    for debug_pal in ((0, 1) if mode == 1 else (0,)):
                                        cases.append((mode, raster.float_bits(height), frame,
                                                      raster.float_bits(field), raster.float_bits(offset),
                                                      sample, line, debug_pal))
            for height in (224.0, 448.0):
                for offset in range(-180, 181):
                    for line in (top, top + 1):
                        for column in range(24):
                            sample = line * profile["clocks_per_line"] + blank + column
                            for debug_pal in ((0, 1) if mode == 1 else (0,)):
                                cases.append((mode, raster.float_bits(height), 1,
                                              raster.float_bits(0.0), raster.float_bits(float(offset)),
                                              sample, line, debug_pal))
        words = [value for case in cases for value in (*case, 0, 0, 0)]
        content = timing_texture.famicom_phase_source()
        directory = vulkan_compute.CACHE / ("famicom-phase-" + hashlib.sha256(
            content.encode("utf-8")).hexdigest())
        timing_texture.cache_text(directory / "famicom-phase-test.inc", content)
        reference = vulkan_compute.compile_shader(
            Path("integration") / "reference-famicom-phase.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include", directory])
        candidate = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-famicom-phase.comp",
            [field_phase.generated_profile_include(), width.generated_width_include(),
             geometry.generated_geometry_include()])
        raster.require_no_fp64(candidate)
        actual, device = raster.dispatch_words(reference, words, 11)
        proposed, other = raster.dispatch_words(candidate, words, 11)
        self.assertEqual(device, other)
        gate_mismatches = []
        phase_mismatches = []
        initial_oracles = {}
        max_reference_error = 0.0
        max_oracle_error = 0.0
        for index, case in enumerate(cases):
            mode, height, frame, field, offset, sample, line, debug_pal = case
            profile = sfc["modes"][mode - 1]
            carrier = Fraction(profile["pixel_clock_multiplier"][1], profile["pixel_clock_multiplier"][0])
            key = (mode, height, frame, field, offset)
            if key not in initial_oracles:
                interlaced = raster.float_from_bits(height) > profile["raster"]["interlace_height_threshold"]
                clocks = profile["field_clocks"]["interlaced" if interlaced else "progressive"]
                first_odd = ((profile["first_field"] == "odd")
                             != (raster.float_from_bits(field) > 0.5))
                elapsed = (frame // 2) * (clocks["even"] + clocks["odd"])
                if frame % 2:
                    elapsed += clocks["odd" if first_odd else "even"]
                initial_oracles[key] = (elapsed * carrier
                                        + Fraction.from_float(raster.float_from_bits(offset)) / 360) % 1
            initial_oracle = initial_oracles[key]
            for initial_bits in (actual[index * 11 + 8], proposed[index * 11 + 8]):
                initial = raster.float_from_bits(initial_bits)
                if not math.isfinite(initial):
                    phase_mismatches.append((case, "initial", initial))
                    continue
                distance = abs((Fraction.from_float(initial) % 1) - initial_oracle)
                if min(distance, 1 - distance) > Fraction(1, 360):
                    phase_mismatches.append((case, "initial oracle", initial, float(initial_oracle)))
            phase_offset = raster.float_from_bits(raster.float_bits(
                (-75.0 if mode != 1 or debug_pal else -60.0) / 360.0))
            oracle = (initial_oracle + sample * carrier + Fraction.from_float(phase_offset)) % 1
            if (mode != 1 or debug_pal) and line % 2:
                oracle = (-oracle) % 1
            reference_phase = raster.float_from_bits(actual[index * 11 + 9])
            candidate_phase = raster.float_from_bits(proposed[index * 11 + 9])
            delta = abs(reference_phase - candidate_phase)
            if math.isfinite(delta):
                max_reference_error = max(max_reference_error, min(delta, 1.0 - delta))
            if not math.isfinite(delta) or min(delta, 1.0 - delta) > 1.0 / 360.0:
                phase_mismatches.append((case, reference_phase, candidate_phase))
            for result in (reference_phase, candidate_phase):
                if not math.isfinite(result):
                    phase_mismatches.append((case, "nonfinite", result))
                    continue
                distance = abs((Fraction.from_float(result) % 1) - oracle)
                max_oracle_error = max(max_oracle_error, float(min(distance, 1 - distance)))
                if min(distance, 1 - distance) > Fraction(1, 360):
                    phase_mismatches.append((case, "oracle", result, float(oracle)))
            if actual[index * 11 + 10] != proposed[index * 11 + 10]:
                gate_mismatches.append((case, actual[index * 11 + 8:index * 11 + 11],
                                        proposed[index * 11 + 8:index * 11 + 11]))
        self.assertEqual(phase_mismatches, [],
                         f"phase mismatches: {phase_mismatches[:5]}, max reference error "
                         f"{max_reference_error}, max oracle error {max_oracle_error}")
        self.assertEqual(gate_mismatches, [], f"gate mismatches ({len(gate_mismatches)}): {gate_mismatches[:5]}")

    def test_famicom_fractional_gate_boundaries(self):
        """Check adjacent binary32 offsets around the production gate thresholds."""
        cases = []
        for mode in range(1, 5):
            for frame in (0, 1):
                for line in (18, 19):
                    for column in range(24):
                        sample = line * 1364 + 252 + column
                        for degrees in range(-150, 151, 30):
                            for adjustment in (-0.003, 0.003):
                                bits = raster.float_bits(degrees + adjustment)
                                for adjacent in (-4, -2, -1, 0, 1, 2, 4):
                                    cases.append((mode, raster.float_bits(224.0), frame, 0,
                                                  bits + adjacent, sample, line, 0))
        rng = random.Random(93814)
        for _ in range(20000):
            mode = rng.randrange(1, 5)
            line = rng.randrange(18, 242)
            cases.append((mode, raster.float_bits(rng.choice((224.0, 448.0))), rng.getrandbits(32),
                          raster.float_bits(float(rng.randrange(2))),
                          raster.float_bits(rng.uniform(-180.0, 180.0)),
                          line * 1364 + 252 + rng.randrange(1024), line,
                          int(mode == 1 and rng.randrange(2) != 0)))
        for mode in range(1, 5):
            for line in (18, 19):
                for column in range(24):
                    for bits in (0, 0x80000000, 1, 0x7fffff, 0x800000, 0x800001,
                                 0x80000001, 0x807fffff, 0x80800000):
                        cases.append((mode, raster.float_bits(224.0), 0, 0, bits,
                                      line * 1364 + 252 + column, line, 0))
        content = timing_texture.famicom_phase_source()
        directory = vulkan_compute.CACHE / ("famicom-phase-" + hashlib.sha256(
            content.encode("utf-8")).hexdigest())
        timing_texture.cache_text(directory / "famicom-phase-test.inc", content)
        reference = vulkan_compute.compile_shader(
            Path("integration") / "reference-famicom-phase.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include", directory])
        candidate = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-famicom-phase.comp",
            [field_phase.generated_profile_include(), width.generated_width_include(),
             geometry.generated_geometry_include()])
        raster.require_no_fp64(candidate)
        words = [value for case in cases for value in (*case, 0, 0, 0)]
        actual, device = raster.dispatch_words(reference, words, 11)
        proposed, other = raster.dispatch_words(candidate, words, 11)
        self.assertEqual(device, other)
        mismatches = [(case, actual[index * 11 + 10], proposed[index * 11 + 10])
                      for index, case in enumerate(cases)
                      if actual[index * 11 + 10] != proposed[index * 11 + 10]]
        self.assertEqual(mismatches, [], f"gate mismatches ({len(mismatches)}): {mismatches[:5]}")
        statement = "    int phase_index = int(mod(floor(12.0 * phase_cycles + 1e-4), 12.0));"
        separate = """    precise float scaled = 12.0 * phase_cycles;
    precise float biased = scaled + 1e-4;
    int phase_index = int(mod(floor(biased), 12.0));"""
        fused = "    int phase_index = int(mod(floor(fma(12.0, phase_cycles, 1e-4)), 12.0));"
        results = {}
        for label, replacement in (("separate", separate), ("fused", fused)):
            variant = famicom_waveform.replace_once(content, statement, replacement)
            path = vulkan_compute.CACHE / ("famicom-gate-contraction-"
                + hashlib.sha256(variant.encode("utf-8")).hexdigest())
            timing_texture.cache_text(path / "famicom-phase-test.inc", variant)
            shader = vulkan_compute.compile_shader(
                Path("integration") / "reference-famicom-phase.comp",
                [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include", path])
            results[label], variant_device = raster.dispatch_words(shader, words, 11)
            self.assertEqual(device, variant_device)
        fused_mismatches = sum(actual[i * 11 + 10] != results["fused"][i * 11 + 10]
                               for i in range(len(cases)))
        separate_mismatches = sum(actual[i * 11 + 10] != results["separate"][i * 11 + 10]
                                  for i in range(len(cases)))
        self.assertEqual(fused_mismatches, 0)
        self.assertGreater(separate_mismatches, 0)

    def test_famicom_fragment_packed_texture(self):
        """Compare the full waveform at real packed coordinates against an independent oracle."""
        profiles = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(
            encoding="utf-8"))["profiles"]
        modes = next(profile for profile in profiles if profile["name"] == "sfc")["modes"]
        records, expected, representatives = [], [], {}
        colors, waveform_states = set(), set()
        reciprocal = raster.float_from_bits(raster.float_bits(0.01))

        def voltage(color, level, emphasis, phase_index):
            """Calculate the expected Famicom waveform voltage bits."""
            emph = color < 14 and any((emphasis & bit) and (gate + phase_index) % 12 < 6
                                      for bit, gate in ((1, 12), (2, 4), (4, 8)))
            high = (color + phase_index) % 12 < 6
            if color >= 14:
                ire = 0
            elif color == 0 or (high and color != 13):
                ire = (26, 51, 82, 82)[level] if emph else (43, 74, 110, 110)[level]
            else:
                ire = (-17, -8, 19, 56)[level] if emph else (-12, 0, 34, 80)[level]
            return raster.float_bits(ire * reciprocal)

        for mode_id, mode in enumerate(modes, 1):
            for line in (17, 18, 19, 100, 101, 102, 103, 241, 242, 259, 260, 261, 262, 311, 312):
                columns = range(512) if 100 <= line <= 103 else (-252, -1, 0, 1, 23, 511, 1022, 1023, 1024, 1100)
                for column in columns:
                    height = 224.0 if column % 2 else 448.0
                    frame = (column // 64) % 4
                    field = float((column // 32) % 2)
                    odd = ((frame + int(mode["first_field"] == "odd") + int(field)) & 1) != 0
                    scan = "interlaced" if height > mode["raster"]["interlace_height_threshold"] else "progressive"
                    adjustment = sum(item["clocks"] - mode["clocks_per_line"]
                                     for item in mode.get("line_overrides", [])
                                     if item["scan"] == scan and item["field"] == ("odd" if odd else "even")
                                     and line >= item["line"])
                    sample = line * mode["clocks_per_line"] + adjustment + 252 + column
                    x, y = sample % 1024, sample // 1024
                    color, level, emphasis = x % 16, y % 4, (x // 16) % 8
                    colors.add((color, level, emphasis))
                    offset = (column % 7 - 3) * 30
                    debug_pal = int(mode_id == 1 and column % 3 == 0)
                    record = (mode_id, raster.float_bits(height), frame, raster.float_bits(field),
                              raster.float_bits(float(offset)), sample, debug_pal, 1)
                    clocks = mode["field_clocks"][scan]
                    first = (mode["first_field"] == "odd") != (field > 0.5)
                    elapsed = (frame // 2) * (clocks["even"] + clocks["odd"])
                    if frame % 2:
                        elapsed += clocks["odd" if first else "even"]
                    ratio = Fraction(mode["pixel_clock_multiplier"][1], mode["pixel_clock_multiplier"][0])
                    initial = raster.float_from_bits(raster.float_bits(float(
                        (elapsed * ratio + Fraction(offset, 360)) % 1)))
                    pal = mode_id != 1 or debug_pal != 0
                    phase64 = sample * float(ratio) + initial + raster.float_from_bits(
                        raster.float_bits((-75.0 if pal else -60.0) / 360.0))
                    phase = raster.float_from_bits(raster.float_bits(phase64 - math.floor(phase64)))
                    if pal and line % 2:
                        phase = raster.float_from_bits(raster.float_bits((-phase) % 1.0))
                    phase_index = int(math.floor(12.0 * phase + 1e-4)) % 12
                    field_length = clocks["odd" if odd else "even"]
                    if sample >= field_length:
                        pixel = (0, 0, 0, 0)
                    elif not (18 <= line < 242 and 0 <= column < 1024):
                        source_reciprocal = raster.float_from_bits(raster.float_bits(1.0 / 15.0))
                        pixel = (raster.float_bits(color * source_reciprocal), 0, 0, raster.float_bits(1.0))
                    else:
                        waveform_states.add((color, level, emphasis, phase_index))
                        representatives.setdefault((color, level, emphasis),
                                                   (record, phase_index, pal and line % 2, offset))
                        pixel = (voltage(color, level, emphasis, phase_index), 0, 0, raster.float_bits(1.0))
                    for source_width in (256.0, 512.0):
                        records.append((*record, raster.float_bits(source_width)))
                        expected.append(pixel)
        self.assertEqual(len(colors), 512)
        self.assertEqual(len(representatives), 512)
        for (color, level, emphasis), (record, phase_index, inverted, offset) in representatives.items():
            for step in range(12):
                adjusted_offset = (offset + step * 30 + 180) % 360 - 180
                adjusted_phase = (phase_index + (-step if inverted else step)) % 12
                adjusted = (*record[:4], raster.float_bits(float(adjusted_offset)), *record[5:])
                waveform_states.add((color, level, emphasis, adjusted_phase))
                for source_width in (256.0, 512.0):
                    records.append((*adjusted, raster.float_bits(source_width)))
                    expected.append((voltage(color, level, emphasis, adjusted_phase), 0, 0,
                                     raster.float_bits(1.0)))
        self.assertEqual(len(waveform_states), 512 * 12)
        for lane in range(11):
            records.extend(((1, raster.float_bits(224.0), 0, 0, 0, 18 * 1364 + 252, 0, 0, raster.float_bits(256.0)),
                            (1, raster.float_bits(224.0), 0, 0, 0, lane, 0, 1, raster.float_bits(256.0)),
                            (1, raster.float_bits(224.0), 0, 0, 0, 900000, 0, 1, raster.float_bits(256.0))))
            source_reciprocal = raster.float_from_bits(raster.float_bits(1.0 / 15.0))
            expected.extend(((raster.float_bits(1.0), 0, raster.float_bits(1.0), raster.float_bits(1.0)),
                             (raster.float_bits(lane * source_reciprocal), 0, 0, raster.float_bits(1.0)),
                             (0, 0, 0, 0)))
        while len(records) % 11:
            records.append(records[-1])
            expected.append(expected[-1])
        rows = len(records) // 11
        words = [0] * 44 + [value for record in records for value in record]
        data = struct.pack(f"<{len(words)}I", *words)
        vertex = vulkan_compute.compile_shader(Path("integration") / "timing-texture.vert", [])
        producer = vulkan_compute.compile_shader(Path("integration") / "famicom-waveform-producer.frag", [])
        reference = famicom_waveform.compile_waveform(False, physical_source=True)
        candidate = famicom_waveform.compile_waveform(True, physical_source=True)
        actual, device = vulkan_compute.execute_fragments(
            vertex, producer, reference, data, rows=rows, buffer_words=len(words), source_size=(1024, 512))
        proposed, other = vulkan_compute.execute_fragments(
            vertex, producer, candidate, data, rows=rows, buffer_words=len(words), source_size=(1024, 512))
        self.assertEqual(device, other)
        actual_pixels = list(struct.iter_unpack("<4I", actual))
        proposed_pixels = list(struct.iter_unpack("<4I", proposed))
        mismatches = [(records[i], actual_pixels[i], proposed_pixels[i])
                      for i in range(len(records)) if actual_pixels[i] != proposed_pixels[i]]
        self.assertEqual(mismatches[:5], [], f"waveform mismatches: {len(mismatches)}")
        mismatches = [(records[i], actual_pixels[i], expected[i])
                      for i in range(len(records)) if actual_pixels[i] != expected[i]]
        self.assertEqual(mismatches[:5], [], f"waveform oracle mismatches: {len(mismatches)}")

    def test_profile_field_rate_limb_candidate(self):
        """Compare the bounded field-rate limb candidate with the FP64 contract."""
        cases = []
        profile_modes = [
            mode_data for profile in json.loads(
                (raster.ROOT / "presetdata" / "timing-profiles.json").read_text(encoding="utf-8")
            )["profiles"] for mode_data in profile["modes"]
        ]
        for mode_index, profile in enumerate(profile_modes, 1):
            heights = set()
            for scan in profile["field_lines"].values():
                heights.update((float(scan["even"]), float(scan["odd"])))
            for height in sorted(heights):
                for frame_count in (0, 1, 7):
                    for field_odd in (0.0, 1.0):
                        for subframes in (1, 2, 3, 4):
                            cases.append((mode_index, raster.float_bits(height),
                                          frame_count, raster.float_bits(field_odd),
                                          subframes))
        words = [word for mode, height, frame, field, subframes in cases
                 for word in (mode, height, frame, field, subframes,
                              raster.float_bits(59.94), 0)]
        reference = vulkan_compute.compile_shader(
            Path("integration") / "reference-profile-field-rate.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"],
        )
        candidate = vulkan_compute.compile_shader(
            Path("integration") / "pseudo64-profile-field-rate.comp",
            [raster.EXPERIMENT_SHADERCASES / "integration",
             raster.ROOT / "tests" / "experiments" / "shadercases" / "unit",
             field_rate.generated_profile_include()],
        )
        raster.require_no_fp64(candidate)
        actual, device = raster.dispatch_words(reference, words, 7)
        proposed, other = raster.dispatch_words(candidate, words, 7)
        self.assertEqual(device, other)
        mismatches = 0
        first = None
        worst = None
        worst_distance = -1
        for index, case in enumerate(cases):
            reference_bits = actual[index * 7 + 5]
            candidate_bits = proposed[index * 7 + 5]
            if reference_bits != candidate_bits:
                mismatches += 1
                distance = abs(reference_bits - candidate_bits)
                if first is None:
                    first = (case, reference_bits, candidate_bits)
                if distance > worst_distance:
                    worst_distance = distance
                    worst = (case, reference_bits, candidate_bits)
                with self.subTest(case=case):
                    self.assertNotEqual(reference_bits, candidate_bits)
        self.assertGreater(len(cases), 100)
        self.assertEqual(mismatches, 0, f"first={first}, worst={worst}")

    def test_profile_field_rate_invalid_domains(self):
        """Reject invalid modes, heights and zero subframes explicitly."""
        cases = (
            (0xffffffff, raster.float_bits(240.0), 0, raster.float_bits(0.0), 1),
            (0, raster.float_bits(240.0), 0, raster.float_bits(0.0), 1),
            (1, raster.float_bits(0.0), 0, raster.float_bits(0.0), 1),
            (1, raster.float_bits(240.0), 0, raster.float_bits(0.0), 0),
            (1, raster.float_bits(float("inf")), 0, raster.float_bits(0.0), 1),
        )
        words = [word for mode, height, frame, field, subframes in cases
                 for word in (mode, height, frame, field, subframes,
                              raster.float_bits(59.94), 0)]
        candidate = vulkan_compute.compile_shader(
            Path("integration") / "pseudo64-profile-field-rate.comp",
            [raster.EXPERIMENT_SHADERCASES / "integration",
             raster.ROOT / "tests" / "experiments" / "shadercases" / "unit",
             field_rate.generated_profile_include()],
        )
        raster.require_no_fp64(candidate)
        results, _ = raster.dispatch_words(candidate, words, 7)
        for index, case in enumerate(cases):
            with self.subTest(case=case):
                self.assertEqual(results[index * 7 + 5] & 0x7fffffff,
                                 0x7fc00000 & 0x7fffffff)

    def test_realized_field_rate_preset_integrations(self):
        """Require exact field rates for shipped profile parameter integrations."""
        profiles = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(
            encoding="utf-8"))["profiles"]
        cases = []
        mode_index = 0
        for profile in profiles:
            for mode in profile["modes"]:
                mode_index += 1
                heights = {output["size"][1] for output in profile["output_modes"]
                           if mode["name"] in output["timing_modes"]}
                for height in sorted(heights):
                    for frame_count in (0, 1):
                        for field_odd in (0.0, 1.0):
                            for subframe_count in (1, 2, 3, 4):
                                cases.append((profile["name"], mode_index,
                                              raster.float_bits(float(height)),
                                              frame_count, raster.float_bits(field_odd),
                                              subframe_count))
        self.assertTrue(cases)
        words = [word for preset, mode, height, frame, field, subframes in cases
                 for word in (mode, height, frame, field, subframes,
                              raster.float_bits(59.94), 0)]
        reference = vulkan_compute.compile_shader(
            Path("integration") / "reference-profile-field-rate.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"],
        )
        candidate = vulkan_compute.compile_shader(
            Path("integration") / "pseudo64-profile-field-rate.comp",
            [raster.EXPERIMENT_SHADERCASES / "integration",
             raster.ROOT / "tests" / "experiments" / "shadercases" / "unit",
             field_rate.generated_profile_include()],
        )
        raster.require_no_fp64(candidate)
        actual, device = raster.dispatch_words(reference, words, 7)
        proposed, other = raster.dispatch_words(candidate, words, 7)
        self.assertEqual(device, other)
        mismatches = []
        modes = [mode for profile in profiles for mode in profile["modes"]]
        for index, case in enumerate(cases):
            _, mode, height, frame, field, subframes = case
            profile = modes[mode - 1]
            source_height = raster.float_from_bits(height)
            threshold = profile["raster"].get("interlace_height_threshold")
            scan = "interlaced" if threshold is not None and source_height > threshold else "progressive"
            odd = (frame + int(profile["first_field"] == "odd")
                   + int(raster.float_from_bits(field) > 0.5)) % 2
            clocks = profile["field_clocks"][scan]["odd" if odd else "even"]
            pixel_clock = float(width.profiles()[mode][0])
            rate = float(Fraction.from_float(pixel_clock) / Fraction(str(clocks)))
            expected = raster.float_bits(float(Fraction.from_float(rate) * subframes))
            reference_bits = actual[index * 7 + 5]
            candidate_bits = proposed[index * 7 + 5]
            if reference_bits != expected or candidate_bits != expected:
                mismatches.append((case, expected, reference_bits, candidate_bits))
        self.assertEqual(mismatches, [], f"realized-preset mismatches: {mismatches[:5]}")

        gate_mismatches = []
        for index, (preset, mode, height, frame, field, subframes) in enumerate(cases):
            reference_rate = raster.float_from_bits(actual[index * 7 + 5])
            candidate_rate = raster.float_from_bits(proposed[index * 7 + 5])
            if reference_rate > 0.0 and candidate_rate > 0.0:
                reference_pal = reference_rate <= 55.0
                candidate_pal = candidate_rate <= 55.0
                if reference_pal != candidate_pal:
                    gate_mismatches.append((cases[index], reference_rate, candidate_rate))
        self.assertEqual(gate_mismatches, [])

    def test_realized_presentation_fitting(self):
        """Compare fitting at the actual SD and VGA preset filter dimensions."""
        cases = []
        for preset, mode, source_width, height, output_rate, texture_width, texture_height in _preset_presentation_cases():
            for frame_count in (0, 1):
                for field_odd in (0.0, 1.0):
                    cases.append((preset, mode, source_width, raster.float_bits(float(height)),
                                  frame_count, raster.float_bits(field_odd),
                                  raster.float_bits(texture_width), raster.float_bits(texture_height),
                                  raster.float_bits(output_rate)))
        self.assertTrue(cases)
        words = [word for preset, mode, _, height, frame, field, texture_width, texture_height, output_rate
                 in cases for word in (mode, height, frame, field, texture_width,
                                      texture_height, output_rate,
                                      int(preset in ("teradrive", "pckd863g")), 0)]
        reference = vulkan_compute.compile_shader(
            Path("integration") / "reference-profile-presentation.comp",
            [_generated_presentation_include(), vulkan_compute.generate_timing_include(),
             raster.ROOT / "shaders" / "include"],
        )
        candidate = vulkan_compute.compile_shader(
            Path("integration") / "pseudo64-profile-presentation.comp",
            [raster.EXPERIMENT_SHADERCASES / "integration",
             width.generated_width_include(), geometry.generated_geometry_include()],
        )
        raster.require_no_fp64(candidate)
        actual, device = raster.dispatch_words(reference, words, 9)
        proposed, other = raster.dispatch_words(candidate, words, 9)
        self.assertEqual(device, other)
        profiles = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(
            encoding="utf-8"))["profiles"]
        modes = [mode for profile in profiles for mode in profile["modes"]]
        mismatches = []
        for index, case in enumerate(cases):
            preset, mode, _, height, frame, field, texture_width, texture_height, rate = case
            expected = _profile_presentation_oracle(
                mode, raster.float_from_bits(height), frame, raster.float_from_bits(field),
                (raster.float_from_bits(texture_width), raster.float_from_bits(texture_height)),
                raster.float_from_bits(rate), modes, preset in ("teradrive", "pckd863g"))
            if actual[index * 9 + 8] != expected or proposed[index * 9 + 8] != expected:
                mismatches.append((case, expected, actual[index * 9 + 8], proposed[index * 9 + 8]))
        self.assertEqual(mismatches, [], f"presentation mismatches: {mismatches[:5]}")

    def test_all_preset_automatic_presentation_fitting(self):
        """Exercise automatic, regional and documented manual mode selection for shipped presets."""
        cases = _all_preset_presentation_cases()
        self.assertEqual(len({case[0] for case in cases}),
                         len(list((raster.ROOT / "presetdata" / "input").rglob("*.json"))))
        select_words = [word for _, _, profile, (source_width, height), fps, region_525,
                        region_625, timing_mode, _, _, _, _, _ in cases
                        for word in (raster.float_bits(float(profile)), raster.float_bits(float(source_width)),
                                     raster.float_bits(float(height)), raster.float_bits(fps),
                                     raster.float_bits(region_525), raster.float_bits(region_625),
                                     raster.float_bits(timing_mode), 0)]
        selector = vulkan_compute.compile_shader(
            Path("integration") / "reference-preset-mode.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"])
        selected, device = raster.dispatch_words(selector, select_words, 8)
        mismatches = [(case, selected[index * 8 + 7]) for index, case in enumerate(cases)
                      if selected[index * 8 + 7] != case[8]]
        self.assertEqual(mismatches[:5], [], f"automatic mode mismatches: {len(mismatches)}")

        profiles = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(
            encoding="utf-8"))["profiles"]
        modes = [mode for profile in profiles for mode in profile["modes"]]
        variants = list(cases)
        for case in cases:
            if case[1] == "disp/crt-rgb-vga.json":
                rates = {0.0, 50.0, 100.0, 200.0, 300.0, *_vga_boundary_rates(case, modes)}
                variants.extend(case[:9] + (rate,) + case[10:] for rate in sorted(rates))
        matrix = [(case, frame, field) for case in variants for frame in (0, 1) for field in (0.0, 1.0)]
        words = [word for case, frame, field in matrix
                 for word in (case[8], raster.float_bits(float(case[3][1])), frame,
                              raster.float_bits(field), raster.float_bits(case[10][0]),
                              raster.float_bits(case[10][1]), raster.float_bits(case[9]),
                              int(case[1] == "disp/crt-rgb-vga.json"), 0)]
        reference = vulkan_compute.compile_shader(
            Path("integration") / "reference-profile-presentation.comp",
            [_generated_presentation_include(), vulkan_compute.generate_timing_include(),
             raster.ROOT / "shaders" / "include"])
        candidate = vulkan_compute.compile_shader(
            Path("integration") / "pseudo64-profile-presentation.comp",
            [raster.EXPERIMENT_SHADERCASES / "integration",
             width.generated_width_include(), geometry.generated_geometry_include()])
        raster.require_no_fp64(candidate)
        actual, reference_device = raster.dispatch_words(reference, words, 9)
        proposed, candidate_device = raster.dispatch_words(candidate, words, 9)
        self.assertEqual(device, reference_device)
        self.assertEqual(device, candidate_device)
        mismatches = []
        for index, (case, frame, field) in enumerate(matrix):
            expected = _profile_presentation_oracle(
                case[8], case[3][1], frame, field, case[10], case[9], modes,
                case[1] == "disp/crt-rgb-vga.json")
            if actual[index * 9 + 8] != expected or proposed[index * 9 + 8] != expected:
                mismatches.append((case[0], frame, field, expected,
                                   actual[index * 9 + 8], proposed[index * 9 + 8]))
        self.assertEqual(mismatches[:5], [], f"preset fit mismatches: {len(mismatches)}")
        self.assertEqual({actual[index * 9 + 8] for index in range(len(matrix))}, {0, 1})

    def test_preset_presentation_full_filter(self):
        """Integrate the fit candidate into shipped RGB and legacy YBR filter procedures."""
        grouped = {}
        for case in _all_preset_presentation_cases():
            if case[1] != "disp/crt-cv-sd-send.json":
                grouped.setdefault(case[0], []).append(case)
        samples = ((0, 0), (1, 1), (100, 18), (500, 100), (1000, 261), (2047, 480))
        shaders = {}
        profiles = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(
            encoding="utf-8"))["profiles"]
        modes = [mode for profile in profiles for mode in profile["modes"]]
        vertex = vulkan_compute.compile_shader(Path("integration") / "timing-texture.vert", [])
        producer = vulkan_compute.compile_shader(Path("integration") / "famicom-waveform-producer.frag", [])
        families = sorted({("crt-rgb-" not in case[1], case[12])
                           for choices in grouped.values() for case in choices})
        for component, source_size in families:
            records = []
            for name, choices in grouped.items():
                modes_for_preset = {}
                for case in choices:
                    modes_for_preset.setdefault(case[8], []).append(case)
                selected = [case for same_mode in modes_for_preset.values()
                            for case in (same_mode[0], same_mode[-1])]
                if choices[0][1] == "disp/crt-rgb-vga.json":
                    selected.extend(case[:9] + (rate,) + case[10:]
                                    for case in list(selected)
                                    for rate in (0.0, 300.0, *_vga_boundary_rates(case, modes)))
                for case in selected:
                    if ("crt-rgb-" not in case[1]) != component or case[12] != source_size:
                        continue
                    parameters = case[11]
                    if component:
                        filters = [parameters[key] for key in
                                   ("DISPLAY_CUTOFF_Y", "DISPLAY_STOPBAND_Y",
                                    "DISPLAY_CUTOFF_BR", "DISPLAY_STOPBAND_BR")]
                    else:
                        filters = [parameters["DISPLAY_CUTOFF"], parameters["DISPLAY_STOPBAND"], 0.0, 0.0]
                    for index, (x, y) in enumerate(samples):
                        values = [float(case[2]), float(case[3][0]), float(case[3][1]), case[4],
                                  case[5], case[6], case[7], 0, float(index % 2), case[9],
                                  *case[10], float(x), float(y), *filters,
                                  parameters.get("USER_MONOCHROME", 0.0)]
                        words = [value if index == 7 else raster.float_bits(value)
                                 for index, value in enumerate(values)]
                        expected_fit = _profile_presentation_oracle(
                            case[8], case[3][1], 0, float(index % 2), case[10], case[9], modes,
                            case[1] == "disp/crt-rgb-vga.json")
                        records.append((name, tuple(words + [int(case[1] == "disp/crt-rgb-vga.json")]),
                                        expected_fit))
            self.assertTrue(records)
            while len(records) % 11:
                records.append(records[-1])
            words = [0] * 44 + [word for _, record, _ in records for word in record]
            data = struct.pack(f"<{len(words)}I", *words)
            for candidate in (False, True):
                shaders[candidate] = presentation_filter.compile_filter(
                    component, candidate, _generated_presentation_include())
            actual, device = vulkan_compute.execute_fragments(
                vertex, producer, shaders[False], data, rows=len(records) // 11,
                buffer_words=len(words), source_size=source_size)
            proposed, other = vulkan_compute.execute_fragments(
                vertex, producer, shaders[True], data, rows=len(records) // 11,
                buffer_words=len(words), source_size=source_size)
            self.assertEqual(device, other)
            actual_pixels = list(struct.iter_unpack("<4I", actual))
            proposed_pixels = list(struct.iter_unpack("<4I", proposed))
            mismatches = [(records[i][0], actual_pixels[i], proposed_pixels[i])
                          for i in range(len(records)) if actual_pixels[i] != proposed_pixels[i]]
            self.assertEqual(mismatches[:5], [], f"full-filter mismatches: {len(mismatches)}")
            magenta = (raster.float_bits(1.0), 0, raster.float_bits(1.0), raster.float_bits(1.0))
            invalid = [(records[i][0], records[i][2], pixel) for i, pixel in enumerate(actual_pixels)
                       if (pixel != magenta) != bool(records[i][2])]
            self.assertEqual(invalid[:5], [], f"unexpected texture-fit outputs: {len(invalid)}")
            self.assertGreater(len(set(actual_pixels)), 2)
            for name in {record[0] for record in records}:
                self.assertTrue(any(pixel not in ((0, 0, 0, 0), magenta)
                                    for record, pixel in zip(records, actual_pixels)
                                    if record[0] == name), name)

    def test_send_preset_presentation_fitting(self):
        """Check the timing-send fitting decision for the shipped PCE presets."""
        cases = [(case, frame, field) for case in _all_preset_presentation_cases()
                 if case[1] == "disp/crt-cv-sd-send.json"
                 for frame in (0, 1) for field in (0.0, 1.0)]
        self.assertTrue(cases)
        words = [word for case, frame, field in cases
                 for word in (case[8], raster.float_bits(float(case[3][1])), frame,
                              raster.float_bits(field), raster.float_bits(case[10][0]),
                              raster.float_bits(case[10][1]), 0, 0)]
        reference = vulkan_compute.compile_shader(
            Path("integration") / "reference-send-presentation.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"])
        candidate = vulkan_compute.compile_shader(
            Path("integration") / "pseudo64-send-presentation.comp",
            [raster.EXPERIMENT_SHADERCASES / "integration",
             width.generated_width_include(), geometry.generated_geometry_include()])
        raster.require_no_fp64(candidate)
        actual, device = raster.dispatch_words(reference, words, 8)
        proposed, other = raster.dispatch_words(candidate, words, 8)
        self.assertEqual(device, other)
        modes = [mode for profile in json.loads(
            (raster.ROOT / "presetdata" / "timing-profiles.json").read_text(
                encoding="utf-8"))["profiles"] for mode in profile["modes"]]
        mismatches = []
        for index, (case, frame, field) in enumerate(cases):
            mode = modes[case[8] - 1]
            nominal = mode["clocks_per_line"]
            lines = mode["field_lines"]["progressive"]["even"]
            input_width = width.oracle(width.Case(case[8], raster.float_bits(32.0), 0, False, 0))
            output_width = max(1.0, input_width * 0.5)
            product = float(Fraction(nominal) * Fraction.from_float(output_width))
            required = math.ceil(float(Fraction.from_float(product) / nominal))
            expected = int(case[10][0] >= required and case[10][1] >= lines)
            if actual[index * 8 + 6] != expected or proposed[index * 8 + 6] != expected:
                mismatches.append((case[0], frame, field, expected,
                                   actual[index * 8 + 6], proposed[index * 8 + 6]))
        self.assertEqual(mismatches[:5], [], f"timing-send fit mismatches: {len(mismatches)}")

    def test_send_preset_presentation_full_filter(self):
        """Run the shipped send-based YBR fragment on production timing texels."""
        cases = [case for case in _all_preset_presentation_cases()
                 if case[1] == "disp/crt-cv-sd-send.json"]
        grouped = {}
        for case in cases:
            grouped.setdefault((case[3], case[8], case[4]), []).append(case)
        self.assertTrue(grouped)
        vertex = vulkan_compute.compile_shader(Path("integration") / "timing-texture.vert", [])
        timing_producer = timing_texture.compile_producer()
        copy = vulkan_compute.compile_shader(Path("integration") / "presentation-texture-copy.frag", [])
        producer = vulkan_compute.compile_shader(Path("integration") / "presentation-send-producer.frag", [])
        reference = presentation_filter.compile_send_filter(False)
        candidate = presentation_filter.compile_send_filter(True)
        pixel_count = 0
        for (size, mode, fps), presets in grouped.items():
            for frame in (0, 1):
                timing_words = [mode, raster.float_bits(float(size[1])), frame, raster.float_bits(0.0)]
                timing_words.extend([0] * (44 - len(timing_words)))
                timing_words[16] = raster.float_bits(float(size[0]))
                timing_words[17] = raster.float_bits(fps)
                timing_data = struct.pack("<44I", *timing_words)
                timing, device = vulkan_compute.execute_fragments(
                    vertex, timing_producer, copy, timing_data)
                header = struct.unpack("<44I", timing)
                self.assertEqual(raster.float_from_bits(header[0]), 1014.0)
                self.assertEqual(raster.float_from_bits(header[1]), float(mode))
                records = []
                for case in presets:
                    params = case[11]
                    filters = [params[key] for key in ("DISPLAY_CUTOFF_Y", "DISPLAY_STOPBAND_Y",
                                                       "DISPLAY_CUTOFF_BR", "DISPLAY_STOPBAND_BR")]
                    for lane in range(11):
                        records.append((case[0], tuple(raster.float_bits(value)
                                                       for value in (200.0 + lane * 40, 18.0 + lane * 15,
                                                                     *filters))))
                self.assertEqual(len(records) % 11, 0)
                words = list(header) + [word for _, record in records for word in record]
                data = struct.pack(f"<{len(words)}I", *words)
                actual, first_device = vulkan_compute.execute_fragments(
                    vertex, producer, reference, data, rows=len(records) // 11,
                    buffer_words=len(words), source_size=(1024, 1024))
                proposed, second_device = vulkan_compute.execute_fragments(
                    vertex, producer, candidate, data, rows=len(records) // 11,
                    buffer_words=len(words), source_size=(1024, 1024))
                self.assertEqual(device, first_device)
                self.assertEqual(device, second_device)
                actual_pixels = list(struct.iter_unpack("<4I", actual))
                proposed_pixels = list(struct.iter_unpack("<4I", proposed))
                mismatches = [(records[i][0], actual_pixels[i], proposed_pixels[i])
                              for i in range(len(records)) if actual_pixels[i] != proposed_pixels[i]]
                self.assertEqual(mismatches[:5], [], f"send full-filter mismatches: {len(mismatches)}")
                magenta = (raster.float_bits(1.0), 0, raster.float_bits(1.0), raster.float_bits(1.0))
                invalid = [records[i][0] for i, pixel in enumerate(actual_pixels) if pixel == magenta]
                self.assertEqual(invalid[:5], [], f"unexpected send failures: {len(invalid)}")
                self.assertGreater(len(set(actual_pixels)), 2)
                pixel_count += len(records)
        self.assertGreater(pixel_count, 0)

    def test_realized_vga_zero_working_rate_storage_lengths(self):
        """Compare VGA preset zero-working and positive-output frame widths."""
        cases = []
        for preset, mode, source_width, height, output_rate, _, _ in _preset_presentation_cases(vga_only=True):
            for frame_count in (0, 1):
                for field_odd in (0.0, 1.0):
                    field_clocks, nominal = _field_clock_sum(
                        mode, height, frame_count, field_odd)
                    cases.append((preset, mode, raster.float_bits(output_rate),
                                  raster.float_bits(float(height)), frame_count,
                                  raster.float_bits(field_odd), nominal, field_clocks))
        self.assertTrue(cases)
        words = []
        for preset, mode, output_rate, height, frame_count, field_odd, nominal, field_clocks in cases:
            words.extend((mode, 0, output_rate, height, frame_count, field_odd,
                          raster.float_bits(858.0), nominal, field_clocks, 0, 0))
        reference = vulkan_compute.compile_shader(
            Path("integration") / "reference-profile-vga-storage.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"],
        )
        candidate = vulkan_compute.compile_shader(
            Path("integration") / "pseudo64-profile-vga-storage.comp",
            [raster.EXPERIMENT_SHADERCASES / "integration",
             width.generated_width_include(), geometry.generated_geometry_include()],
        )
        raster.require_no_fp64(candidate)
        actual, device = raster.dispatch_words(reference, words, 11)
        proposed, other = raster.dispatch_words(candidate, words, 11)
        self.assertEqual(device, other)
        for index, case in enumerate(cases):
            preset, mode, output_rate, height, frame_count, field_odd, nominal, field_clocks = case
            with self.subTest(preset=preset, mode=mode, height=raster.float_from_bits(height),
                              frame=frame_count, field=raster.float_from_bits(field_odd)):
                expected = []
                for output_path in (False, True):
                    frame_width = width.oracle(width.Case(mode, 0, output_rate, output_path, 0))
                    product = float(Fraction.from_float(frame_width) * field_clocks)
                    length = math.ceil(float(Fraction.from_float(product) / nominal))
                    expected.append(raster.float_bits(float(max(length, 1))))
                self.assertEqual(actual[index * 11 + 9:index * 11 + 11], expected)
                self.assertEqual(proposed[index * 11 + 9:index * 11 + 11], expected)

    def test_bounded_physical_deskew(self):
        """Match separately rounded physical starts and their signed residuals."""
        cases, _ = consumer_precision.deskew_cases(random_count=256)
        results, device = consumer_precision.compare_deskew(cases)
        self.assertIn("Vulkan GPU", device)
        self.assertGreater(len(cases), 500)
        for case, actual, proposed in results:
            expected = raster.double_bits(case.physical)
            offset = consumer_precision.f64(Fraction.from_float(case.physical) - case.stored)
            expected_words = (expected & 0xffffffff, expected >> 32, raster.float_bits(offset))
            with self.subTest(case=case):
                self.assertEqual(actual, expected_words)
                self.assertEqual(proposed, expected_words)

    def test_deskew_below_one_rounding(self):
        """Check sub-unit physical starts at binary32 midpoint neighborhoods."""
        selected = set()
        for clocks, nominal in ((1, 2), (1, 3), (1, 2**24 - 1), (2**23 - 1, 2**23)):
            for physical in (1 / (2**24 - 1), 2**-23, 0.125, 0.25, 0.5, 0.75, 1.0,
                             0.25 + 2**-25, 0.25 + 3 * 2**-25):
                nearest = float(Fraction.from_float(physical) * nominal / clocks)
                for value in (math.nextafter(nearest, -math.inf), nearest, math.nextafter(nearest, math.inf)):
                    if 1.0 <= value <= 2**31:
                        product = consumer_precision.f64(Fraction.from_float(value) * clocks)
                        actual = consumer_precision.f64(Fraction.from_float(product) / nominal)
                        if 0 < actual <= 1:
                            selected.add(consumer_precision.DeskewCase(
                                raster.double_bits(value), clocks, nominal, math.ceil(actual), actual))
        midpoint_cases = []
        for multiplier, delta in ((3, -2**-55), (5, 2**-55)):
            physical = multiplier * 2**-25 + delta
            nominal = 2**24 - 1
            value = float(Fraction.from_float(physical) * nominal)
            actual = consumer_precision.f64(Fraction.from_float(value) / nominal)
            case = consumer_precision.DeskewCase(raster.double_bits(value), 1, nominal, 1, actual)
            selected.add(case)
            midpoint_cases.append(case)
        rng = random.Random(9207)
        for _ in range(1024):
            nominal = rng.randrange(2, 2**24)
            clocks = rng.randrange(1, nominal)
            value = 1.0 + rng.random() * (nominal / clocks - 1.0)
            product = consumer_precision.f64(Fraction.from_float(value) * clocks)
            actual = consumer_precision.f64(Fraction.from_float(product) / nominal)
            if 0 < actual < 1:
                selected.add(consumer_precision.DeskewCase(
                    raster.double_bits(value), clocks, nominal, 1, actual))
        self.assertGreaterEqual(len(selected), 1000)
        results, _ = consumer_precision.compare_deskew(sorted(selected, key=lambda case: (
            case.width_bits, case.clocks, case.nominal)))
        for case, actual, proposed in results:
            bits = raster.double_bits(case.physical)
            residual = consumer_precision.f64(Fraction.from_float(case.physical) - case.stored)
            expected = (bits & 0xffffffff, bits >> 32, raster.float_bits(residual))
            with self.subTest(case=case):
                self.assertEqual(actual, expected)
                self.assertEqual(proposed, expected)
        self.assertLess(midpoint_cases[0].physical, 3 * 2**-25)
        self.assertGreater(midpoint_cases[1].physical, 5 * 2**-25)
        for case in midpoint_cases:
            residual = consumer_precision.f64(Fraction.from_float(case.physical) - 1)
            self.assertEqual(raster.float_bits(residual), 0xbf7ffffe)

    def test_deskew_rejects_unsupported_inputs(self):
        """Reject invalid domains rather than approximating their residuals."""
        one = raster.double_bits(1.0)
        cases = [(one, 1, 0, 0), (one, 1, 2, 0), (one, 1, 1, 0),
                 (one, 0, 1, 1), (one, 2**24, 1, 0), (one, 1, 2**24, 0),
                 (raster.double_bits(0.5), 1, 1, 1),
                 (raster.double_bits(float("inf")), 1, 1, 1)]
        words = [word for bits, clocks, nominal, stored in cases
                 for word in (bits & 0xffffffff, bits >> 32, clocks, nominal, stored, 0, 0, 0)]
        candidate = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-consumer-deskew.comp",
            [width.generated_width_include(), geometry.generated_geometry_include()],
        )
        raster.require_no_fp64(candidate)
        results, _ = raster.dispatch_words(candidate, words, 8)
        for index, case in enumerate(cases):
            with self.subTest(case=case):
                self.assertEqual(results[index * 8 + 5:index * 8 + 8], [0xffffffff] * 3)

    def test_profile_geometry_drives_physical_deskew(self):
        """Feed GPU-produced widths and raster descriptors directly to deskew."""
        selected, _ = geometry.cases()
        cases = {}
        for case in selected:
            key = (case.mode, case.rate, case.height, case.frame, case.field_odd, case.line)
            cases.setdefault(key, case)
        words = [word for mode, rate, height, frame, field, line in cases
                 for word in (mode, rate, raster.float_bits(height), frame, raster.float_bits(field),
                              line, 0xdeadbeef, 0xdeadbeef, 0xdeadbeef)]
        reference = vulkan_compute.compile_shader(
            Path("integration") / "reference-profile-deskew.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"],
        )
        candidate = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-profile-deskew.comp",
            [width.generated_width_include(), geometry.generated_geometry_include()],
        )
        raster.require_no_fp64(candidate)
        actual, device = raster.dispatch_words(reference, words, 9)
        proposed, other = raster.dispatch_words(candidate, words, 9)
        self.assertEqual(device, other)
        supported = unsupported = 0
        for index, (key, case) in enumerate(cases.items()):
            mode, rate, _, _, _, line = key
            nominal = int(raster.float_from_bits(width.profiles()[mode][1]))
            clocks = line * nominal if mode == 0 else case.clocks[0]
            working = width.oracle(width.Case(mode, rate, 0, False, 0))
            output_width = max(1.0, working * 0.5)
            product = consumer_precision.f64(Fraction.from_float(output_width) * clocks)
            physical = consumer_precision.f64(Fraction.from_float(product) / nominal)
            stored = math.ceil(physical)
            offset = consumer_precision.f64(Fraction.from_float(physical) - stored)
            expected = [clocks, stored, raster.float_bits(offset)]
            with self.subTest(case=key):
                self.assertEqual(actual[index * 9 + 6:index * 9 + 9], expected)
                if stored >= 2**24:
                    unsupported += 1
                    self.assertEqual(proposed[index * 9 + 6:index * 9 + 9], [0xffffffff] * 3)
                else:
                    supported += 1
                    self.assertEqual(proposed[index * 9 + 6:index * 9 + 9], expected)
        self.assertGreater(supported, 1000)
        self.assertEqual(supported + unsupported, len(cases))

    def test_profile_deskew_rejects_unsupported_inputs(self):
        """Do not return valid-looking offsets for invalid profile inputs."""
        valid = [1, raster.float_bits(32), raster.float_bits(240), 0, raster.float_bits(0), 0]
        cases = []
        for index, value in ((0, 0xffffffff), (1, 1), (1, 0x80000001),
                             (1, raster.float_bits(1e12)), (2, 0),
                             (4, 0x7fc00000), (5, 2**24)):
            case = valid.copy()
            case[index] = value
            cases.append(case)
        words = [word for case in cases for word in (*case, 0, 0, 0)]
        candidate = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-profile-deskew.comp",
            [width.generated_width_include(), geometry.generated_geometry_include()],
        )
        raster.require_no_fp64(candidate)
        results, _ = raster.dispatch_words(candidate, words, 9)
        for index, case in enumerate(cases):
            with self.subTest(case=case):
                self.assertEqual(results[index * 9 + 6:index * 9 + 9], [0xffffffff] * 3)

    def test_profile_clamp_windows(self):
        """Compare profile-derived clamp windows with independently rounded arithmetic."""
        selected, _ = geometry.cases()
        cases = {}
        for case in selected:
            key = (case.mode, case.rate, case.height, case.frame, case.field_odd, case.line)
            cases.setdefault(key, case)
        records = []
        for case in cases.values():
            nominal = raster.float_from_bits(width.profiles()[case.mode][1])
            windows = ((0.0, 1.0), (2**-20, 2**-20), (0.09375, 0.09375),
                       (3.25, 79.5), (95.5, 85.25),
                       (0.0, nominal + 100.5), (nominal / 7.0, nominal / 3.0))
            for first, end in windows:
                first = raster.float_from_bits(raster.float_bits(first))
                end = raster.float_from_bits(raster.float_bits(end))
                records.append((case, first, end))
        words = [word for case, first, end in records
                 for word in (case.mode, case.rate, raster.float_bits(case.height), case.frame,
                              raster.float_bits(case.field_odd), case.line, raster.float_bits(first),
                              raster.float_bits(end), 0xdeadbeef, 0xdeadbeef, 0xdeadbeef)]
        reference = vulkan_compute.compile_shader(
            Path("integration") / "reference-profile-clamp.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"],
        )
        candidate = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-profile-clamp.comp",
            [width.generated_width_include(), geometry.generated_geometry_include()],
        )
        raster.require_no_fp64(candidate)
        actual, device = raster.dispatch_words(reference, words, 11)
        proposed, other = raster.dispatch_words(candidate, words, 11)
        self.assertEqual(device, other)
        for index, (case, first, end) in enumerate(records):
            nominal = int(raster.float_from_bits(width.profiles()[case.mode][1]))
            clocks = case.line * nominal if case.mode == 0 else case.clocks[0]
            start_product = consumer_precision.f64(Fraction.from_float(case.width) * clocks)
            start = consumer_precision.f64(Fraction.from_float(start_product) / nominal)
            bounds = []
            for endpoint in (first, end):
                product = consumer_precision.f64(Fraction.from_float(case.width) * Fraction.from_float(endpoint))
                offset = consumer_precision.f64(Fraction.from_float(product) / nominal)
                bounds.append(math.ceil(consumer_precision.f64(Fraction.from_float(start)
                                                               + Fraction.from_float(offset))))
            low = max(case.bounds[0], bounds[0])
            high = min(case.bounds[1], bounds[1])
            expected = [raster.float_bits(low), raster.float_bits(high), int(high > low)]
            with self.subTest(case=case.label, line=case.line, first=first, end=end):
                if case.mode == 0 and case.rate == raster.float_bits(32) and case.line == 1 \
                        and first == end == 0.09375:
                    combined_product = consumer_precision.f64(
                        (Fraction(clocks) + Fraction.from_float(first)) * Fraction.from_float(case.width))
                    combined = math.ceil(consumer_precision.f64(Fraction.from_float(combined_product) / nominal))
                    self.assertEqual((low, combined), (2035, 2034))
                self.assertEqual(actual[index * 11 + 8:index * 11 + 11], expected)
                self.assertEqual(proposed[index * 11 + 8:index * 11 + 11], expected)

    def test_profile_clamp_rejects_unsupported_inputs(self):
        """Reject invalid endpoints, geometry, rates, and out-of-range boundaries."""
        valid = [1, raster.float_bits(32), raster.float_bits(240), 0, 0, 1,
                 raster.float_bits(3.25), raster.float_bits(79.5)]
        cases = []
        for index, value in ((0, 0xffffffff), (1, 1), (1, 0x7f800000),
                             (2, 0), (4, 0x7fc00000), (5, 2**24),
                             (6, raster.float_bits(-1)), (6, 1),
                             (6, raster.float_bits(2**-21)), (6, 0x7fc00000),
                             (7, raster.float_bits(2**24)), (7, 0x7f800000),
                             (7, raster.float_bits(16777215))):
            case = valid.copy()
            case[index] = value
            cases.append(case)
        words = [word for case in cases for word in (*case, 0, 0, 0)]
        candidate = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-profile-clamp.comp",
            [width.generated_width_include(), geometry.generated_geometry_include()],
        )
        raster.require_no_fp64(candidate)
        actual, _ = raster.dispatch_words(candidate, words, 11)
        for index, case in enumerate(cases):
            with self.subTest(case=case):
                self.assertEqual(actual[index * 11 + 8:index * 11 + 11], [0xffffffff] * 3)

    def test_profile_clamp_window_generation_and_validity(self):
        """Compare generated current/previous clamp windows and the production validity decision."""
        selected, _ = geometry.cases()
        cases = {}
        for case in selected:
            key = (case.mode, case.rate, case.height, case.frame, case.field_odd, case.line)
            cases.setdefault(key, case)
        records = []
        for case in cases.values():
            nominal = raster.float_from_bits(width.profiles()[case.mode][1])
            for tracks, sync_measurement in ((0.0, 0), (1.0, 0), (0.0, 1), (1.0, 1)):
                for data_length in (16777215.0, float(max(1, case.bounds[0] + 1))):
                    records.append((
                        case, tracks, sync_measurement, raster.float_bits(data_length),
                        raster.float_bits(nominal * 0.2), raster.float_bits(5.0),
                        raster.float_bits(220.0), raster.float_bits(nominal * 0.07),
                        raster.float_bits(nominal * 0.45), raster.float_bits(nominal * 0.2),
                        raster.float_bits(nominal * 0.005), 3, int(nominal) % 3,
                    ))
        words = []
        for (case, tracks, measurement, data_length, active_left, top, active_height, sync,
             porch, maximum, guard, factor, phase) in records:
            words.extend((case.mode, case.rate, raster.float_bits(case.height), case.frame,
                          raster.float_bits(case.field_odd), case.line, data_length, active_left,
                          raster.float_bits(tracks), top, active_height, sync, porch, maximum, guard,
                          factor, phase, measurement, *([0xdeadbeef] * 9)))
        reference = vulkan_compute.compile_shader(
            Path("integration") / "reference-profile-clamp-reference.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"],
        )
        candidate = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-profile-clamp-reference.comp",
            [width.generated_width_include(), geometry.generated_geometry_include()],
        )
        raster.require_no_fp64(candidate)
        actual, device = raster.dispatch_words(reference, words, 27)
        proposed, other = raster.dispatch_words(candidate, words, 27)
        self.assertEqual(device, other)
        matched_valid = rejected = 0
        for index, record in enumerate(records):
            expected = actual[index * 27 + 18:index * 27 + 27]
            got = proposed[index * 27 + 18:index * 27 + 27]
            with self.subTest(case=(record[0].label, record[0].line, record[1:3])):
                self.assertEqual(got, expected)
            if expected[-1]:
                matched_valid += 1
            else:
                rejected += 1
        self.assertGreater(matched_valid, 1000)
        self.assertGreater(rejected, 0)

    def test_clamp_sample_selection_and_texture_reads(self):
        """Compare actual production and candidate taps on a generated RGBA32F source image."""
        vertex = vulkan_compute.compile_shader(Path("integration") / "timing-texture.vert", [])
        producer = vulkan_compute.compile_shader(Path("integration") / "clamp-texture-producer.frag", [])
        reference = vulkan_compute.compile_shader(
            Path("integration") / "reference-clamp-texture.frag",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"],
        )
        candidate = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-clamp-texture.frag",
            [raster.ROOT / "shaders" / "include", width.generated_width_include(),
             geometry.generated_geometry_include()],
        )
        raster.require_no_fp64(candidate)
        words = []
        for sample in range(11):
            values = (float(sample + 1) / 16.0, float(sample * sample) / 64.0,
                      float(10 - sample) / 8.0, 1.0)
            words.extend(raster.float_bits(value) for value in values)
        counts = (1.0, 2.0, 3.0, 4.0, 8.0)
        for case in range(11):
            words.extend((case * 137, raster.float_bits(float(4 + case % 4)),
                          raster.float_bits(counts[case % len(counts)]), case % 5))
        data = struct.pack("<88I", *words)
        actual, _ = vulkan_compute.execute_fragments(
            vertex, producer, reference, data, buffer_words=88)
        proposed, _ = vulkan_compute.execute_fragments(
            vertex, producer, candidate, data, buffer_words=88)
        self.assertEqual(len(actual), 11 * 4 * 4)
        self.assertEqual(proposed, actual)

    def test_profile_display_nearest_sampling(self):
        """Compare profile-derived production display selection and real texture reads."""
        vertex = vulkan_compute.compile_shader(Path("integration") / "timing-texture.vert", [])
        producer = vulkan_compute.compile_shader(Path("integration") / "clamp-texture-producer.frag", [])
        reference = vulkan_compute.compile_shader(
            Path("integration") / "reference-display-sampling.frag",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"],
        )
        candidate = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-display-sampling.frag",
            [raster.ROOT / "shaders" / "include", width.generated_width_include(),
             geometry.generated_geometry_include()],
        )
        raster.require_no_fp64(candidate)
        modes = (0, 1, 5, 6, 11, 19, 22, 23, 3, 13, 20)
        rates = (13.5, 54.0, 32.0, 13.5, 54.0, 13.5, 32.0, 54.0, 32.0, 54.0, 13.5)
        words = []
        for sample in range(11):
            values = (float(sample + 1) / 16.0, float(sample * sample) / 64.0,
                      float(10 - sample) / 8.0, 1.0)
            words.extend(raster.float_bits(value) for value in values)
        for output_x, (mode, rate) in enumerate(zip(modes, rates)):
            words.extend((mode, raster.float_bits(rate), output_x, 0xdeadbeef))
        data = struct.pack("<88I", *words)
        actual, _ = vulkan_compute.execute_fragments(
            vertex, producer, reference, data, buffer_words=88)
        proposed, _ = vulkan_compute.execute_fragments(
            vertex, producer, candidate, data, buffer_words=88)
        self.assertEqual(proposed, actual)
        sampled_indices = struct.unpack("<44f", actual)[3::4]
        self.assertEqual(sampled_indices[0], 0.0)
        self.assertGreaterEqual(len(set(sampled_indices)), 6)


if __name__ == "__main__":
    unittest.main()
