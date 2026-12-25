"""Vulkan checks of production resampling and precomputation arithmetic."""

from fractions import Fraction
from bisect import bisect_right
from dataclasses import replace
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
from experiments.harness import pseudo64_consumer_compilation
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
        pairs = Fraction(line_count // 2)
        clocks = pairs * (odd_clock + even_clock) + (Fraction(line_count) - 2 * pairs) * odd_clock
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


def _clamp_nonuniform_subminimum(case, adjusted_width):
    """Identify exploratory widths outside the working nonuniform raster domain."""
    nonuniform = case.exceptions != 0 or case.pattern[0] != case.pattern[2] \
        or case.pattern[1] != case.pattern[2]
    return case.rate != raster.float_bits(0.0) and nonuniform and adjusted_width < 512.0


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


def _profile_presentation_oracle(mode, height, frame, field, texture_size, rate, profiles, vga=False,
                                 output_width=None):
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
    if output_width is None:
        output_width = width.oracle(width.Case(mode, raster.float_bits(rate if vga else 0.0),
                                              raster.float_bits(0.0 if vga else rate), not vga, 0))
    product = float(Fraction(max(clocks)) * Fraction.from_float(output_width))
    required = math.ceil(float(Fraction.from_float(product) / nominal))
    return int(texture_size[1] >= lines and texture_size[0] >= required)


def _preset_profile_fields():
    """Resolve distinct shipped mode, source-height and field-parity inputs."""
    fields = {}
    for case in _all_preset_presentation_cases():
        for frame in (0, 1):
            for field in (0.0, 1.0):
                fields.setdefault((case[8], case[3][1], frame, field), case[0])
    return fields


def _preset_frame_caller_cases():
    """Resolve actual frame-state callers and their input/output texture sizes."""
    kinds = {
        "noise-trace": 0, "noise-txrx-pixel": 0, "legacy-noise-txrx-pixel": 0,
        "legacy-noise-txrx-dsp": 1, "noise-txrx-iq": 2,
        "sys-cv-rf-iq": 3, "sys-iq-filter": 4, "display-iq-filter": 4,
        "display-cv-rf-iq": 5, "send-timing": 6, "legacy-sys-ybr-yc3-pixel": 6,
        "sys-yc": 7, "sys-ybr-yc": 7,
    }
    presets = {}
    cases = {}
    root = raster.ROOT / "presetdata"
    for selection in _all_preset_presentation_cases():
        name, _, _, size, _, _, _, _, mode = selection[:9]
        if name not in presets:
            preset = json.loads((root / "input" / name).read_text(encoding="utf-8"))
            callers = []
            source = None
            for pipeline_name in preset["pipelines"]:
                if pipeline_name.startswith("disp/"):
                    break
                pipeline = json.loads((root / "pipelines" / pipeline_name).read_text(encoding="utf-8"))
                for alias, shader in pipeline["shaders"].items():
                    options = pipeline.get("options", {}).get(alias, {})
                    output = source
                    if options.get("scale_type") == ["absolute", "absolute"]:
                        output = tuple(int(value) for value in options["scale"])
                    elif "scale_type" in options or "scale" in options:
                        raise ValueError(f"{name}: unsupported scale for {pipeline_name}:{alias}")
                    if shader in kinds:
                        kind = kinds[shader]
                        if kind < 6 and (source is None or output is None):
                            raise ValueError(f"{name}: unknown caller texture for {shader}")
                        callers.append((shader, kind, source or (0, 0), output or (0, 0)))
                    source = output
            presets[name] = callers
        for shader, kind, source, output in presets[name]:
            for frame in (0, 1, 7, 2**32 - 1):
                for field in (0.0, 1.0):
                    options = (1, 11, 21) if kind <= 2 else (11,)
                    for count in options:
                        offsets = ((-180.0, -90.0, 0.0, 90.0, 180.0)
                                   if kind >= 6 or (kind == 0 and count == 11) else (0.0,))
                        for offset in offsets:
                            record = (kind, mode, raster.float_bits(float(size[0])),
                                      raster.float_bits(float(size[1])), frame, raster.float_bits(field),
                                      *(raster.float_bits(float(value)) for value in (*source, *output)),
                                      count, raster.float_bits(offset))
                            cases.setdefault(record, (name, shader))
    return cases


def _vga_rate_parameters():
    """Read the VGA menu's minimum, maximum, and step as exact fractions."""
    menu = (raster.ROOT / "shaders" / "menus" / "parameters" / "zzz-vga-dsp.inc").read_text(
        encoding="utf-8")
    parameter = re.search(
        r'^#pragma parameter VGA_OUTPUT_FS "[^"]*" \S+ (\S+) (\S+) (\S+)', menu, re.MULTILINE)
    if parameter is None:
        raise ValueError("Cannot determine the VGA sample-rate range")
    minimum, maximum, step = (Fraction(value) for value in parameter.groups())
    if minimum != 0 or step <= 0 or maximum < minimum or ((maximum - minimum) / step).denominator != 1:
        raise ValueError("Unsupported VGA sample-rate range")
    return minimum, maximum, step


def _vga_boundary_rates(case, modes):
    """Find the fit transition among the preset's legal 0.1 MHz UI steps."""
    minimum, maximum, step = _vga_rate_parameters()
    ticks = int((maximum - minimum) / step)

    def fits(tick):
        """Check fit at one menu step."""
        return _profile_presentation_oracle(
            case[8], case[3][1], 0, 0.0, case[10], float(minimum + tick * step), modes, True)
    if fits(ticks):
        return ()
    low, high = 1, ticks
    while low < high:
        middle = (low + high) // 2
        if fits(middle):
            low = middle + 1
        else:
            high = middle
    return tuple(float(minimum + tick * step) for tick in (low - 1, low, low + 1) if 1 <= tick <= ticks)


@unittest.skipUnless(os.environ.get("SCANLINE_VULKAN_TESTS") == "1", "GPU test not requested")
class VulkanConsumerPrecisionTests(unittest.TestCase):
    """Compare production expressions and functions with independent rounding."""

    def test_beam_full_mip_count(self):
        """Count complete mip chains for square and non-square texture sizes."""
        sizes = [(1, 1), (1, 2), (3, 5), (1024, 626), (2048, 512),
                 (4095, 4096), (4097, 7), (16384, 1)]
        words = [word for x, y in sizes for word in (x, y, 0)]
        shader = vulkan_compute.compile_shader(
            Path("integration") / "beam-mip-count.comp", [raster.ROOT / "shaders" / "include"])
        actual, _ = raster.dispatch_words(shader, words, 3)
        for index, size in enumerate(sizes):
            self.assertEqual(actual[index * 3 + 2], max(size).bit_length(), size)

    def test_profile_integer_lookups(self):
        """Compare generated carrier ticks and tagged ratios with FP64 and JSON."""
        data = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(
            encoding="utf-8"))
        modes = [mode for profile in data["profiles"] for mode in profile["modes"]]
        expected = [(357954500000, 2, -1, 1)]
        for mode in modes:
            ticks = Fraction(str(mode.get("subcarrier_hz", 0))) * 100000
            self.assertEqual(ticks.denominator, 1)
            self.assertLess(ticks.numerator, 2**53)
            if "pixel_clock_hz" in mode:
                ratio = (0, 0, mode["pixel_clock_hz"])
            else:
                value = Fraction(*mode["pixel_clock_multiplier"])
                ratio = (1, value.numerator, value.denominator)
            self.assertTrue(all(0 <= value < 2**32 for value in ratio[1:]))
            expected.append((ticks.numerator, *ratio))
        invalid_modes = (len(modes) + 1, 0x7fffffff, 0x80000000, 0xffffffff)
        words = [word for mode in (*range(len(expected)), *invalid_modes)
                 for word in (mode, *([0] * 9))]
        reference = vulkan_compute.compile_shader(
            Path("integration") / "reference-profile-integers.comp",
            [vulkan_compute.generate_timing_include()])
        candidate = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-profile-integers.comp",
            [field_phase.generated_profile_include()])
        raster.require_no_fp64(candidate)
        actual, device = raster.dispatch_words(reference, words, 10)
        proposed, other = raster.dispatch_words(candidate, words, 10)
        self.assertEqual(device, other)
        for index in range(len(expected) + len(invalid_modes)):
            base = index * 10
            reference_values = [struct.unpack("<d", struct.pack(
                "<Q", actual[base + offset] | (actual[base + offset + 1] << 32)))[0]
                for offset in (1, 3, 5)]
            with self.subTest(mode=words[base]):
                if index >= len(expected):
                    self.assertTrue(all(math.isnan(value) for value in reference_values))
                    self.assertEqual(proposed[base + 1], 0)
                    continue
                ticks, tag, first, second = expected[index]
                self.assertEqual(reference_values, [float(ticks), float(first), float(second)])
                self.assertEqual(proposed[base + 1], 1)
                self.assertEqual(proposed[base + 2] | (proposed[base + 3] << 32), ticks)
                self.assertEqual(proposed[base + 4], tag)
                self.assertEqual(proposed[base + 5], 0 if tag == 2 else first)
                self.assertEqual(proposed[base + 6], second)

    def test_field_clock_lookup_fp32(self):
        """Check direct FP32 demotion of all generated field-clock components."""
        data = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(
            encoding="utf-8"))
        modes = [mode for profile in data["profiles"] for mode in profile["modes"]]
        expected = [[-1] * 8]
        for mode in modes:
            fractions = []
            for scan in ("progressive", "interlaced"):
                fields = mode["field_clocks"].get(scan, mode["field_clocks"]["progressive"])
                for parity in ("even", "odd"):
                    value = fields[parity]
                    fractions.append(Fraction(*value) if isinstance(value, list) else Fraction(value))
            values = [value.numerator for value in fractions] + [
                value.denominator for value in fractions]
            self.assertTrue(all(0 < value <= 2**24 for value in values),
                            f"field clocks outside FP32 exact-integer domain: {mode['name']}")
            expected.append(values)
        invalid_modes = (len(modes) + 1, 0x7fffffff, 0x80000000, 0xffffffff)
        words = [word for mode in (*range(len(expected)), *invalid_modes)
                 for word in (mode, *([0] * 16))]
        reference = vulkan_compute.compile_shader(
            Path("integration") / "reference-field-clock-values.comp",
            [vulkan_compute.generate_timing_include()])
        candidate = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-field-clock-values.comp",
            [pseudo64_consumer_compilation.generated_field_clock_fp32_include()])
        raster.require_no_fp64(candidate)
        actual, device = raster.dispatch_words(reference, words, 17)
        proposed, other = raster.dispatch_words(candidate, words, 17)
        self.assertEqual(device, other)
        for index in range(len(expected) + len(invalid_modes)):
            for component in range(8):
                offset = index * 17
                reference_bits = actual[offset + 1 + 2 * component] | (
                    actual[offset + 2 + 2 * component] << 32)
                result = struct.unpack("<d", struct.pack("<Q", reference_bits))[0]
                candidate_bits = proposed[offset + 1 + component]
                with self.subTest(mode=words[offset], component=component):
                    if words[offset] in (0, 24) or index >= len(expected):
                        continue
                    if index < len(expected):
                        value = expected[index][component]
                        self.assertEqual(reference_bits, raster.double_bits(float(value)))
                        self.assertEqual(candidate_bits, raster.float_bits(float(value)))
                    else:
                        self.assertTrue(math.isnan(result))
                        self.assertTrue(math.isnan(raster.float_from_bits(candidate_bits)))

    def test_profile_sampling_and_precomputation(self):
        """Check floor, fraction, nearest sample and sync offset."""
        cases = consumer_precision.cases()
        results, device = consumer_precision.compare(cases)
        self.assertIn("Vulkan GPU", device)
        self.assertEqual(len(results), len(cases))
        for case, actual, _, expected in results:
            with self.subTest(case=case):
                self.assertEqual(actual, expected)

    def test_profile_exceptional_field_storage_length(self):
        """Compare generated exceptional-field storage lengths with the limb candidate."""
        cases = []
        for mode in range(1, len(width.profiles())):
            profile_modes = [
                mode_data for profile in json.loads(
                    (raster.ROOT / "presetdata" / "timing-profiles.json").read_text(encoding="utf-8")
                )["profiles"] for mode_data in profile["modes"]
            ]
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
        contract_candidate = vulkan_compute.compile_shader(
            Path("integration") / "pseudo64-contract-storage.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"],
        )
        actual, device = raster.dispatch_words(reference, words, 9)
        proposed, other = raster.dispatch_words(candidate, words, 9)
        contract_values, contract_device = raster.dispatch_words(contract_candidate, words, 9)
        self.assertEqual(device, other)
        self.assertEqual(device, contract_device)
        for index, case in enumerate(cases):
            mode, rate, height, frame_count, field_odd, legacy, nominal, field_clocks = case
            with self.subTest(mode=mode, height=raster.float_from_bits(height),
                              frame=frame_count, field=raster.float_from_bits(field_odd), rate=hex(rate)):
                candidate_value = raster.float_from_bits(proposed[index * 9 + 8])
                reference_value = raster.float_from_bits(actual[index * 9 + 8])
                contract_value = raster.float_from_bits(contract_values[index * 9 + 8])
                self.assertEqual(
                    proposed[index * 9 + 8], actual[index * 9 + 8],
                    f"mode={mode} field_clocks={field_clocks} nominal={nominal} "
                    f"candidate={candidate_value} reference={reference_value}")
                self.assertEqual(
                    contract_values[index * 9 + 8], actual[index * 9 + 8],
                    f"mode={mode} field_clocks={field_clocks} nominal={nominal} "
                    f"contract={contract_value} reference={reference_value}")

    def test_real_preset_profile_storage_length(self):
        """Audit profile allocation using the authoritative adjusted width."""
        cases = {}
        for case in _all_preset_presentation_cases():
            rates = (0.0, case[9], 50.0, 100.0, 200.0, 250.0) \
                if case[1] == "disp/crt-rgb-vga.json" else (0.0, 16.0, 32.0)
            for rate in rates:
                for frame in (0, 1):
                    for field in (0.0, 1.0):
                        record = (case[8], raster.float_bits(rate), raster.float_bits(float(case[3][1])),
                                  frame, raster.float_bits(field))
                        cases.setdefault(record, case[0])
        self.assertTrue(cases)
        reference_words = [word for record in cases for word in (*record, 0, 0, 0, 0)]
        reference = vulkan_compute.compile_shader(
            Path("integration") / "reference-profile-storage.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"],
        )
        production = vulkan_compute.compile_shader(
            Path("integration") / "pseudo64-contract-storage.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"],
        )
        width_cases = sorted({(record[0], record[1]) for record in cases})
        width_shader = vulkan_compute.compile_shader(
            Path("integration") / "adjusted-width.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"],
        )
        width_words = [word for mode, rate in width_cases for word in (mode, rate, 0, 0)]
        width_results, _ = raster.dispatch_words(width_shader, width_words, 4)
        adjusted = {case: raster.float_from_bits(width_results[index * 4 + 2])
                    for index, case in enumerate(width_cases)}
        actual, device = raster.dispatch_words(reference, reference_words, 9)
        proposed, other = raster.dispatch_words(production, reference_words, 9)
        self.assertEqual(device, other)
        clock_sums = {}
        audit_words = []
        expected_values = []
        for index, (record, preset) in enumerate(cases.items()):
            mode, rate, height_bits, frame, field_bits = record
            height = raster.float_from_bits(height_bits)
            field = raster.float_from_bits(field_bits)
            key = (mode, height, frame, field)
            if key not in clock_sums:
                clock_sums[key] = _field_clock_sum(*key)
            clocks, nominal = clock_sums[key]
            actual_width = adjusted[(mode, rate)]
            product = float(Fraction(clocks) * Fraction.from_float(actual_width))
            length = max(math.ceil(float(Fraction.from_float(product) / nominal)), 1)
            expected = raster.float_bits(length)
            reference_result = actual[index * 9 + 8]
            self.assertEqual(reference_result, expected,
                             f"reference mismatch: {preset}, {record}")
            self.assertEqual(proposed[index * 9 + 8], expected, f"production mismatch: {preset}, {record}")
            audit_words.extend((raster.float_bits(actual_width), raster.float_bits(clocks),
                                raster.float_bits(nominal), 0, 0, 0))
            expected_values.append(expected)
        audit = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "adjusted-storage-audit.comp", [])
        raster.require_no_fp64(audit)
        controls, other = raster.dispatch_words(audit, audit_words, 6)
        self.assertEqual(device, other)
        mismatches = []
        split_count = 0
        for index, (record, expected) in enumerate(zip(cases, expected_values)):
            direct = controls[index * 6 + 3]
            split = controls[index * 6 + 4]
            if direct != expected:
                mismatches.append(record)
            if split != 0xffffffff:
                split_count += 1
                self.assertEqual(split, expected, f"split storage: {record}")
        self.assertGreater(split_count, 0)
        self.assertFalse([record for record in mismatches
                          if raster.float_from_bits(record[1]) in (16.0, 32.0)])
        selected_vga_fields = {
            (case[8], raster.float_bits(float(case[3][1])))
            for case in _all_preset_presentation_cases()
            if case[1] == "disp/crt-rgb-vga.json" and case[7] == case[11]["TIMING_MODE"]
        }
        self.assertTrue(any(raster.float_from_bits(record[1]) == 200.0
                            and (record[0], record[2]) in selected_vga_fields
                            for record in mismatches))

    def test_vga_storage_ui_domain_and_bounds(self):
        """Check all shipped VGA UI rates and allocation boundaries on the GPU."""
        fields = {
            (case[8], case[3][1], frame, field)
            for case in _all_preset_presentation_cases()
            if case[1] == "disp/crt-rgb-vga.json" and case[7] == case[11]["TIMING_MODE"]
            for frame in (0, 1) for field in (0.0, 1.0)
        }
        self.assertTrue(fields)
        clocks = {field: _field_clock_sum(*field) for field in fields}
        records = [
            (mode, raster.float_bits(step / 10.0), raster.float_bits(float(height)),
             frame, raster.float_bits(field), 0)
            for mode, height, frame, field in sorted(fields)
            for step in range(2501)
        ]
        shader = vulkan_compute.compile_shader(
            Path("integration") / "storage-domain.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"],
        )
        raster.require_no_fp64(shader)
        self.assertTrue(any(Fraction(*clocks[field]).denominator == 2 for field in fields))
        fits = set()
        counterexample = None
        for start in range(0, len(records), 16384):
            batch = records[start:start + 16384]
            words = [value for record in batch for value in (*record, 0, 0, 0, 0, 0)]
            actual, device = raster.dispatch_words(shader, words, 11)
            self.assertIn("Vulkan GPU", device)
            for index, record in enumerate(batch):
                mode, rate, height_bits, frame, field_bits, _ = record
                key = (mode, raster.float_from_bits(height_bits), frame, raster.float_from_bits(field_bits))
                field_clocks, nominal = clocks[key]
                base = index * 11
                actual_width = raster.float_from_bits(actual[base + 6])
                if (mode, raster.float_from_bits(rate), key[1], frame, key[3]) == (11, 6.5, 192, 0, 0.0):
                    counterexample = (raster.float_bits(414.01910400390625), raster.float_bits(field_clocks),
                                      raster.float_bits(nominal), 0, 0, 0)
                product = float(Fraction(field_clocks) * Fraction.from_float(actual_width))
                expected = math.ceil(float(Fraction.from_float(product) / nominal))
                self.assertEqual(actual[base + 7], raster.float_bits(expected), f"storage: {record}")
                packed = 2 ** math.ceil(math.log2(math.sqrt(max(expected, 1))))
                self.assertEqual(actual[base + 8], raster.float_bits(packed), f"packed: {record}")
                expected_fits = tuple(int(packed <= side and math.ceil(expected / packed) <= side)
                                      for side in (2048, 4096))
                self.assertEqual(tuple(actual[base + 9:base + 11]), expected_fits, f"fit: {record}")
                fits.add(expected_fits)
        self.assertIn((0, 1), fits)
        self.assertIn((1, 1), fits)
        self.assertIsNotNone(counterexample)
        control = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "adjusted-storage-audit.comp", [])
        direct, _ = raster.dispatch_words(control, counterexample, 6)
        self.assertEqual(raster.float_from_bits(direct[3]), 108473.0)
        self.assertEqual(raster.float_from_bits(direct[4]), 108474.0)

        invalid = [
            (-1, 1000.0, 240.0), (0, 1000.0, 240.0),
            (5, 1000.0, math.nan), (5, 1000.0, 240.0),
            (23, float(2**24), 240.0), (23, math.inf, 240.0),
        ]
        words = [word for mode, value, height in invalid
                 for word in (mode & 0xffffffff, raster.float_bits(value), raster.float_bits(height),
                              0, 0, 1, 0, 0, 0, 0, 0)]
        actual, _ = raster.dispatch_words(shader, words, 11)
        for index, record in enumerate(invalid):
            self.assertTrue(math.isnan(raster.float_from_bits(actual[index * 11 + 7])), str(record))

    def test_timing_send_storage_transport(self):
        """Check the real timing producer's storage record against the JSON oracle."""
        include = [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"]
        vertex = vulkan_compute.compile_shader(Path("integration") / "timing-texture.vert", include)
        producer = timing_texture.compile_producer()
        reader = timing_texture.compile_reader()
        for mode, height in ((1, 240), (2, 448), (5, 240), (5, 480), (7, 480), (14, 448)):
            for frame in (0, 1):
                words = [mode, raster.float_bits(float(height)), frame, 0, 0, 0, 0, 0, 0, 0, 0, 0, 6]
                words.extend([0] * (44 - len(words)))
                output, _ = vulkan_compute.execute_fragments(
                    vertex, producer, reader, struct.pack("<44I", *words))
                texels = tuple(struct.iter_unpack("<4f", output))
                field_clocks, nominal = _field_clock_sum(mode, height, frame, 0.0)
                working_width = texels[8][0]
                product = float(Fraction(field_clocks) * Fraction.from_float(working_width))
                expected = math.ceil(float(Fraction.from_float(product) / nominal))
                packed = 2 ** math.ceil(math.log2(math.sqrt(max(expected, 1))))
                self.assertEqual(texels[9][:2], (float(expected), float(packed),),
                                 f"send storage: {mode}, {height}, {frame}")

    def test_preset_noise_rf_yc_frame_states(self):
        """Compare shipped noise, RF and Sys-YC state against bounded methods and JSON."""
        cases = _preset_frame_caller_cases()
        self.assertEqual({record[0] for record in cases}, set(range(8)))
        words = [value for record in cases for value in (*record, *([0] * 10))]
        includes = [
            raster.EXPERIMENT_SHADERCASES / "integration",
            raster.ROOT / "tests" / "experiments" / "shadercases" / "unit",
            width.generated_width_include(), geometry.generated_geometry_include(),
            field_phase.generated_profile_include(), pseudo64_consumer_compilation.generated_frame_caller_fp32_include(),
            vulkan_compute.generate_timing_include(),
            raster.ROOT / "shaders" / "include",
        ]
        reference = vulkan_compute.compile_shader(Path("integration") / "reference-frame-callers.comp", includes)
        candidate = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-frame-callers.comp", includes)
        raster.require_no_fp64(candidate)
        actual, device = raster.dispatch_words(reference, words, 22)
        proposed, other = raster.dispatch_words(candidate, words, 22)
        self.assertEqual(device, other)
        modes = [mode for profile in json.loads(
            (raster.ROOT / "presetdata" / "timing-profiles.json").read_text(
                encoding="utf-8"))["profiles"] for mode in profile["modes"]]
        clock_sums = {}
        failures = []
        maximum_phase_error = 0.0
        for index, (record, label) in enumerate(cases.items()):
            kind, mode, _, height_bits, frame, field_bits, *rest = record
            height, field = raster.float_from_bits(height_bits), raster.float_from_bits(field_bits)
            source = tuple(raster.float_from_bits(value) for value in rest[:2])
            output = tuple(raster.float_from_bits(value) for value in rest[2:4])
            count, offset_bits = rest[4:]
            expected_width = width.oracle(width.Case(mode, raster.float_bits(0.0 if kind in (0, 6) else 32.0),
                                                     0, False, 0))
            if kind not in (0, 6):
                expected_width = raster.float_from_bits(raster.float_bits(expected_width))
            key = (mode, height, frame, field)
            if key not in clock_sums:
                clock_sums[key] = _field_clock_sum(*key)
            clocks, nominal = clock_sums[key]
            product = float(Fraction(clocks) * Fraction.from_float(expected_width))
            length = max(math.ceil(float(Fraction.from_float(product) / nominal)), 1)

            def packed(value):
                """Return the independently calculated power-of-two packed width."""
                return 1 << ((int(value - 1).bit_length() + 1) // 2)

            def fits(size, value):
                """Check texture dimensions against the independently packed field."""
                return size[0] >= packed(value) and size[1] >= math.ceil(value / packed(value))

            reference_values = actual[index * 22 + 12:index * 22 + 22]
            candidate_values = proposed[index * 22 + 12:index * 22 + 22]
            if kind <= 2:
                if kind == 2:
                    expected_width *= 0.5
                    length = math.ceil(length * 0.5)
                low, high = struct.unpack("<2I", struct.pack("<d", expected_width))
                lod = min((length - 1).bit_length(), 20, count - 1)
                expected = [low, high, raster.float_bits(length), raster.float_bits(packed(length)),
                            raster.float_bits(float(fits(source, length) and fits(output, length))),
                            raster.float_bits(lod), *(reference_values[6:9] if kind == 0 else (0, 0, 0)), 0]
            elif kind <= 5:
                iq_length = math.ceil(length * 0.5)
                source_length = length if kind == 3 else iq_length
                output_length = length if kind == 5 else iq_length
                expected = [raster.float_bits(value) for value in (
                    length, iq_length, packed(length), packed(iq_length),
                    float(fits(source, source_length) and fits(output, output_length)), 0, 0, 0, 0, 0)]
            else:
                low, high = struct.unpack("<2I", struct.pack("<d", expected_width))
                expected = [low, high, raster.float_bits(length), reference_values[3],
                            *reference_values[4:]]
            if kind == 0 or kind >= 6:
                phase_index = 6 if kind == 0 else 3
                profile = modes[mode - 1] if mode else {}
                threshold = profile.get("raster", {}).get("interlace_height_threshold")
                scan = "interlaced" if threshold is not None and height > threshold else "progressive"
                fields = profile.get("field_clocks", {}).get(scan, {"even": 0, "odd": 0})
                ratio = (Fraction(1, 1) / Fraction(*profile["pixel_clock_multiplier"])
                         if profile.get("subcarrier_hz", 0) and "pixel_clock_multiplier" in profile
                         else Fraction(str(profile.get("subcarrier_hz", 0))) /
                         Fraction(profile.get("pixel_clock_hz", 1)))
                offset = raster.float_from_bits(offset_bits) + float(profile.get("initial_phase_degrees", 0))
                phase_case = field_phase.Case(label[0], mode, int(height), frame, int(field),
                                              int(fields["even"]), int(fields["odd"]),
                                              ratio.numerator, ratio.denominator,
                                              (profile.get("first_field") == "odd") != bool(field),
                                              phase_zero=offset)
                oracle = field_phase.oracle(phase_case)
                phases = [raster.float_from_bits(values[phase_index])
                          for values in (reference_values, candidate_values)]
                for phase in phases:
                    if not math.isfinite(phase):
                        failures.append((label, record, "nonfinite phase", phase))
                        continue
                    distance = abs((Fraction.from_float(phase) % 1) - oracle)
                    error = float(min(distance, 1 - distance))
                    maximum_phase_error = max(maximum_phase_error, error)
                    if error > 1 / 360:
                        failures.append((label, record, "phase oracle", phase, float(oracle)))
                delta = abs(phases[0] - phases[1])
                if math.isfinite(delta) and min(delta, 1 - delta) > 1 / 360:
                    failures.append((label, record, "phase difference", phases))
                candidate_values[phase_index] = reference_values[phase_index]
            if reference_values != expected or candidate_values != expected:
                failures.append((label, record, expected, reference_values, candidate_values))
        self.assertEqual(failures[:5], [], f"{len(failures)} frame-state failures; max phase error {maximum_phase_error}")

    def test_preset_frameh_storage(self):
        """Check real frameh allocation against profile field clocks on the GPU."""
        cases = {}
        for case in _all_preset_presentation_cases():
            for frame in (0, 1):
                for field in (0.0, 1.0):
                    record = (case[8], raster.float_bits(float(case[3][0])),
                              raster.float_bits(float(case[3][1])), frame, raster.float_bits(field))
                    cases.setdefault(record, case[0])
        self.assertTrue(cases)
        shader = vulkan_compute.compile_shader(
            Path("integration") / "reference-frameh-storage.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"],
        )
        words = [word for record in cases for word in (*record, 0, 0)]
        actual, device = raster.dispatch_words(shader, words, 7)
        self.assertIn("Vulkan GPU", device)
        for index, (record, preset) in enumerate(cases.items()):
            mode, _, height, frame, field = record
            clocks, _ = _field_clock_sum(mode, raster.float_from_bits(height), frame,
                                         raster.float_from_bits(field))
            packed = 2 ** math.ceil(math.log2(math.sqrt(max(clocks, 1))))
            self.assertEqual(actual[index * 7 + 5:index * 7 + 7],
                             [raster.float_bits(clocks), raster.float_bits(packed)],
                             f"frameh allocation mismatch: {preset}, {record}")

    def test_profile_nominal_width_fallback(self):
        """Check exact binary32 fallback for both production width producers."""
        fallback_rates = (0, 0x80000000, raster.float_bits(-1.0), 0xff800000, 0x7fc00000)
        positive = raster.float_bits(16.0)
        cases = []
        for mode in (-1, *range(len(width.profiles())), len(width.profiles())):
            for working in fallback_rates:
                for output in (*fallback_rates, positive):
                    for output_path in (0, 1):
                        cases.append((mode, working, output, output_path))
            cases.extend(((mode, positive, 0, 0), (mode, positive, 0, 1)))
        words = [word for mode, working, output, output_path in cases
                 for word in (mode & 0xffffffff, working, output, output_path,
                              raster.float_bits(0.0), *([0] * 9))]
        contract_words = [word for mode, working, output, output_path in cases
                          for word in (mode & 0xffffffff, working, output, output_path, 0, 0)]
        reference = vulkan_compute.compile_shader(
            Path("integration") / "pseudo64-contract-width.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"],
        )
        candidate = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-width-fallback.comp",
            [width.generated_width_include()],
        )
        raster.require_no_fp64(candidate)
        actual, device = raster.dispatch_words(reference, contract_words, 6)
        proposed, other = raster.dispatch_words(candidate, words, 14)
        self.assertEqual(device, other)
        for index, (mode, working, output, output_path) in enumerate(cases):
            reference_width = width.decode_double(actual, index * 6 + 4)
            candidate_bits = proposed[index * 14 + 5]
            if not 0 <= mode < len(width.profiles()):
                self.assertTrue(math.isnan(reference_width))
                self.assertTrue(math.isnan(raster.float_from_bits(candidate_bits)))
                continue
            selected = raster.float_from_bits(output) if output_path and raster.float_from_bits(output) > 0.0 \
                else raster.float_from_bits(working)
            if selected > 0.0:
                self.assertEqual(candidate_bits, 0xffffffff)
                continue
            expected = raster.float_from_bits(width.profiles()[mode][1])
            self.assertEqual(reference_width, expected, f"production fallback mismatch: {cases[index]}")
            self.assertEqual(raster.float_from_bits(candidate_bits), expected,
                             f"binary32 fallback mismatch: {cases[index]}")

    def test_pseudo64_raster_line_range_matches_binary64(self):
        """Preserve binary64 raster boundaries and float outputs with P64 widths."""
        cases = []
        patterns = (
            ((3413.0, 3413.0, 3413.0, 263.0), (-1, 0), (0, 0),
             (0.0, 1.0, 18.0, 258.0, 259.0, 260.0)),
            ((3413.0, 3413.0, 3413.0, 263.0), (0, 1), (259, -4),
             (257.0, 258.0, 259.0, 260.0)),
            ((1364.0, 1365.0, 1364.0, 263.0), (0, 1), (18, 4),
             (16.0, 17.0, 18.0, 19.0)),
            ((1364.0, 1365.0, 1364.0, 263.0), (0, 0), (0, 0),
             (0.0, 1.0, 100.0, 262.0)),
            ((1364.0, 1365.0, 1364.0, 263.0), (-2, 1), (18, 4),
             (17.0,)),
        )
        for width_value in (1.0, 1.5, 3413.125, float(2**31)):
            for pattern, span, exception, lines in patterns:
                cases.extend((width_value, pattern, span, line, exception) for line in lines)

        words = []
        for width_value, pattern, span, line, exception in cases:
            width_bits = raster.double_bits(width_value)
            words.extend((
                width_bits & 0xFFFFFFFF, width_bits >> 32,
                *(raster.float_bits(value) for value in pattern),
                span[0] & 0xFFFFFFFF, span[1],
                raster.float_bits(line),
                exception[0], exception[1] & 0xFFFFFFFF,
                0, 0,
            ))

        candidate = vulkan_compute.compile_shader(
            Path("integration") / "pseudo64-raster-line-range.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"],
        )
        reference = vulkan_compute.compile_shader(
            Path("integration") / "reference-pseudo64-raster-line-range.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"],
        )
        raster.require_no_fp64(candidate)
        expected, device = raster.dispatch_words(reference, words, 13)
        actual, other = raster.dispatch_words(candidate, words, 13)
        self.assertEqual(device, other)
        for index, case in enumerate(cases):
            reference_range = expected[index * 13 + 11:index * 13 + 13]
            candidate_range = actual[index * 13 + 11:index * 13 + 13]
            self.assertEqual(candidate_range, reference_range, f"raster range mismatch: {case}")

    def test_preset_pixel_raster_boundaries(self):
        """Compare every realized pixel-domain line boundary to generated clocks."""
        profiles = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(
            encoding="utf-8"))["profiles"]
        modes = [mode for profile in profiles for mode in profile["modes"]]
        cases = []
        for (mode, height, frame, field), preset in _preset_profile_fields().items():
            profile = modes[mode - 1]
            threshold = profile["raster"].get("interlace_height_threshold", math.inf)
            scan = "interlaced" if height > threshold else "progressive"
            odd = (frame + int(profile["first_field"] == "odd") + int(field > 0.5)) % 2
            parity = "odd" if odd else "even"
            lines = math.ceil(profile["field_lines"][scan][parity])
            nominal = profile["clocks_per_line"]
            pair = profile.get("line_clocks", {"odd": nominal, "even": nominal})
            overrides = {entry["line"]: entry["clocks"] for entry in profile.get("line_overrides", [])
                         if entry["scan"] == scan and entry["field"] == parity}
            clocks = 0
            for line in range(lines):
                line_clocks = overrides.get(line + 1, pair["odd" if line % 2 == 0 else "even"])
                cases.append((preset, mode, height, frame, field, line, clocks, clocks + line_clocks))
                clocks += line_clocks
        legacy_width = int(raster.float_from_bits(width.profiles()[0][1]))
        for height in (224, 448):
            for frame in (0, 1):
                for field in (0.0, 1.0):
                    for line in range(60):
                        cases.append(("packaged mode zero", 0, height, frame, field, line,
                                      line * legacy_width, (line + 1) * legacy_width))
        self.assertTrue(cases)
        words = [word for _, mode, height, frame, field, line, _, _ in cases
                 for word in (mode, raster.float_bits(height), frame, raster.float_bits(field),
                              raster.float_bits(line), *([0] * 6))]
        reference = vulkan_compute.compile_shader(
            Path("integration") / "reference-pixel-raster.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"],
        )
        candidate = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-pixel-raster.comp",
            [raster.EXPERIMENT_SHADERCASES / "integration",
             width.generated_width_include(), geometry.generated_geometry_include()],
        )
        raster.require_no_fp64(candidate)
        actual, device = raster.dispatch_words(reference, words, 11)
        proposed, other = raster.dispatch_words(candidate, words, 11)
        self.assertEqual(device, other)
        float_mismatches = []
        for index, case in enumerate(cases):
            expected = [raster.float_bits(case[-2]), raster.float_bits(case[-1])]
            production = actual[index * 11 + 5:index * 11 + 7]
            control = actual[index * 11 + 7:index * 11 + 9]
            pixel_range = actual[index * 11 + 9:index * 11 + 11]
            simplified = proposed[index * 11 + 5:index * 11 + 7]
            direct = proposed[index * 11 + 7:index * 11 + 9]
            self.assertEqual(pixel_range, expected, f"production pixel raster mismatch: {case}")
            self.assertEqual(production, expected, f"FP64 reference mismatch: {case}")
            self.assertEqual(simplified, expected, f"pixel raster mismatch: {case}")
            self.assertEqual(direct, control, f"direct-float candidate mismatch: {case}")
            if control != expected:
                float_mismatches.append((case, control))
        self.assertTrue(any(case[0] == "hdtv/psx-rgb-ws.json" and case[1:6] == (5, 240, 0, 0.0, 4)
                            and control == [raster.float_bits(13650), raster.float_bits(17063)]
                            for case, control in float_mismatches),
                        "Expected real-preset FP32 raster counterexample was not observed")

    def test_preset_pixel_positions(self):
        """Check pixel-domain positions at real profile field line boundaries."""
        profiles = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(
            encoding="utf-8"))["profiles"]
        modes = [mode for profile in profiles for mode in profile["modes"]]
        cases = []
        for (mode, height, frame, field), preset in _preset_profile_fields().items():
            profile = modes[mode - 1]
            threshold = profile["raster"].get("interlace_height_threshold", math.inf)
            scan = "interlaced" if height > threshold else "progressive"
            odd = (frame + int(profile["first_field"] == "odd") + int(field > 0.5)) % 2
            parity = "odd" if odd else "even"
            nominal = profile["clocks_per_line"]
            pair = profile.get("line_clocks", {"odd": nominal, "even": nominal})
            overrides = {entry["line"]: entry["clocks"] for entry in profile.get("line_overrides", [])
                         if entry["scan"] == scan and entry["field"] == parity}
            field_length, _ = _field_clock_sum(mode, height, frame, field)
            start = 0
            for line in range(math.ceil(profile["field_lines"][scan][parity])):
                length = overrides.get(line + 1, pair["odd" if line % 2 == 0 else "even"])
                for sample in sorted({start, start + 1, start + length // 2, start + length - 1}):
                    if sample < field_length:
                        cases.append((preset, mode, height, frame, field, sample, sample - start, line))
                start += length
        legacy_width = int(raster.float_from_bits(width.profiles()[0][1]))
        legacy_height = raster.float_from_bits(raster.float_bits(59.94))
        legacy_length = math.ceil(legacy_width * legacy_height)
        for height in (224, 448):
            for frame in (0, 1):
                for field in (0.0, 1.0):
                    for line in range(math.ceil(legacy_height)):
                        start = line * legacy_width
                        for sample in (start, start + 1, start + legacy_width // 2, start + legacy_width - 1):
                            if sample < legacy_length:
                                cases.append(("packaged mode zero", 0, height, frame, field,
                                              sample, sample - start, line))
        self.assertTrue(cases)
        words = [word for _, mode, height, frame, field, sample, _, _ in cases
                 for word in (mode, raster.float_bits(height), frame, raster.float_bits(field),
                              raster.float_bits(sample), *([0] * 4))]
        reference = vulkan_compute.compile_shader(
            Path("integration") / "reference-pixel-position.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"],
        )
        candidate = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-pixel-position.comp",
            [raster.EXPERIMENT_SHADERCASES / "integration",
             width.generated_width_include(), geometry.generated_geometry_include()],
        )
        p64_candidate = vulkan_compute.compile_shader(
            Path("integration") / "pseudo64-pixel-position.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"],
        )
        raster.require_no_fp64(candidate)
        raster.require_no_fp64(p64_candidate)
        actual, device = raster.dispatch_words(reference, words, 9)
        proposed, other = raster.dispatch_words(candidate, words, 9)
        p64_proposed, p64_device = raster.dispatch_words(p64_candidate, words, 9)
        self.assertEqual(device, other)
        self.assertEqual(device, p64_device)
        mismatches = []
        for index, case in enumerate(cases):
            expected = [raster.float_bits(case[-2]), raster.float_bits(case[-1])]
            production = actual[index * 9 + 5:index * 9 + 7]
            control = actual[index * 9 + 7:index * 9 + 9]
            simplified = proposed[index * 9 + 5:index * 9 + 7]
            direct = proposed[index * 9 + 7:index * 9 + 9]
            self.assertEqual(production, expected, f"production pixel position mismatch: {case}")
            self.assertEqual(p64_proposed[index * 9 + 5:index * 9 + 7], production,
                             f"P64 pixel position mismatch: {case}")
            self.assertEqual(p64_proposed[index * 9 + 7:index * 9 + 9],
                             [case[5] - case[-2]] * 2, f"noise line start mismatch: {case}")
            self.assertEqual(simplified, expected, f"pixel position mismatch: {case}")
            self.assertEqual(direct, control, f"direct-float position mismatch: {case}")
            if control != [0xffffffff, 0xffffffff] and control != expected:
                mismatches.append((case, control))
        self.assertTrue(any(case[0] == "consumer/generic-composite.json"
                            and case[1:6] == (7, 224, 0, 0.0, 81510)
                            and control == [raster.float_bits(-1), raster.float_bits(95)]
                            for case, control in mismatches),
                        "Expected real-preset FP32 position counterexample was not observed")

        descriptor_words = [word for _, mode, height, frame, field, sample, _, _ in cases
                            for word in (mode, raster.float_bits(height), frame, raster.float_bits(field),
                                         raster.float_bits(sample), *([0] * 13))]
        descriptor_reference = vulkan_compute.compile_shader(
            Path("integration") / "reference-pixel-descriptor.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"],
        )
        descriptor_candidate = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-pixel-descriptor.comp",
            [raster.EXPERIMENT_SHADERCASES / "integration",
             width.generated_width_include(), geometry.generated_geometry_include()],
        )
        raster.require_no_fp64(descriptor_candidate)
        described, reference_device = raster.dispatch_words(descriptor_reference, descriptor_words, 18)
        selected, candidate_device = raster.dispatch_words(descriptor_candidate, described, 18)
        self.assertEqual(device, reference_device)
        self.assertEqual(device, candidate_device)
        for index, case in enumerate(cases):
            _, mode, height, frame, field, sample, offset, line = case
            if mode == 0:
                line_width = legacy_width
            else:
                profile = modes[mode - 1]
                threshold = profile["raster"].get("interlace_height_threshold", math.inf)
                scan = "interlaced" if height > threshold else "progressive"
                odd = (frame + int(profile["first_field"] == "odd") + int(field > 0.5)) % 2
                parity = "odd" if odd else "even"
                pair = profile.get("line_clocks", {"odd": profile["clocks_per_line"],
                                                   "even": profile["clocks_per_line"]})
                line_width = pair["odd" if line % 2 == 0 else "even"]
                for override in profile.get("line_overrides", []):
                    if override["scan"] == scan and override["field"] == parity and override["line"] == line + 1:
                        line_width = override["clocks"]
            expected = [raster.float_bits(value) for value in (offset, line, sample - offset, line_width)]
            actual_result = described[index * 18 + 14:index * 18 + 18]
            candidate_result = selected[index * 18 + 14:index * 18 + 18]
            self.assertEqual(actual_result, expected, f"production descriptor raster mismatch: {case}")
            self.assertEqual(candidate_result, expected, f"pixel descriptor raster mismatch: {case}")
        invalid = []
        for slot, value in ((4, raster.float_bits(-1.0)), (4, raster.float_bits(2**24)),
                            (5, raster.float_bits(0.0)), (5, raster.float_bits(float("nan"))),
                            (8, raster.float_bits(1.0)), (10, 0xfffffffe), (11, 2)):
            record = described[:18]
            record[slot] = value
            invalid.extend(record)
        rejected, _ = raster.dispatch_words(descriptor_candidate, invalid, 18)
        for index in range(len(invalid) // 18):
            self.assertEqual(rejected[index * 18 + 14:index * 18 + 18], [0xffffffff] * 4)

    def test_pixel_descriptor_clock_lines(self):
        """Check pixel-clock line ranges inside and beyond generated fields."""
        profiles = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(
            encoding="utf-8"))["profiles"]
        modes = [mode for profile in profiles for mode in profile["modes"]]
        fields = list(_preset_profile_fields())
        fields.extend((0, height, frame, field) for height in (224, 448)
                      for frame in (0, 1) for field in (0.0, 1.0))
        cases = []
        legacy_width = int(raster.float_from_bits(width.profiles()[0][1]))
        for mode, height, frame, field in fields:
            if mode == 0:
                count, pair, overrides = 60, {"odd": legacy_width, "even": legacy_width}, {}
            else:
                profile = modes[mode - 1]
                threshold = profile["raster"].get("interlace_height_threshold", math.inf)
                scan = "interlaced" if height > threshold else "progressive"
                odd = (frame + int(profile["first_field"] == "odd") + int(field > 0.5)) % 2
                parity = "odd" if odd else "even"
                count = math.ceil(profile["field_lines"][scan][parity])
                nominal = profile["clocks_per_line"]
                pair = profile.get("line_clocks", {"odd": nominal, "even": nominal})
                overrides = {entry["line"]: entry["clocks"] for entry in profile.get("line_overrides", [])
                             if entry["scan"] == scan and entry["field"] == parity}
            for line in sorted({0, 1, count - 1, count, 511, 1023, 2047}):
                start = (line // 2) * (pair["odd"] + pair["even"]) + (line % 2) * pair["odd"]
                for override_line, clocks in overrides.items():
                    if override_line <= line:
                        start += clocks - pair["odd" if override_line % 2 else "even"]
                length = overrides.get(line + 1, pair["odd" if line % 2 == 0 else "even"])
                cases.append((mode, height, frame, field, line, start, length))
        descriptor_input = [word for mode, height, frame, field, _, _, _ in cases
                            for word in (mode, raster.float_bits(height), frame, raster.float_bits(field),
                                         raster.float_bits(0.0), *([0] * 13))]
        range_input = [word for mode, height, frame, field, line, _, _ in cases
                       for word in (mode, raster.float_bits(height), frame, raster.float_bits(field),
                                    raster.float_bits(line), *([0] * 6))]
        descriptor_reference = vulkan_compute.compile_shader(
            Path("integration") / "reference-pixel-descriptor.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"])
        range_reference = vulkan_compute.compile_shader(
            Path("integration") / "reference-pixel-raster.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"])
        candidate = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-pixel-descriptor-line.comp",
            [raster.EXPERIMENT_SHADERCASES / "integration",
             width.generated_width_include(), geometry.generated_geometry_include()])
        raster.require_no_fp64(candidate)
        described, device = raster.dispatch_words(descriptor_reference, descriptor_input, 18)
        actual, other = raster.dispatch_words(range_reference, range_input, 11)
        self.assertEqual(device, other)
        for index, case in enumerate(cases):
            described[index * 18 + 4] = raster.float_bits(case[4])
        selected, other = raster.dispatch_words(candidate, described, 18)
        self.assertEqual(device, other)
        for index, case in enumerate(cases):
            expected = [raster.float_bits(case[-2]), raster.float_bits(case[-1])]
            expected_end = [expected[0], raster.float_bits(case[-2] + case[-1])]
            self.assertEqual(actual[index * 11 + 5:index * 11 + 7], expected_end, f"reference range: {case}")
            self.assertEqual(actual[index * 11 + 9:index * 11 + 11], expected_end, f"production range: {case}")
            self.assertEqual(selected[index * 18 + 16:index * 18 + 18], expected, f"descriptor range: {case}")
        invalid = []
        for slot, value in ((4, raster.float_bits(-1.0)), (4, raster.float_bits(2**24)),
                            (4, raster.float_bits(10000000.0)), (5, raster.float_bits(0.0))):
            record = described[:18]
            record[slot] = value
            invalid.extend(record)
        rejected, _ = raster.dispatch_words(candidate, invalid, 18)
        for index in range(len(invalid) // 18):
            self.assertEqual(rejected[index * 18 + 16:index * 18 + 18], [0xffffffff] * 2)

    def test_uniform_adjusted_raster_boundaries_and_positions(self):
        """Check split-width boundaries and inverse positions against exact binary32 inputs."""
        rates = (0.0, 16.0, 32.0, 25.0, 100.0)
        geometry_input = [word for mode in range(len(width.profiles())) for rate in rates
                          for word in (mode, raster.float_bits(rate), 0, 0)]
        vga_modes = {case[8] for case in _all_preset_presentation_cases()
                     if case[1] == "disp/crt-rgb-vga.json"
                     and case[7] == case[11]["TIMING_MODE"]}
        geometry_input.extend(word for mode in sorted(vga_modes) for step in range(1, 81)
                              for word in (mode, raster.float_bits(step / 10), 0, 0))
        includes = [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"]
        geometry_shader = vulkan_compute.compile_shader(Path("integration") / "adjusted-width.comp", includes)
        geometry_values, device = raster.dispatch_words(geometry_shader, geometry_input, 4)
        widths = {geometry_values[index + 2] for index in range(0, len(geometry_values), 4)}
        widths.update((raster.float_bits(1.0), 0x3ff386f4,
                       raster.float_bits(512.0), raster.float_bits(512.0) + 1,
                       raster.float_bits(16384.0) - 1))
        rng = random.Random(39271)
        widths.update(rng.randrange(raster.float_bits(1.0), raster.float_bits(512.0))
                      for _ in range(500))
        widths.update(rng.randrange(raster.float_bits(512.0), raster.float_bits(16384.0))
                      for _ in range(500))
        cases = []
        for width_bits in sorted(widths):
            value = raster.float_from_bits(width_bits)
            if not 1.0 <= value < 16384.0:
                continue
            exact = Fraction.from_float(value)
            lines = {0, 1, 2, 59, 190, 261, 313, 626, 1022, rng.randrange(1023)}
            for line in lines:
                boundary = math.ceil(line * exact)
                for sample in sorted({max(boundary - 1, 0), boundary, boundary + 1}):
                    if sample >= 16777216 or sample // exact > 1023:
                        continue
                    expected_line = sample // exact
                    start = math.ceil(expected_line * exact)
                    cases.append((width_bits, line, sample, boundary, sample - start, expected_line))
        words = [word for bits, line, sample, _, _, _ in cases
                 for word in (bits, raster.float_bits(line), raster.float_bits(sample), 0, 0, 0, 0)]
        candidate = vulkan_compute.compile_shader(
            Path("integration") / "uniform-split-raster.comp", [raster.ROOT / "shaders" / "include"])
        production = vulkan_compute.compile_shader(Path("integration") / "uniform-production-raster.comp", includes)
        raster.require_no_fp64(candidate)
        proposed, other = raster.dispatch_words(candidate, words, 7)
        production_words = [word for bits, line, sample, _, _, _ in cases
                            for word in (bits, raster.float_bits(line), raster.float_bits(sample), 0, 0, 0, 0, 0)]
        actual, production_device = raster.dispatch_words(production, production_words, 8)
        self.assertEqual((other, production_device), (device, device))
        corrections = 0
        for index, case in enumerate(cases):
            expected = [raster.float_bits(value) for value in case[3:]]
            self.assertEqual(proposed[index * 7 + 3:index * 7 + 6], expected, case)
            self.assertEqual(actual[index * 8 + 3:index * 8 + 6], expected, case)
            self.assertEqual(actual[index * 8 + 6], 1, case)
            exact_width = Fraction.from_float(raster.float_from_bits(case[0]))
            self.assertEqual(actual[index * 8 + 7],
                             raster.float_bits(math.ceil((case[1] + 1) * exact_width) - case[3]), case)
            if proposed[index * 7 + 6] != expected[2]:
                corrections += 1
        self.assertGreater(len(cases), 10000)
        self.assertGreater(corrections, 0)

        controls = [
            (raster.float_bits(1.0) - 1, 1.0, 1.0, False, False),
            (raster.float_bits(1.0), 1.0, 1000.0, True, True),
            (raster.float_bits(16384.0), 1.0, 1000.0, True, True),
            (raster.float_bits(float("inf")), 0.0, 0.0, False, False),
            (raster.float_bits(512.0), 1024.0, 0.0, True, True),
            (raster.float_bits(512.0), 1025.0, 524288.0, True, True),
            (raster.float_bits(512.0), 0.5, 0.5, False, False),
            (raster.float_bits(512.0), 0.0, -1.0, True, False),
            (raster.float_bits(512.0), 0.0, 16777216.0, True, False),
        ]
        controls_input = [word for bits, line, sample, _, _ in controls
                          for word in (bits, raster.float_bits(line), raster.float_bits(sample), 0, 0, 0, 0)]
        results, _ = raster.dispatch_words(candidate, controls_input, 7)
        for index, case in enumerate(controls):
            self.assertEqual(results[index * 7 + 3] != 0xffffffff, case[3], case)
            self.assertEqual(results[index * 7 + 4] != 0xffffffff, case[4], case)

    def test_uniform_raster_representable_boundaries(self):
        """Check dynamic line bounds and inverse positions up to the binary32 integer limit."""
        limit = 2**24
        rng = random.Random(94811)
        widths = {raster.float_bits(value) for value in
                  (1.0, 1.5, 512.0, 2352.941162109375, 16384.0, float(limit), 1e20)}
        widths.update((raster.float_bits(1.0) + 1, raster.float_bits(16384.0) - 1, 1069684848))
        widths.update(rng.randrange(raster.float_bits(1.0), raster.float_bits(16384.0))
                      for _ in range(100))
        cases = []
        for bits in sorted(widths):
            exact = Fraction.from_float(raster.float_from_bits(bits))
            last_boundary = int(Fraction(limit) // exact)
            lines = {0, 1, 1024, 1250, max(0, last_boundary - 1), last_boundary, last_boundary + 1}
            for line in sorted(value for value in lines if value <= limit):
                boundary = math.ceil(line * exact)
                for sample in sorted({max(0, min(limit - 1, boundary + offset))
                                      for offset in (-1, 0, 1)}):
                    position_line = sample // exact
                    position_start = math.ceil(position_line * exact)
                    cases.append((bits, line, sample, boundary, sample - position_start, position_line))
            for _ in range(32):
                sample = rng.randrange(limit)
                position_line = sample // exact
                position_start = math.ceil(position_line * exact)
                cases.append((bits, position_line, sample, position_start,
                              sample - position_start, position_line))
        for bits, line in ((0x478c20ea, 155), (0x483851cb, 29),
                           (raster.float_bits(1.0) + 1, 2**23)):
            exact = Fraction.from_float(raster.float_from_bits(bits))
            boundary = math.ceil(line * exact)
            for sample in (boundary - 1, boundary, boundary + 1):
                position_line = sample // exact
                position_start = math.ceil(position_line * exact)
                cases.append((bits, line, sample, boundary, sample - position_start, position_line))
        words = [word for bits, line, sample, *_ in cases
                 for word in (bits, raster.float_bits(line), raster.float_bits(sample), 0, 0, 0, 0)]
        shader = vulkan_compute.compile_shader(
            Path("integration") / "uniform-split-raster.comp", [raster.ROOT / "shaders" / "include"])
        raster.require_no_fp64(shader)
        actual = []
        chunk_size = 64
        for start in range(0, len(words) // 7, chunk_size):
            chunk_cases = words[start * 7:(start + chunk_size) * 7]
            chunk, _ = raster.dispatch_words(shader, chunk_cases, 7)
            actual.extend(chunk)
        for index, case in enumerate(cases):
            boundary, offset, line = case[3:]
            expected_boundary = raster.float_bits(boundary) if boundary <= limit else 0xffffffff
            self.assertEqual(actual[index * 7 + 3], expected_boundary, case)
            self.assertEqual(actual[index * 7 + 4:index * 7 + 6],
                             [raster.float_bits(offset), raster.float_bits(line)], case)

    def test_vga_selectable_raster_domain(self):
        """Check UI rates and production fit gates for shipped VGA preset modes."""
        profiles = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(
            encoding="utf-8"))["profiles"]
        modes = [mode for profile in profiles for mode in profile["modes"]]
        fields = {(case[8], case[3][1], frame)
                  for case in _all_preset_presentation_cases()
                  if case[1] == "disp/crt-rgb-vga.json"
                  and case[7] == case[11]["TIMING_MODE"] for frame in (0, 1)}
        limits = {}
        for mode, height, frame in fields:
            profile = modes[mode - 1]
            scan = ("interlaced" if height > profile["raster"].get("interlace_height_threshold", math.inf)
                    else "progressive")
            parity = "odd" if (frame + int(profile["first_field"] == "odd")) % 2 else "even"
            line_count = profile["field_lines"][scan][parity]
            nominal = profile["clocks_per_line"]
            pair = profile.get("line_clocks", {"odd": nominal, "even": nominal})
            overrides = {entry["line"]: entry["clocks"] for entry in profile.get("line_overrides", [])
                         if entry["scan"] == scan and entry["field"] == parity}
            max_clocks = max(overrides.get(line, pair["odd" if line % 2 else "even"])
                             for line in range(1, math.ceil(line_count) + 1))
            limits[(mode, height, frame)] = (line_count, nominal, max_clocks)
        minimum, maximum, step = _vga_rate_parameters()
        self.assertEqual((minimum, maximum, step), (Fraction(0), Fraction(250), Fraction(1, 10)))
        ticks = int((maximum - minimum) / step)
        cases = [(mode, height, frame, tick)
                 for mode, height, frame in sorted(fields) for tick in range(ticks + 1)]
        words = [word for mode, height, frame, tick in cases
                 for word in (mode, raster.float_bits(height), frame,
                              raster.float_bits(float(minimum + tick * step)), 0, 0, 0, 0, 0)]
        shader = vulkan_compute.compile_shader(
            Path("integration") / "vga-selectable-raster-domain.comp",
            [_generated_presentation_include(), vulkan_compute.generate_timing_include(),
             raster.ROOT / "shaders" / "include"])
        actual, _ = raster.dispatch_words(shader, words, 9)
        reached_low = []
        rejected_fit = []
        wider_fit = 0
        max_rates = {}
        raster_cases = []
        for index, (mode, height, frame, tick) in enumerate(cases):
            line_count, nominal, max_clocks = limits[(mode, height, frame)]
            value = raster.float_from_bits(actual[index * 9 + 4])
            input_fits, output_fits, raster_supported, output_fits_4096 = actual[index * 9 + 5:index * 9 + 9]
            self.assertEqual(output_fits, int(math.ceil(max_clocks * value / nominal) <= 2048
                                              and math.ceil(line_count) <= 512),
                             (mode, height, frame, tick, value))
            self.assertEqual(output_fits_4096, int(math.ceil(max_clocks * value / nominal) <= 4096
                                                   and math.ceil(line_count) <= 4096),
                             (mode, height, frame, tick, value))
            self.assertEqual(raster_supported, 1, (mode, height, frame, tick, value))
            if input_fits and output_fits and value < 512:
                reached_low.append((mode, tick, value))
            if not output_fits:
                rejected_fit.append((mode, tick, value))
            if output_fits_4096:
                max_rates[mode] = max(max_rates.get(mode, 0), tick)
                if not output_fits:
                    wider_fit += 1
                exact = Fraction.from_float(value)
                line = math.ceil(line_count) - 1
                boundary = math.ceil(line * exact)
                for sample in sorted({max(0, boundary - 1), boundary, boundary + 1}):
                    sample_line = sample // exact
                    start = math.ceil(sample_line * exact)
                    raster_cases.append((actual[index * 9 + 4], line, sample, boundary,
                                         sample - start, sample_line))
        self.assertTrue(reached_low)
        self.assertTrue(rejected_fit)
        self.assertGreater(wider_fit, 0)
        raster_input = [word for bits, line, sample, _, _, _ in raster_cases
                        for word in (bits, raster.float_bits(line), raster.float_bits(sample), 0, 0, 0, 0, 0)]
        production = vulkan_compute.compile_shader(
            Path("integration") / "uniform-production-raster.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"])
        raster_results, _ = raster.dispatch_words(production, raster_input, 8)
        for index, case in enumerate(raster_cases):
            expected = [raster.float_bits(value) for value in case[3:]]
            self.assertEqual(raster_results[index * 8 + 3:index * 8 + 6], expected, case)
            self.assertEqual(raster_results[index * 8 + 6], 1, case)
            exact_width = Fraction.from_float(raster.float_from_bits(case[0]))
            self.assertEqual(raster_results[index * 8 + 7],
                             raster.float_bits(math.ceil((case[1] + 1) * exact_width) - case[3]), case)
        print(f"\n4096x4096 presentation audit: {wider_fit} additional fitting field/rate cases; "
              f"{len(raster_cases)} raster positions; "
              f"maximum 0.1 MHz ticks by mode: {sorted(max_rates.items())}")

    def test_vga_4096_texture_filter(self):
        """Exercise the VGA filter with an actual larger input texture."""
        selected = {}
        for case in _all_preset_presentation_cases():
            if case[1] == "disp/crt-rgb-vga.json" and case[7] == case[11]["TIMING_MODE"]:
                selected.setdefault((case[0], case[8], case[3]), case)
        profiles = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(
            encoding="utf-8"))["profiles"]
        modes = [mode for profile in profiles for mode in profile["modes"]]
        records = []
        for case in selected.values():
            parameters = case[11]
            for rate in sorted({0.0, case[9], 40.0, 63.0, 64.0, 65.0, 250.0}):
                for x, y in ((0, 0), (2048, 100), (4095, 200), (100, 511), (100, 4095)):
                    values = [float(case[2]), float(case[3][0]), float(case[3][1]), case[4],
                              case[5], case[6], case[7], 0, 0.0, rate, 4096.0, 4096.0,
                              float(x), float(y), parameters["DISPLAY_CUTOFF"],
                              parameters["DISPLAY_STOPBAND"], 0.0, 0.0,
                              parameters.get("USER_MONOCHROME", 0.0)]
                    words = [value if index == 7 else raster.float_bits(value)
                             for index, value in enumerate(values)]
                    fits = _profile_presentation_oracle(case[8], case[3][1], 0, 0.0,
                                                        (4096, 4096), rate, modes, True)
                    records.append((case[0], case[8], rate, x, y, fits, words + [1]))
        self.assertTrue(records)
        while len(records) % 11:
            records.append(records[-1])
        words = [0] * 44 + [word for *_, record in records for word in record]
        data = struct.pack(f"<{len(words)}I", *words)
        vertex = vulkan_compute.compile_shader(Path("integration") / "timing-texture.vert", [])
        producer = vulkan_compute.compile_shader(Path("integration") / "famicom-waveform-producer.frag", [])
        shader = presentation_filter.compile_filter(False, False, _generated_presentation_include())
        reference = presentation_filter.compile_filter(
            False, False, _generated_presentation_include(), reference_vga_raster=True)
        old_sampling = presentation_filter.compile_filter(
            False, False, _generated_presentation_include(), reference_sampling=True)
        actual, device = vulkan_compute.execute_fragments(
            vertex, producer, shader, data, rows=len(records) // 11,
            buffer_words=len(words), source_size=(4096, 4096))
        expected, other = vulkan_compute.execute_fragments(
            vertex, producer, reference, data, rows=len(records) // 11,
            buffer_words=len(words), source_size=(4096, 4096))
        previous, sampling_device = vulkan_compute.execute_fragments(
            vertex, producer, old_sampling, data, rows=len(records) // 11,
            buffer_words=len(words), source_size=(4096, 4096))
        self.assertEqual(device, other)
        self.assertEqual(device, sampling_device)
        self.assertEqual(actual, expected)
        pixels = list(struct.iter_unpack("<4I", actual))
        old_pixels = list(struct.iter_unpack("<4I", previous))
        self.assertEqual(len(pixels), len(records))
        magenta = (raster.float_bits(1.0), 0, raster.float_bits(1.0), raster.float_bits(1.0))
        for record, pixel in zip(records, pixels):
            self.assertEqual(pixel != magenta, bool(record[5]), record[:-1])
            self.assertTrue(all(math.isfinite(raster.float_from_bits(channel)) for channel in pixel),
                            record[:-1])
        for record, pixel, old_pixel in zip(records, pixels, old_pixels):
            self.assertEqual(pixel == magenta, old_pixel == magenta, record[:-1])
            for value, old_value in zip(pixel, old_pixel):
                self.assertLessEqual(abs(raster.float_from_bits(value)
                                         - raster.float_from_bits(old_value)), 1e-5, record[:-1])
        self.assertTrue(any(record[2] == 250.0 and not record[5] for record in records))
        self.assertTrue(any(record[2] == 40.0 and record[5] for record in records))
        self.assertTrue(any(record[2] == 40.0 and pixel not in ((0, 0, 0, 0), magenta)
                            for record, pixel in zip(records, pixels)))
        print(f"\n4096x4096 sampled texture: {len(records)} filter records")

    def test_uxga_85_raster_on_4096_domain(self):
        """Probe a hypothetical 1600x1200/85 Hz uniform raster at its last lines."""
        f32 = lambda value: raster.float_from_bits(raster.float_bits(value))
        widths = []
        for rate in (229.5, 250.0):
            requested = f32(rate * 1e6)
            product = f32(2160.0 * requested)
            widths.append((rate, f32(product / 229500000.0)))
        cases = []
        for rate, value in widths:
            exact = Fraction.from_float(value)
            self.assertLessEqual(math.ceil(exact), 4096)
            self.assertLessEqual(math.ceil(1250 * exact), 4096 * 4096)
            for line in (0, 1, 1022, 1023, 1024, 1025, 1199, 1248, 1249):
                start = math.ceil(line * exact)
                end = math.ceil((line + 1) * exact)
                for sample in sorted({max(0, start - 1), start, start + 1}):
                    sample_line = sample // exact
                    sample_start = math.ceil(sample_line * exact)
                    cases.append((rate, value, line, sample, start, end - start,
                                  sample - sample_start, sample_line))
        words = [word for _, value, line, sample, *_ in cases
                 for word in (raster.float_bits(value), raster.float_bits(line),
                              raster.float_bits(sample), 0, 0, 0, 0, 0, 0, 0, 0, 0)]
        shader = vulkan_compute.compile_shader(
            Path("integration") / "uxga-85-raster.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"])
        actual, _ = raster.dispatch_words(shader, words, 12)
        fast_ranges = 0
        fast_positions = 0
        for index, case in enumerate(cases):
            values = actual[index * 12 + 3:index * 12 + 12]
            self.assertEqual(values[:4], [raster.float_bits(value) for value in case[4:]], case)
            self.assertEqual(values[4:7], [1, 1, 1], case)
            direct_matches = values[7:9] == [raster.float_bits(value) for value in case[4:6]]
            self.assertTrue(direct_matches, case)
            fast_ranges += values[4]
            fast_positions += values[5]
        self.assertEqual(fast_ranges, len(cases))
        self.assertEqual(fast_positions, len(cases))
        print(f"\nUXGA/85 synthetic widths: {widths}; {len(cases)} raster cases; "
              f"{fast_ranges} fast ranges, {fast_positions} fast positions")

    def test_display_line_width_domains(self):
        """Check line clipping against JSON clocks and binary64 arithmetic."""
        profiles = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(
            encoding="utf-8"))["profiles"]
        modes = [mode for profile in profiles for mode in profile["modes"]]
        fields = {}
        for case in _all_preset_presentation_cases():
            if case[7] == case[11]["TIMING_MODE"]:
                for frame in (0, 1):
                    vga = case[1] == "disp/crt-rgb-vga.json"
                    fields[(case[8], case[3][1], frame, 0.0, vga)] = True
        records = []
        vga_modes = set()
        for mode, height, frame, field, vga in sorted(fields):
            profile = modes[mode - 1]
            scan = ("interlaced" if height > profile["raster"].get("interlace_height_threshold", math.inf)
                    else "progressive")
            parity = "odd" if (frame + int(profile["first_field"] == "odd")) % 2 else "even"
            nominal = profile["clocks_per_line"]
            pair = profile.get("line_clocks", {"odd": nominal, "even": nominal})
            overrides = {entry["line"]: entry["clocks"] for entry in profile.get("line_overrides", [])
                         if entry["scan"] == scan and entry["field"] == parity}
            line_count = math.ceil(profile["field_lines"][scan][parity])
            if vga:
                vga_modes.add((mode, height, frame, field, nominal))
                lines = (0, 1, line_count - 1)
            else:
                lines = range(line_count)
            for line in lines:
                clocks = overrides.get(line + 1, pair["odd" if line % 2 == 0 else "even"])
                records.append((mode, height, frame, field, line, 16.0, nominal, clocks))
        for mode, height, frame, field, nominal in sorted(vga_modes):
            records.extend((mode, height, frame, field, 0, step / 10.0, nominal, nominal)
                           for step in range(2501))
        self.assertTrue(records)
        shader = vulkan_compute.compile_shader(
            Path("integration") / "display-line-width.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"])
        raster.require_no_fp64(shader)
        for start in range(0, len(records), 16384):
            batch = records[start:start + 16384]
            words = [word for mode, height, frame, field, line, rate, _, _ in batch
                     for word in (mode, raster.float_bits(height), frame, raster.float_bits(field),
                                  line, raster.float_bits(rate), 0, 0, 0, 0)]
            actual, _ = raster.dispatch_words(shader, words, 10)
            for index, record in enumerate(batch):
                _, _, _, _, _, _, nominal, clocks = record
                base = index * 10
                self.assertEqual(actual[base + 7], raster.float_bits(clocks), record)
                width_value = raster.float_from_bits(actual[base + 6])
                product = float(Fraction(clocks) * Fraction.from_float(width_value))
                expected = math.ceil(float(Fraction.from_float(product) / nominal))
                self.assertEqual((actual[base + 8], actual[base + 9]),
                                 (raster.float_bits(expected), 1), record)

    def test_preset_nonuniform_adjusted_raster(self):
        """Check nonuniform SD boundaries and positions against JSON and rational widths."""
        profiles = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(
            encoding="utf-8"))["profiles"]
        modes = [mode for profile in profiles for mode in profile["modes"]]
        cases = []
        fields = {}
        for case in _all_preset_presentation_cases():
            if case[7] == case[11]["TIMING_MODE"]:
                for frame in (0, 1):
                    for field in (0.0, 1.0):
                        fields.setdefault((case[8], case[3][1], frame, field), case[0])
        for (mode, height, frame, field), preset in fields.items():
            profile = modes[mode - 1]
            scan = ("interlaced" if height > profile["raster"].get("interlace_height_threshold", math.inf)
                    else "progressive")
            parity = "odd" if (frame + int(profile["first_field"] == "odd") + int(field > 0.5)) % 2 else "even"
            nominal = profile["clocks_per_line"]
            pair = profile.get("line_clocks", {"odd": nominal, "even": nominal})
            overrides = {entry["line"]: entry["clocks"] for entry in profile.get("line_overrides", [])
                         if entry["scan"] == scan and entry["field"] == parity}
            if not overrides and pair["odd"] == pair["even"] == nominal:
                continue
            clocks = [0]
            for line in range(math.ceil(profile["field_lines"][scan][parity])):
                clocks.append(clocks[-1] + overrides.get(
                    line + 1, pair["odd" if line % 2 == 0 else "even"]))
            for rate in (16.0, 32.0):
                bits = raster.float_bits(rate)
                expected_width = raster.float_from_bits(raster.float_bits(
                    width.oracle(width.Case(mode, bits, 0, False, 0))))
                exact_width = Fraction.from_float(expected_width)
                boundaries = [math.ceil(Fraction(clock) * exact_width / nominal) for clock in clocks]
                for line, (start, end) in enumerate(zip(boundaries, boundaries[1:])):
                    for sample in sorted({start, (start + end) // 2, end - 1}):
                        cases.append((preset, mode, height, frame, field, bits, line, sample,
                                      expected_width, start, end - start, sample - start, line))
                for line in sorted({len(clocks) - 1, 511, 1023}):
                    starts = []
                    for boundary in (line, line + 1):
                        clock = (boundary // 2 * (pair["odd"] + pair["even"])
                                 + boundary % 2 * pair["odd"])
                        clock += sum(value - pair["odd" if number % 2 else "even"]
                                     for number, value in overrides.items() if number <= boundary)
                        starts.append(math.ceil(Fraction(clock) * exact_width / nominal))
                    cases.append((preset, mode, height, frame, field, bits, line, 0,
                                  expected_width, starts[0], starts[1] - starts[0], 0, 0))
        self.assertTrue(cases)
        words = [word for _, mode, height, frame, field, bits, line, sample, _, _, _, _, _ in cases
                 for word in (mode, raster.float_bits(height), frame, raster.float_bits(field), bits,
                              raster.float_bits(line), raster.float_bits(sample), *([0] * 7))]
        shader = vulkan_compute.compile_shader(
            Path("integration") / "nonuniform-production-raster.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"])
        raster.require_no_fp64(shader)
        actual, _ = raster.dispatch_words(shader, words, 14)
        for index, case in enumerate(cases):
            expected = [raster.float_bits(value) for value in case[8:13]]
            self.assertEqual(actual[index * 14 + 7:index * 14 + 12], expected, case)
            self.assertEqual(actual[index * 14 + 12:index * 14 + 14], [1, 1], case)

    def test_working_raster_rejects_unsupported_geometry(self):
        """Reject invalid or out-of-field working raster inputs explicitly."""
        end = math.ceil(Fraction(131 * (1364 + 1368) * 512, 1364))
        cases = [
            (512.0, 0, 0, 0.0, end - 1, True, True),
            (512.0, 0, 0, 261.0, end, True, False),
            (511.0, 0, 0, 0.0, 0.0, False, False),
            (512.0, 0, 0, 1024.0, 0.0, False, True),
            (512.0, 0, 0, 0.5, 0.5, False, False),
            (512.0, -2, 0, 0.0, 0.0, False, False),
            (float("inf"), -1, 0, 0.0, 0.0, False, False),
            (float("nan"), -1, 0, 0.0, 0.0, False, False),
            (512.0, -1, 0, 0.0, float("nan"), True, False),
            (512.0, -1, 0, 0.0, float("inf"), True, False),
            (512.0, -1, 0, 0.0, 2**24, True, False),
            (1e20, -1, 0, 0.0, 1.0, False, True),
            (1.0, -1, 0, 1025.0, 1025.0, True, True),
        ]
        words = [word for value, span, count, line, sample, _, _ in cases
                 for word in (raster.float_bits(value), span & 0xffffffff, count,
                              raster.float_bits(line), raster.float_bits(float(sample)), *([0] * 6))]
        shader = vulkan_compute.compile_shader(
            Path("integration") / "working-raster-domain.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"])
        raster.require_no_fp64(shader)
        actual, _ = raster.dispatch_words(shader, words, 11)
        for index, case in enumerate(cases):
            self.assertEqual(actual[index * 11 + 5:index * 11 + 7],
                             [int(case[5]), int(case[6])], case)

    def test_uniform_working_line_range_boundaries(self):
        """Check supported uniform working ranges against exact binary32 products."""
        limit = 2**24
        rng = random.Random(16817)
        pairs = [(raster.float_bits(width), line) for width, line in (
            (1.0, 0.0), (1.0, float(limit)), (1.5, 2.0),
            (float(limit), 0.0), (1e20, 0.0), (float("inf"), 0.0),
            (float("nan"), 0.0), (512.0, -1.0), (512.0, 0.5),
            (512.0, float("nan")), (512.0, float("inf")))]
        pairs.extend(((0x478c20ea, 155.0), (0x483851cb, 29.0),
                      (raster.float_bits(1.0) + 1, float(2**23))))
        for _ in range(1500):
            bits = rng.randrange(raster.float_bits(1.0), raster.float_bits(float(limit)) + 1)
            exact = Fraction.from_float(raster.float_from_bits(bits))
            last = int(Fraction(limit) // exact)
            pairs.append((bits, float(rng.choice((0, max(0, last - 1), last, rng.randrange(last + 1))))))
        words = [word for bits, line in pairs
                 for word in (bits, 0xffffffff, 0, raster.float_bits(line), 0, *([0] * 6))]
        shader = vulkan_compute.compile_shader(
            Path("integration") / "working-raster-domain.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"])
        actual, _ = raster.dispatch_words(shader, words, 11)
        for index, (bits, line) in enumerate(pairs):
            value = raster.float_from_bits(bits)
            next_line = raster.float_from_bits(raster.float_bits(line + 1.0))
            supported = (math.isfinite(value) and value >= 1.0 and math.isfinite(line)
                         and 0.0 <= line <= limit and line.is_integer()
                         and next_line <= limit)
            if supported:
                exact = Fraction.from_float(value)
                start = math.ceil(Fraction.from_float(line) * exact)
                end = math.ceil(Fraction.from_float(next_line) * exact)
                supported = end <= limit
            expected = ([raster.float_bits(start), raster.float_bits(end - start)]
                        if supported else [0xffffffff, 0xffffffff])
            self.assertEqual(actual[index * 11 + 5], int(supported), (bits, line))
            self.assertEqual([actual[index * 11 + 7], actual[index * 11 + 10]], expected, (bits, line))

    def test_preset_working_raster_field_ends(self):
        """Check DSP/IQ field endpoints and clamp previous-line bounds from JSON clocks."""
        profiles = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(
            encoding="utf-8"))["profiles"]
        modes = [mode for profile in profiles for mode in profile["modes"]]
        fields = {}
        for case in _all_preset_presentation_cases():
            if case[1] == "disp/crt-rgb-vga.json":
                continue
            for frame in (0, 1):
                for field in (0.0, 1.0):
                    fields.setdefault((case[8], case[3][1], frame, field), case[0])
        cases = []
        for (mode, height, frame, field), preset in fields.items():
            profile = modes[mode - 1]
            scan = ("interlaced" if height > profile["raster"].get("interlace_height_threshold", math.inf)
                    else "progressive")
            parity = "odd" if (frame + int(profile["first_field"] == "odd") + int(field > 0.5)) % 2 else "even"
            nominal = profile["clocks_per_line"]
            pair = profile.get("line_clocks", {"odd": nominal, "even": nominal})
            overrides = {entry["line"]: entry["clocks"] for entry in profile.get("line_overrides", [])
                         if entry["scan"] == scan and entry["field"] == parity}
            clocks = [0]
            for line in range(math.ceil(profile["field_lines"][scan][parity])):
                clocks.append(clocks[-1] + overrides.get(
                    line + 1, pair["odd" if line % 2 == 0 else "even"]))
            full = raster.float_from_bits(raster.float_bits(
                width.oracle(width.Case(mode, raster.float_bits(32.0), 0, False, 0))))
            storage_clocks, _ = _field_clock_sum(mode, height, frame, field)
            full_length = math.ceil(Fraction(storage_clocks) * Fraction.from_float(full) / nominal)
            for iq in (False, True):
                adjusted = full * (0.5 if iq else 1.0)
                length = math.ceil(full_length / 2) if iq else full_length
                boundaries = [math.ceil(Fraction(clock) * Fraction.from_float(adjusted) / nominal)
                              for clock in clocks]
                for last in (False, True):
                    sample = length - 1 if last else 0
                    line = bisect_right(boundaries, sample) - 1
                    self.assertLess(line, len(clocks) - 1, (preset, mode, height, iq, sample))
                    previous = line - 1 if line > 0 else 1
                    cases.append((preset, mode, height, frame, field, iq, last, adjusted, length,
                                  sample - boundaries[line], line, boundaries[previous],
                                  boundaries[previous + 1] - boundaries[previous], boundaries[line]))
        self.assertTrue(cases)
        words = [word for _, mode, height, frame, field, iq, last, *_ in cases
                 for word in (mode, raster.float_bits(height), frame, raster.float_bits(field),
                              int(iq), int(last), *([0] * 8))]
        shader = vulkan_compute.compile_shader(
            Path("integration") / "working-raster-field-end.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"])
        actual, _ = raster.dispatch_words(shader, words, 14)
        for index, case in enumerate(cases):
            expected = [raster.float_bits(value) for value in case[7:13]] + [case[13], 1]
            self.assertEqual(actual[index * 14 + 6:index * 14 + 14], expected, case)

    def test_preset_working_raster_boundaries(self):
        """Audit fixed-rate raster boundaries using the adjusted width."""
        profiles = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(
            encoding="utf-8"))["profiles"]
        modes = [mode for profile in profiles for mode in profile["modes"]]
        fields = {}
        for case in _all_preset_presentation_cases():
            if case[1] == "disp/crt-rgb-vga.json":
                continue
            for frame in (0, 1):
                for field in (0.0, 1.0):
                    fields.setdefault((case[8], case[3][1], frame, field), case[0])
        selected = []
        for (mode, height, frame, field), preset in fields.items():
            profile = modes[mode - 1]
            threshold = profile["raster"].get("interlace_height_threshold", math.inf)
            scan = "interlaced" if height > threshold else "progressive"
            odd = (frame + int(profile["first_field"] == "odd") + int(field > 0.5)) % 2
            parity = "odd" if odd else "even"
            lines = math.ceil(profile["field_lines"][scan][parity])
            nominal = profile["clocks_per_line"]
            pair = profile.get("line_clocks", {"odd": nominal, "even": nominal})
            overrides = {entry["line"]: entry["clocks"] for entry in profile.get("line_overrides", [])
                         if entry["scan"] == scan and entry["field"] == parity}
            clocks = [0]
            for line in range(lines):
                clocks.append(clocks[-1] + overrides.get(
                    line + 1, pair["odd" if line % 2 == 0 else "even"]))
            for mhz in (16.0, 32.0):
                rate = raster.float_bits(mhz)
                exact_width = width.oracle(width.Case(mode, rate, 0, False, 0))
                adjusted = raster.float_from_bits(raster.float_bits(exact_width))
                for line in range(lines):
                    boundaries = []
                    for clock in (clocks[line], clocks[line + 1]):
                        product = float(Fraction(clock) * Fraction.from_float(adjusted))
                        boundaries.append(math.ceil(float(Fraction.from_float(product) / nominal)))
                    selected.append((preset, mode, rate, height, frame, field, line,
                                     adjusted, tuple(boundaries)))
        self.assertTrue(selected)
        words = [word for _, mode, rate, height, frame, field, line, _, _ in selected
                 for word in (mode, rate, raster.float_bits(height), frame,
                              raster.float_bits(field), raster.float_bits(line), *([0] * 6))]
        audit = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "adjusted-raster-audit.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"],
        )
        values, _ = raster.dispatch_words(audit, words, 12)
        direct_mismatches = []
        split_count = 0
        for index, case in enumerate(selected):
            preset, mode, rate, height, frame, field, line, adjusted, bounds = case
            width_bits, start, end, direct, split = values[index * 12 + 6:index * 12 + 11]
            self.assertEqual(width_bits, raster.float_bits(adjusted), case)
            self.assertEqual((start, end), tuple(raster.float_bits(value) for value in bounds), case)
            self.assertEqual(values[index * 12 + 11], bounds[0], f"noise line start: {case}")
            if direct != raster.float_bits(bounds[1]):
                direct_mismatches.append(case)
            if split != 0xffffffff:
                split_count += 1
                self.assertEqual(split, raster.float_bits(bounds[1]), case)
        self.assertGreater(split_count, 0)
        self.assertTrue(any(case[0] == "arcade/m6.json" and case[1] == 13
                            and case[2] == raster.float_bits(32.0) and case[6] == 190
                            and case[8][1] == 392890 for case in direct_mismatches))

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

    def test_famicom_carrier_lookup(self):
        """Check exact SFC carrier bits and the observable FP32 control."""
        profiles = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(
            encoding="utf-8"))["profiles"]
        sfc = next(profile for profile in profiles if profile["name"] == "sfc")
        modes = sfc["modes"]
        self.assertEqual([mode["pixel_clock_multiplier"] for mode in modes],
                         [[6, 1], [24, 5], [6, 1], [6, 1]])
        self.assertTrue(all(mode["subcarrier_hz"] > 0 for mode in modes))
        reference = vulkan_compute.compile_shader(
            Path("integration") / "reference-famicom-carrier.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"])
        candidate = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-famicom-carrier.comp",
            [field_phase.generated_profile_include(), width.generated_width_include(),
             geometry.generated_geometry_include()])
        raster.require_no_fp64(candidate)
        words = [value for mode in range(1, 5) for value in (mode, 0, 0, 0)]
        actual, device = raster.dispatch_words(reference, words, 4)
        proposed, other = raster.dispatch_words(candidate, words, 4)
        self.assertEqual(device, other)
        for index, mode in enumerate(modes):
            numerator, denominator = mode["pixel_clock_multiplier"]
            bits = raster.double_bits(float(Fraction(denominator, numerator)))
            expected = [bits & 0xffffffff, bits >> 32]
            self.assertEqual(actual[index * 4 + 1:index * 4 + 3], expected)
            self.assertEqual(proposed[index * 4 + 1:index * 4 + 3], expected)
            narrow = raster.float_from_bits(actual[index * 4 + 3])
            self.assertNotEqual(raster.double_bits(narrow), bits)

        content = timing_texture.famicom_phase_source()
        directory = vulkan_compute.CACHE / ("famicom-phase-" + hashlib.sha256(
            content.encode("utf-8")).hexdigest())
        timing_texture.cache_text(directory / "famicom-phase-test.inc", content)
        phase = vulkan_compute.compile_shader(
            Path("integration") / "reference-famicom-carrier-control.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include", directory])
        cases = []
        for mode, profile in enumerate(modes, 1):
            raster_data = profile["raster"]
            line = raster_data["vertical_sync_lines"] + raster_data["vertical_back_porch_lines"]
            start = line * profile["clocks_per_line"] + raster_data["horizontal_sync_cycles"] \
                + raster_data["horizontal_back_porch_cycles"]
            for offset in range(-180, 181):
                for column in range(24):
                    cases.append((mode, raster.float_bits(224.0), 0, raster.float_bits(0.0),
                                  raster.float_bits(float(offset)), start + column, line, 0))
        phase_words = [value for case in cases for value in (*case, 0, 0, 0)]
        observed, phase_device = raster.dispatch_words(phase, phase_words, 11)
        self.assertEqual(device, phase_device)
        mismatches = [cases[i] for i in range(len(cases))
                      if observed[i * 11 + 7] != observed[i * 11 + 10]]
        self.assertTrue(mismatches, "single-FP32 carrier did not change any reachable phase gate")
        example = (2, raster.float_bits(224.0), 0, raster.float_bits(0.0),
                   raster.float_bits(-180.0), 24805, 18, 0)
        index = cases.index(example)
        self.assertEqual((observed[index * 11 + 10], observed[index * 11 + 7]), (0, 11))

    def test_famicom_carrier_ratio_phase_and_gates(self):
        """Check the SFC carrier ratios against independent phase and gate values."""
        profiles = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(
            encoding="utf-8"))["profiles"]
        modes = next(profile for profile in profiles if profile["name"] == "sfc")["modes"]
        content = timing_texture.famicom_phase_source()
        directory = vulkan_compute.CACHE / ("famicom-phase-" + hashlib.sha256(
            content.encode("utf-8")).hexdigest())
        timing_texture.cache_text(directory / "famicom-phase-test.inc", content)
        shader = vulkan_compute.compile_shader(
            Path("integration") / "reference-famicom-phase.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include", directory])
        cases = [(mode, sample) for mode in (1, 2, 3, 4) for sample in (24804, 24806)]
        words = [value for mode, sample in cases
                 for value in (mode, raster.float_bits(224.0), 0, raster.float_bits(0.0),
                               raster.float_bits(-180.0), sample, 18, 0, 0, 0, 0)]
        actual, _ = raster.dispatch_words(shader, words, 11)
        for index, (mode, sample) in enumerate(cases):
            numerator, denominator = modes[mode - 1]["pixel_clock_multiplier"]
            carrier = Fraction(denominator, numerator)
            offset = raster.float_from_bits(raster.float_bits((-60.0 if mode == 1 else -75.0) / 360.0))
            expected = (Fraction(1, 2) + sample * carrier + Fraction.from_float(offset)) % 1
            phase = raster.float_from_bits(actual[index * 11 + 9])
            with self.subTest(mode=mode, sample=sample):
                self.assertAlmostEqual(phase, float(expected), delta=1e-6)
                self.assertEqual(actual[index * 11 + 10], int(expected * 12 + Fraction(1, 10000)) % 12)

    def test_famicom_integer_gate_rational_oracle(self):
        """Check bounded integer Famicom phase and waveform decisions against exact ratios."""
        profiles = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(
            encoding="utf-8"))["profiles"]
        modes = next(profile for profile in profiles if profile["name"] == "sfc")["modes"]
        self.assertEqual([mode["initial_phase_degrees"] for mode in modes], [0, 0, 0, 0])
        shader = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "famicom-integer-gate.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"])
        raster.require_no_fp64(shader)
        assembly = vulkan_compute.run_checked(
            [str(vulkan_compute.tool("spirv-dis")), str(shader)]).stdout.decode("utf-8")
        self.assertNotRegex(assembly, r"\b(?:OpCapability\s+Int64|OpTypeInt\s+64)\b")
        examined = 0
        phase_values, waveform_states = set(), set()
        for mode, profile in enumerate(modes, 1):
            pixel_numerator, pixel_denominator = profile["pixel_clock_multiplier"]
            carrier = Fraction(pixel_denominator, pixel_numerator)
            for height in (224, 448):
                scan = ("interlaced" if height > profile["raster"]["interlace_height_threshold"]
                        else "progressive")
                clocks = profile["field_clocks"][scan]
                self.assertEqual((clocks["even"] + clocks["odd"]) % pixel_numerator, 0)
                for field in (0, 1):
                    first_odd = (profile["first_field"] == "odd") != bool(field)
                    for frame in (0, 1, 0xfffffffe, 0xffffffff):
                        elapsed = (frame // 2) * (clocks["even"] + clocks["odd"])
                        if frame % 2:
                            elapsed += clocks["odd" if first_odd else "even"]
                        odd = bool((frame + int(profile["first_field"] == "odd") + field) % 2)
                        raster_data = profile["raster"]
                        top = raster_data["vertical_sync_lines"] + raster_data["vertical_back_porch_lines"]
                        blank = raster_data["horizontal_sync_cycles"] + raster_data["horizontal_back_porch_cycles"]
                        offsets = range(-180, 181) if frame < 2 else (-180, -91, 0, 90, 180)
                        for debug_pal in ((0, 1) if mode == 1 else (0,)):
                            pal = mode != 1 or bool(debug_pal)
                            words, expected, cases = [], [], []
                            for line in (top, top + 1):
                                adjustment = sum(
                                    item["clocks"] - profile["clocks_per_line"]
                                    for item in profile.get("line_overrides", [])
                                    if item["scan"] == scan and item["field"] == ("odd" if odd else "even")
                                    and line >= item["line"])
                                start = line * profile["clocks_per_line"] + adjustment + blank
                                for offset in offsets:
                                    for column in range(24):
                                        sample = start + column
                                        phase = ((elapsed + sample) * carrier
                                                 + Fraction(offset - (75 if pal else 60), 360)) % 1
                                        if pal and line % 2:
                                            phase = (-phase) % 1
                                        degrees = phase * 360
                                        self.assertEqual(degrees.denominator, 1)
                                        gate = int(phase * 12)
                                        color = examined % 16
                                        emphasis = (examined // 16) % 8
                                        high = (color + gate) % 12 < 6
                                        emph = color < 14 and any(
                                            (emphasis & bit) and (gate + shift) % 12 < 6
                                            for bit, shift in ((1, 12), (2, 4), (4, 8)))
                                        words.extend((mode, raster.float_bits(float(height)), frame, field,
                                                      offset & 0xffffffff, sample, line, debug_pal,
                                                      color | (emphasis << 4), 0, 0, 0))
                                        expected.append((int(degrees), gate, int(high) | (int(emph) << 1)))
                                        phase_values.add(int(degrees))
                                        waveform_states.add((color, emphasis, gate))
                                        cases.append((mode, height, frame, field, offset, sample,
                                                      line, debug_pal, color, emphasis))
                                        examined += 1
                            actual, _ = raster.dispatch_words(shader, words, 12)
                            for index, result in enumerate(expected):
                                self.assertEqual(tuple(actual[index * 12 + 9:index * 12 + 12]), result,
                                                 str(cases[index]))
        self.assertGreater(examined, 600000)
        self.assertEqual(len(phase_values), 360)
        self.assertEqual(len(waveform_states), 16 * 8 * 12)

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

    def test_famicom_production_initial_phase_gates(self):
        """Check shipped Famicom gates with the production 32-bit initial phase."""
        profiles = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(
            encoding="utf-8"))["profiles"][0]["modes"]
        cases, _ = field_phase.profile_cases()
        selected = [
            replace(case, height=448 if case.label.endswith("/interlaced") else 224,
                    phase_zero=float(offset))
            for case in cases
            if case.mode in (1, 2, 3, 4) and case.frame in (0, 1, 3, 0xFFFFFFFF)
            for offset in (-180, -91, -1, 0, 1, 90, 179, 180)
        ]
        results, device = field_phase.compare(
            selected, generated_profiles=True, production_api=True)
        content = timing_texture.famicom_phase_source()
        directory = vulkan_compute.CACHE / ("famicom-phase-" + hashlib.sha256(
            content.encode("utf-8")).hexdigest())
        timing_texture.cache_text(directory / "famicom-phase-test.inc", content)
        shader = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "famicom-phase-gate-pair.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include", directory])
        words = []
        for item in results:
            case = item["case"]
            profile = profiles[case.mode - 1]
            top = profile["raster"]["vertical_sync_lines"] + profile["raster"]["vertical_back_porch_lines"]
            blank = profile["raster"]["horizontal_sync_cycles"] + profile["raster"]["horizontal_back_porch_cycles"]
            for line in (top, top + 1):
                for column in range(24):
                    sample = line * profile["clocks_per_line"] + blank + column
                    for pal in ((0, 1) if case.mode == 1 else (1,)):
                        words.extend((case.mode, sample, line, pal, item["fp64"], item["limbs"],
                                      0, 0, 0, 0))
        actual, gate_device = raster.dispatch_words(shader, words, 10)
        self.assertEqual(device, gate_device)
        differences = [
            (words[index:index + 6], actual[index + 8:index + 10])
            for index in range(0, len(words), 10)
            if actual[index + 8] != actual[index + 9]
        ]
        self.assertEqual(differences, [], f"Famicom gate differences: {differences[:5]}")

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
        mismatches = []
        for index, case in enumerate(cases):
            offset = raster.float_from_bits(case[4])
            if not (-180.0 <= offset <= 180.0 and offset == math.floor(offset)):
                continue
            if actual[index * 11 + 10] != proposed[index * 11 + 10]:
                mismatches.append((case, actual[index * 11 + 10], proposed[index * 11 + 10]))
        self.assertEqual(mismatches, [], f"gate mismatches ({len(mismatches)}): {mismatches[:5]}")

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
                 for word in (mode, height, frame, field, subframes, 0, 0)]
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
            (1, raster.float_bits(0.0), 0, raster.float_bits(0.0), 1),
            (1, raster.float_bits(240.0), 0, raster.float_bits(0.0), 0),
            (1, raster.float_bits(float("inf")), 0, raster.float_bits(0.0), 1),
        )
        words = [word for mode, height, frame, field, subframes in cases
                 for word in (mode, height, frame, field, subframes, 0, 0)]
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

    def test_field_rate_precomputed_lookup(self):
        """Check all documented field states and supported shader-subframe counts."""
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
                    for frame in (0, 1):
                        for field in (0.0, 1.0):
                            for subframes in range(1, 17):
                                cases.append((mode_index, raster.float_bits(float(height)), frame,
                                              raster.float_bits(field), subframes))
        words = [word for case in cases for word in (*case, 0, 0)]
        reference = vulkan_compute.compile_shader(
            Path("integration") / "reference-profile-field-rate.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"])
        candidate = vulkan_compute.compile_shader(
            Path("unit") / "profile-field-rate.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"])
        raster.require_no_fp64(candidate)
        actual, device = raster.dispatch_words(reference, words, 7)
        proposed, other = raster.dispatch_words(candidate, words, 7)
        self.assertEqual(device, other)
        modes = [mode for profile in profiles for mode in profile["modes"]]
        covered = set()
        for index, (mode, height, frame, field, subframes) in enumerate(cases):
            profile = modes[mode - 1]
            threshold = profile["raster"].get("interlace_height_threshold")
            scan = ("interlaced" if threshold is not None
                    and raster.float_from_bits(height) > threshold else "progressive")
            odd = (frame + int(profile["first_field"] == "odd")
                   + int(raster.float_from_bits(field) > 0.5)) % 2
            clocks = profile["field_clocks"][scan]["odd" if odd else "even"]
            covered.add((mode, clocks, subframes))
            pixel_clock = float(width.profiles()[mode][0])
            rate = float(Fraction.from_float(pixel_clock) / clocks)
            expected = raster.float_bits(float(Fraction.from_float(rate) * subframes))
            self.assertEqual(actual[index * 7 + 5], expected, f"production case {index}")
            self.assertEqual(proposed[index * 7 + 6], expected, f"production lookup case {index}")
        expected_coverage = {(mode, clocks, subframes)
                             for mode, profile in enumerate(modes, 1)
                             for scan in profile["field_clocks"].values()
                             for clocks in scan.values() for subframes in range(1, 17)}
        self.assertEqual(covered, expected_coverage)
        for subframes, rate in ((1, 50.0), (2, 100.0)):
            case = (8, raster.float_bits(288.0), 0, raster.float_bits(0.0), subframes)
            self.assertEqual(actual[cases.index(case) * 7 + 5], raster.float_bits(rate))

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
                 for word in (mode, height, frame, field, subframes, 0, 0)]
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
        control = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-profile-field-rate-float.comp",
            [raster.EXPERIMENT_SHADERCASES / "integration",
             raster.ROOT / "tests" / "experiments" / "shadercases" / "unit",
             field_rate.generated_profile_include()],
        )
        raster.require_no_fp64(candidate)
        raster.require_no_fp64(control)
        actual, device = raster.dispatch_words(reference, words, 7)
        proposed, other = raster.dispatch_words(candidate, words, 7)
        narrowed, control_device = raster.dispatch_words(control, words, 7)
        self.assertEqual(device, other)
        self.assertEqual(device, control_device)
        mismatches = []
        control_mismatches = []
        reordered_mismatches = []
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
            if narrowed[index * 7 + 5] != expected:
                control_mismatches.append((case, expected, narrowed[index * 7 + 5]))
            if narrowed[index * 7 + 6] != expected:
                reordered_mismatches.append((case, expected, narrowed[index * 7 + 6]))
        self.assertEqual(mismatches, [], f"realized-preset mismatches: {mismatches[:5]}")
        self.assertTrue(control_mismatches, "The FP32 field-rate control found no counterexample")
        self.assertTrue(reordered_mismatches, "The reordered field-rate control found no counterexample")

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

    def test_field_rate_framev_and_phosphor_consumers(self):
        """Check field-rate substitutions through the production caller calculations."""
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
                    for frame in (0, 1):
                        for field in (0.0, 1.0):
                            for total in (1, 2, 3, 4):
                                cases.append((mode_index, mode, height, frame, field, total))
        words = []
        for mode, _, height, frame, field, total in cases:
            for subframes in (1, total):
                words.extend((mode, raster.float_bits(float(height)), frame,
                              raster.float_bits(field), subframes, 0, 0))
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
        lookup = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-field-rate-lookup.comp",
            [field_rate.generated_profile_include(), field_rate.generated_lookup_include()])
        raster.require_no_fp64(candidate)
        raster.require_no_fp64(lookup)
        actual, device = raster.dispatch_words(reference, words, 7)
        proposed, other = raster.dispatch_words(candidate, words, 7)
        precomputed, lookup_device = raster.dispatch_words(lookup, words, 7)
        self.assertIn("Vulkan GPU", device)
        self.assertEqual(device, other)
        self.assertEqual(device, lookup_device)

        inputs = []
        expected = []
        for index, (mode_index, mode, height, frame, field, total) in enumerate(cases):
            rates = (actual[index * 14 + 5], actual[index * 14 + 12],
                     proposed[index * 14 + 5], proposed[index * 14 + 12])
            self.assertEqual(rates[:2], rates[2:], f"field-rate case {cases[index]}")
            lookup_rates = (precomputed[index * 14 + 5], precomputed[index * 14 + 12])
            self.assertEqual(rates[:2], lookup_rates, f"field-rate lookup case {cases[index]}")
            rates = (*rates[:2], *lookup_rates)
            threshold = mode["raster"].get("interlace_height_threshold")
            interlaced = threshold is not None and height > threshold
            scan = "interlaced" if interlaced else "progressive"
            parity = "odd" if (frame + int(mode["first_field"] == "odd") + int(field > 0.5)) % 2 else "even"
            clocks = mode["field_clocks"][scan][parity]
            pixel_clock = float(width.profiles()[mode_index][0])
            rate = float(Fraction.from_float(pixel_clock) / Fraction(str(clocks)))
            self.assertEqual(rates[:2], (raster.float_bits(rate),
                                        raster.float_bits(float(Fraction.from_float(rate) * total))))
            field_height = float(mode["field_lines"][scan][parity])
            full_height = (sum(mode["field_lines"]["interlaced"].values())
                           if interlaced else field_height)
            for refresh in (0.0, 1.0, 2.0):
                for current in sorted({0, 1, total - 1, total}):
                    inputs.extend((*rates, raster.float_bits(field_height), raster.float_bits(full_height),
                                   raster.float_bits(float(interlaced)), raster.float_bits(float(parity == "odd")),
                                   raster.float_bits(refresh), total, current, *([0] * 18)))
                    effective = refresh > 1.5 or (refresh > 0.5 and raster.float_from_bits(rates[0]) <= 55.0)
                    offset = current if interlaced and total > 1 and effective else 0
                    tau = tuple(raster.float_bits(raster.float_from_bits(rates[1]) * factor)
                                for factor in (0.25, 0.5, 1.0))
                    expected.append((raster.float_bits(float(effective)), raster.float_bits(float(offset)), tau))
        shader = vulkan_compute.compile_shader(
            Path("integration") / "field-rate-callers.comp", [raster.ROOT / "shaders" / "include"])
        raster.require_no_fp64(shader)
        results, caller_device = raster.dispatch_words(shader, inputs, 29)
        self.assertEqual(device, caller_device)
        self.assertGreater(len(expected), len(cases) * 3)
        for index, (effective, offset, tau) in enumerate(expected):
            output = results[index * 29 + 11:index * 29 + 20]
            self.assertEqual(output, results[index * 29 + 20:index * 29 + 29], f"caller case {index}")
            self.assertEqual(output[:2], [effective, offset], f"FrameV case {index}")
            self.assertEqual(output[3:6], list(tau), f"phosphor case {index}")
            self.assertTrue(all(math.isfinite(raster.float_from_bits(value))
                                for value in (output[2], *output[6:])), f"nonfinite output in case {index}")

    def test_noise_iq_half_width(self):
        """Check unclamped IQ width scaling in shipped noise-frame callers."""
        cases = []
        root = raster.ROOT / "presetdata"
        for case in _all_preset_presentation_cases():
            preset = json.loads((root / "input" / case[0]).read_text(encoding="utf-8"))
            pipelines = [json.loads((root / "pipelines" / name).read_text(encoding="utf-8"))
                         for name in preset["pipelines"]]
            if not any("noise-txrx-iq" in pipeline.get("shaders", {}).values()
                       for pipeline in pipelines):
                continue
            input_width = width.oracle(width.Case(case[8], raster.float_bits(32.0), 0, False, 0))
            adjusted = raster.float_from_bits(raster.float_bits(input_width))
            expected = raster.double_bits(float(Fraction.from_float(adjusted) / 2))
            cases.append((0, case[8], raster.float_bits(float(case[3][1])), expected, case[0]))
        self.assertTrue(cases)
        realized_count = len(cases)
        low = raster.double_bits(1.0)
        high = raster.double_bits(float(2**31))
        rng = random.Random(42034)
        widths = {bits + offset for value in (1.0, 2.0, float(2**31))
                  for bits in (raster.double_bits(value),) for offset in (-1, 0, 1)
                  if low <= bits + offset <= high}
        widths.update(rng.randrange(low, high + 1) for _ in range(4096))
        for bits in sorted(widths):
            value = struct.unpack("<d", struct.pack("<Q", bits))[0]
            expected = raster.double_bits(float(Fraction.from_float(value) / 2))
            cases.append((1, bits & 0xffffffff, bits >> 32, expected, hex(bits)))
        words = [word for kind, first, second, _, _ in cases
                 for word in (kind, first, second, 0, 0, 0, 0)]
        reference = vulkan_compute.compile_shader(
            Path("integration") / "reference-noise-iq-width.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"])
        candidate = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-noise-iq-width.comp",
            [raster.EXPERIMENT_SHADERCASES / "integration", width.generated_width_include()])
        raster.require_no_fp64(candidate)
        actual, device = raster.dispatch_words(reference, words, 7)
        proposed, other = raster.dispatch_words(candidate, words, 7)
        self.assertIn("Vulkan GPU", device)
        self.assertEqual(device, other)
        for index, (_, mode, _, expected, label) in enumerate(cases):
            offset = index * 7
            reference_bits = actual[offset + 3] | actual[offset + 4] << 32
            candidate_bits = proposed[offset + 3] | proposed[offset + 4] << 32
            self.assertEqual((reference_bits, candidate_bits), (expected, expected),
                             f"IQ width case {label}")
            narrowed_bits = actual[offset + 5] | actual[offset + 6] << 32
            if index < realized_count:
                self.assertEqual(narrowed_bits, expected, f"adjusted IQ width case {label}, mode {mode}")
        invalid = [raster.double_bits(value) for value in (0.0, -1.0, float("inf"), float("nan"))]
        invalid.extend((low - 1, high + 1))
        invalid_words = [word for bits in invalid
                         for word in (1, bits & 0xffffffff, bits >> 32, 0, 0, 0, 0)]
        invalid_words.extend((0, 0xffffffff, raster.float_bits(240.0), 0, 0, 0, 0))
        rejected, reject_device = raster.dispatch_words(candidate, invalid_words, 7)
        self.assertEqual(device, reject_device)
        for index in range(len(invalid) + 1):
            self.assertEqual(rejected[index * 7 + 3:index * 7 + 5], [0xffffffff, 0xffffffff])

    def test_ycc_frame_delta_for_catalog_and_invalid_modes(self):
        """Fixed SD filters use a half ratio and invalid profiles remain invalid."""
        modes = [-1, *range(len(width.profiles())), len(width.profiles())]
        words = [word for mode in modes for word in (mode & 0xffffffff, 0, 0, 0)]
        shader = vulkan_compute.compile_shader(
            Path("integration") / "display-ycc-frame-delta.comp",
            [_generated_presentation_include(), vulkan_compute.generate_timing_include(),
             presentation_filter._filter_taps(), raster.ROOT / "shaders" / "include"],
        )
        actual, _ = raster.dispatch_words(shader, words, 4)
        for index, mode in enumerate(modes):
            ydelta, cdelta, input_width = (
                raster.float_from_bits(value) for value in actual[index * 4 + 1:index * 4 + 4])
            if 0 <= mode < len(width.profiles()):
                self.assertEqual((ydelta, cdelta), (0.5, 0.5), f"mode {mode}")
                self.assertTrue(math.isfinite(input_width) and input_width >= 1.0)
            else:
                self.assertTrue(math.isnan(ydelta) and math.isnan(cdelta) and math.isnan(input_width))

    def test_display_delta_priority_controls(self):
        """Compare production Delta with direct float and algebraic controls."""
        preset_cases = _all_preset_presentation_cases()
        minimum, maximum, step = _vga_rate_parameters()
        ticks = (maximum - minimum) / step
        if ticks.denominator != 1:
            raise ValueError("Unsupported VGA sample-rate range")
        selected = {}
        for case in preset_cases:
            vga = case[1] == "disp/crt-rgb-vga.json"
            selected.setdefault((case[8], vga), case[3][1])
        selected[(0, False)] = 240
        selected[(0, True)] = 240
        cases = []
        for (mode, vga), height in sorted(selected.items()):
            rates = (float(minimum + tick * step) for tick in range(ticks.numerator + 1)) if vga else (16.0,)
            cases.extend((mode, float(height), rate, vga) for rate in rates)
        self.assertTrue(any(vga for _, _, _, vga in cases))
        words = [word for mode, height, rate, vga in cases
                 for word in (mode, raster.float_bits(height), raster.float_bits(rate), int(vga),
                              *([0] * 12))]
        shader = vulkan_compute.compile_shader(
            Path("integration") / "reference-display-delta.comp",
            [_generated_presentation_include(), vulkan_compute.generate_timing_include(),
             presentation_filter._filter_taps(), raster.ROOT / "shaders" / "include"],
        )
        results, device = raster.dispatch_words(shader, words, 16)
        self.assertIn("Vulkan GPU", device)
        sd_cases = [(index, case) for index, case in enumerate(cases) if not case[3]]
        delta_shader = vulkan_compute.compile_shader(
            Path("integration") / "pseudo64-sd-delta.comp",
            [raster.EXPERIMENT_SHADERCASES / "integration"],
        )
        raster.require_no_fp64(delta_shader)
        delta_words = [word for _, (mode, _, _, _) in sd_cases for word in (mode, 0)]
        delta_results, delta_device = raster.dispatch_words(delta_shader, delta_words, 2)
        self.assertEqual(device, delta_device)
        vga_cases = [(index, case) for index, case in enumerate(cases) if case[3]]
        vga_words = []
        for case_index, case in vga_cases:
            reference = results[case_index * 16:case_index * 16 + 16]
            nominal = width.decode_double(reference, 7)
            self.assertEqual(nominal, int(nominal), f"nonintegral VGA nominal width: {case}")
            self.assertGreaterEqual(nominal, 1)
            self.assertLess(nominal, 1 << 24)
            vga_words.extend((*reference[9:11], int(nominal), 0))
        vga_shader = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-vga-delta.comp",
            [raster.EXPERIMENT_SHADERCASES / "integration",
             width.generated_width_include(), geometry.generated_geometry_include()],
        )
        raster.require_no_fp64(vga_shader)
        vga_results, vga_device = raster.dispatch_words(vga_shader, vga_words, 4)
        self.assertEqual(device, vga_device)
        for candidate_index, (case_index, case) in enumerate(vga_cases):
            self.assertEqual(vga_results[candidate_index * 4 + 3], results[case_index * 16 + 4],
                             f"VGA Delta mismatch: {case}")
        nominals = sorted({vga_words[index + 2] for index in range(0, len(vga_words), 4)})
        boundary_cases = set()
        for nominal in nominals:
            for value in (1.0, math.nextafter(1.0, math.inf), 2.0, float(nominal),
                          19285.0, math.nextafter(19285.0, 0.0)):
                boundary_cases.add((value, nominal))
            for ratio in (1.0 / nominal, 0.5, 1.0, 2.0, 8.0, 19285.0 / nominal):
                bits = raster.float_bits(ratio)
                midpoint = (raster.float_from_bits(bits) + raster.float_from_bits(bits + 1)) / 2
                width_at_midpoint = midpoint * nominal
                for value in (math.nextafter(width_at_midpoint, 0.0), width_at_midpoint,
                              math.nextafter(width_at_midpoint, math.inf)):
                    if 1.0 <= value <= 19285.0:
                        boundary_cases.add((value, nominal))
        boundary_cases = sorted(boundary_cases)
        boundary_words = [word for value, nominal in boundary_cases
                          for bits in (raster.double_bits(value),)
                          for word in (bits & 0xffffffff, bits >> 32, nominal, 0)]
        boundary_results, boundary_device = raster.dispatch_words(vga_shader, boundary_words, 4)
        self.assertEqual(device, boundary_device)
        for index, (value, nominal) in enumerate(boundary_cases):
            ratio = float(Fraction.from_float(value) / nominal)
            self.assertEqual(boundary_results[index * 4 + 3], raster.float_bits(ratio),
                             f"VGA midpoint Delta mismatch: {(value, nominal)}")
        for half_index, (case_index, case) in enumerate(sd_cases):
            reference = results[case_index * 16:case_index * 16 + 16]
            self.assertEqual(delta_results[half_index * 2 + 1], reference[4], f"SD Delta mismatch: {case}")
        geometry_shader = vulkan_compute.compile_shader(
            Path("integration") / "adjusted-width.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"],
        )
        geometry_cases = sorted({(mode, raster.float_bits(rate if vga else 16.0))
                                 for mode, _, rate, vga in cases})
        geometry_words = [word for mode, rate in geometry_cases for word in (mode, rate, 0, 0)]
        geometry_results, geometry_device = raster.dispatch_words(geometry_shader, geometry_words, 4)
        self.assertEqual(device, geometry_device)
        adjusted = {case: raster.float_from_bits(geometry_results[index * 4 + 2])
                    for index, case in enumerate(geometry_cases)}
        narrowed_mismatches = {False: [], True: []}
        fitting_vga_mismatches = []
        simplified_mismatches = []
        for index, (mode, height, rate, vga) in enumerate(cases):
            output = results[index * 16:index * 16 + 16]
            input_width = width.decode_double(output, 7)
            output_width = width.decode_double(output, 9)
            expected_input = (raster.float_from_bits(width.profiles()[mode][1]) if vga
                              else raster.float_from_bits(raster.float_bits(width.oracle(
                                  width.Case(mode, raster.float_bits(32.0), 0, False, 0)))))
            expected_output = adjusted[(mode, raster.float_bits(rate if vga else 16.0))]
            self.assertEqual((input_width, output_width), (expected_input, expected_output))
            expected = raster.float_bits(float(Fraction.from_float(output_width)
                                               / Fraction.from_float(max(input_width, 1.0))))
            self.assertEqual(output[4], expected, f"Delta mismatch: {cases[index]}")
            self.assertEqual(output[6], expected, f"corrected Delta mismatch: {cases[index]}")
            if not vga:
                self.assertEqual(output[4], raster.float_bits(0.5), f"SD half mismatch: {cases[index]}")
            if output[4] != output[5]:
                narrowed_mismatches[vga].append((cases[index], output[4], output[5]))
                if vga and mode != 0 and output_width <= 2048.0:
                    fitting_vga_mismatches.append(cases[index])
            if vga and output[4] != output[15]:
                simplified_mismatches.append((cases[index], output[4], output[15]))
        self.assertTrue(narrowed_mismatches[False], "Expected SD direct-division rounding controls")
        self.assertTrue(narrowed_mismatches[True], "The VGA direct-float control found no counterexample")
        self.assertTrue(fitting_vga_mismatches, "No fitted VGA direct-division counterexample")
        self.assertTrue(simplified_mismatches, "The VGA algebraic float control found no counterexample")

    def test_profile_presentation_dispatch_and_fallback(self):
        """Check generated fast and fallback decisions against profile clock data."""
        profiles = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(
            encoding="utf-8"))["profiles"]
        modes = [mode for profile in profiles for mode in profile["modes"]]
        records = []
        expected = []
        for mode_index, mode in enumerate(modes, 1):
            nominal = mode["clocks_per_line"]
            threshold = mode["raster"].get("interlace_height_threshold")
            scans = [("progressive", threshold or 240)]
            if threshold is not None:
                scans.append(("interlaced", threshold + 1))
            for scan, height in scans:
                for frame in (0, 1):
                    odd = (frame + int(mode["first_field"] == "odd")) % 2
                    parity = "odd" if odd else "even"
                    fields = mode["field_lines"].get(scan, mode["field_lines"]["progressive"])
                    count = math.ceil(fields[parity])
                    pair = mode.get("line_clocks", {"odd": nominal, "even": nominal})
                    clocks = [pair["odd" if line % 2 == 0 else "even"] for line in range(count)]
                    lines = {0, count - 1}
                    for override in mode.get("line_overrides", []):
                        if override["scan"] == scan and override["field"] == parity:
                            clocks[override["line"] - 1] = override["clocks"]
                            lines.update((override["line"] - 1, override["line"]))
                    cumulative = [0]
                    for clock in clocks:
                        cumulative.append(cumulative[-1] + clock)
                    output_width = nominal * 0.75 + 0.125
                    for base_width in (nominal, nominal + 1):
                        boundaries = [math.ceil(Fraction(clock * base_width, nominal))
                                      for clock in cumulative]
                        for field_height in (count, count - 1):
                            required = max(math.ceil(Fraction(boundaries[line + 1] - boundaries[line])
                                                     * Fraction.from_float(output_width) / base_width)
                                           for line in range(field_height))
                            for texture_width in (required - 1, required):
                                for line in sorted(lines):
                                    records.append((mode_index, raster.float_bits(float(height)), frame,
                                                    raster.float_bits(0.0), raster.float_bits(float(line)),
                                                    raster.float_bits(output_width), raster.float_bits(float(base_width)),
                                                    raster.float_bits(float(field_height)),
                                                    raster.float_bits(float(texture_width)),
                                                    raster.float_bits(float(count)), 0, 0, 0))
                                    expected.append((raster.float_bits(float(boundaries[line])),
                                                     raster.float_bits(float(boundaries[line + 1] - boundaries[line])),
                                                     int(texture_width >= required)))
        self.assertTrue(records)
        shader = vulkan_compute.compile_shader(
            Path("integration") / "profile-presentation-contract.comp",
            [_generated_presentation_include(), raster.ROOT / "shaders" / "include"])
        raster.require_no_fp64(shader)
        actual, _ = raster.dispatch_words(shader, [word for record in records for word in record], 13)
        for index, record in enumerate(records):
            self.assertEqual(tuple(actual[index * 13 + 10:index * 13 + 13]), expected[index], record)

        invalid = (
            (-1, 240.0, 512.0, 1364.0, 1.0, 2.0, True),
            (1, float("nan"), 512.0, 1364.0, 1.0, 2.0, True),
            (1, 240.0, 0.0, 1364.0, 1.0, 2.0, False),
            (1, 240.0, 512.0, 1364.25, 1.0, 2.0, False),
            (1, 240.0, 512.0, 1364.0, 1.0, 0.0, False),
        )
        words = [word for mode, height, output_width, base_width, field_height, texture_height, _ in invalid
                 for word in (mode & 0xffffffff, raster.float_bits(height), 0, raster.float_bits(0.0),
                              raster.float_bits(0.0), raster.float_bits(output_width),
                              raster.float_bits(base_width), raster.float_bits(field_height),
                              raster.float_bits(2048.0), raster.float_bits(texture_height), 0, 0, 0)]
        actual, _ = raster.dispatch_words(shader, words, 13)
        for index, case in enumerate(invalid):
            self.assertEqual(actual[index * 13 + 12], 0, case)
            if case[-1]:
                self.assertTrue(math.isnan(raster.float_from_bits(actual[index * 13 + 10])), case)
                self.assertTrue(math.isnan(raster.float_from_bits(actual[index * 13 + 11])), case)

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
                rates = {0.0, 50.0, 100.0, 200.0, 250.0, *_vga_boundary_rates(case, modes)}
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

    def test_vga_presentation_float_fit_boundaries(self):
        """Check direct FP32 fitting at actual preset transitions and adjacent rates."""
        profiles = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(
            encoding="utf-8"))["profiles"]
        modes = [mode for profile in profiles for mode in profile["modes"]]
        fields = {}
        for case in _all_preset_presentation_cases():
            if case[1] == "disp/crt-rgb-vga.json":
                for frame in (0, 1):
                    for field in (0.0, 1.0):
                        fields.setdefault((case[0], case[8], case[3][1], case[10], frame, field), case)
        self.assertTrue(fields)
        reference = vulkan_compute.compile_shader(
            Path("integration") / "reference-profile-presentation.comp",
            [_generated_presentation_include(), vulkan_compute.generate_timing_include(),
             raster.ROOT / "shaders" / "include"])
        bounds = {key: [raster.float_bits(0.001), raster.float_bits(250.0)] for key in fields}
        while any(low < high for low, high in bounds.values()):
            pending = [(key, (low + high) // 2) for key, (low, high) in bounds.items() if low < high]
            search_words = [word for (_, mode, height, texture, frame, field), rate in pending
                            for word in (mode, raster.float_bits(float(height)), frame,
                                         raster.float_bits(field), raster.float_bits(float(texture[0])),
                                         raster.float_bits(float(texture[1])), rate, 1, 0)]
            decisions, _ = raster.dispatch_words(reference, search_words, 9)
            for index, (key, rate) in enumerate(pending):
                if decisions[index * 9 + 8]:
                    bounds[key][0] = rate + 1
                else:
                    bounds[key][1] = rate
        cases = {}
        for (preset, mode, height, texture, frame, field), case in fields.items():
            low = bounds[(preset, mode, height, texture, frame, field)][0]
            for rate_bits in range(low - 4, low + 5):
                record = (mode, raster.float_bits(float(height)), frame, raster.float_bits(field),
                          raster.float_bits(float(texture[0])), raster.float_bits(float(texture[1])),
                          rate_bits, 1)
                cases.setdefault(record, (preset, case[3], raster.float_from_bits(rate_bits)))
        words = [value for record in cases for value in (*record, 0)]
        control = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-profile-presentation-float.comp",
            [width.generated_width_include(), geometry.generated_geometry_include()])
        raster.require_no_fp64(control)
        actual, device = raster.dispatch_words(reference, words, 9)
        self.assertTrue(all(actual[index * 9 + 8] in (0, 1) for index in range(len(cases))))
        control_words = list(words)
        for index in range(len(cases)):
            control_words[index * 9 + 8] = actual[index * 9 + 7]
        narrowed, other = raster.dispatch_words(control, control_words, 9)
        self.assertEqual(device, other)
        mismatches, rearranged_mismatches = [], []
        for index, (record, label) in enumerate(cases.items()):
            mode, height, frame, field, tw, th, rate, _ = record
            expected = _profile_presentation_oracle(
                mode, raster.float_from_bits(height), frame, raster.float_from_bits(field),
                (raster.float_from_bits(tw), raster.float_from_bits(th)),
                raster.float_from_bits(rate), modes, True,
                raster.float_from_bits(actual[index * 9 + 7]))
            self.assertEqual(actual[index * 9 + 8], expected, f"production fit differs: {label}, {record}")
            if narrowed[index * 9 + 8] != expected:
                mismatches.append((label, record, expected, narrowed[index * 9 + 8]))
            if narrowed[index * 9 + 7] != expected:
                rearranged_mismatches.append((label, record, expected, narrowed[index * 9 + 7]))
        print(f"\nAdjusted VGA fit audit: {len(cases)} cases, {len(mismatches)} direct and "
              f"{len(rearranged_mismatches)} rearranged FP32 mismatches")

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
        for ycc, source_size in families:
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
                                    for rate in (0.0, 250.0, *_vga_boundary_rates(case, modes)))
                for case in selected:
                    if ("crt-rgb-" not in case[1]) != ycc or case[12] != source_size:
                        continue
                    parameters = case[11]
                    if ycc:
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
                    ycc, candidate, _generated_presentation_include())
            actual, device = vulkan_compute.execute_fragments(
                vertex, producer, shaders[False], data, rows=len(records) // 11,
                buffer_words=len(words), source_size=source_size)
            proposed, other = vulkan_compute.execute_fragments(
                vertex, producer, shaders[True], data, rows=len(records) // 11,
                buffer_words=len(words), source_size=source_size)
            sampling_reference = presentation_filter.compile_filter(
                ycc, False, _generated_presentation_include(), reference_sampling=True)
            previous, sampling_device = vulkan_compute.execute_fragments(
                vertex, producer, sampling_reference, data, rows=len(records) // 11,
                buffer_words=len(words), source_size=source_size)
            self.assertEqual(device, other)
            self.assertEqual(device, sampling_device)
            self.assertEqual(actual, previous, "display sampling changed full-filter pixels")
            actual_pixels = list(struct.iter_unpack("<4I", actual))
            proposed_pixels = list(struct.iter_unpack("<4I", proposed))
            mismatches = [(records[i][0], actual_pixels[i], proposed_pixels[i])
                          for i in range(len(records)) if actual_pixels[i] != proposed_pixels[i]]
            self.assertEqual(mismatches[:5], [], f"full-filter mismatches: {len(mismatches)}")
            if not ycc and all(not record[-1] for _, record, _ in records):
                delta_shader = presentation_filter.compile_filter(
                    ycc, False, _generated_presentation_include(), fixed_delta=True)
                delta_output, delta_device = vulkan_compute.execute_fragments(
                    vertex, producer, delta_shader, data, rows=len(records) // 11,
                    buffer_words=len(words), source_size=source_size)
                self.assertEqual(device, delta_device)
                delta_pixels = list(struct.iter_unpack("<4I", delta_output))
                delta_mismatches = [(records[i][0], actual_pixels[i], delta_pixels[i])
                                    for i in range(len(records)) if actual_pixels[i] != delta_pixels[i]]
                self.assertEqual(delta_mismatches[:5], [],
                                 f"fixed-Delta filter mismatches: {len(delta_mismatches)}")
            magenta = (raster.float_bits(1.0), 0, raster.float_bits(1.0), raster.float_bits(1.0))
            invalid = [(records[i][0], records[i][2], pixel) for i, pixel in enumerate(actual_pixels)
                       if (pixel != magenta) != bool(records[i][2])]
            self.assertEqual(invalid[:5], [], f"unexpected texture-fit outputs: {len(invalid)}")
            self.assertGreater(len(set(actual_pixels)), 2)
            for name in {record[0] for record in records}:
                self.assertTrue(any(pixel not in ((0, 0, 0, 0), magenta)
                                    for record, pixel in zip(records, actual_pixels)
                                    if record[0] == name), name)

    def test_preset_filter_texture_states(self):
        """Exercise fit replacement across real display families and varied sampled states."""
        displays = {}
        for case in _all_preset_presentation_cases():
            if case[1] != "disp/crt-cv-sd-send.json":
                displays.setdefault(case[1], case)
        self.assertEqual(set(displays), {
            "disp/crt-cv-sd.json", "disp/crt-yc-sd.json",
            "disp/crt-rgb-sd.json", "disp/crt-rgb-vga.json",
        })
        profiles = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(
            encoding="utf-8"))["profiles"]
        modes = [mode for profile in profiles for mode in profile["modes"]]
        vertex = vulkan_compute.compile_shader(Path("integration") / "timing-texture.vert", [])
        producer = vulkan_compute.compile_shader(Path("integration") / "presentation-pattern-producer.frag", [])
        shaders = {}
        for ycc in (False, True):
            for candidate in (False, True):
                shaders[ycc, candidate] = presentation_filter.compile_filter(
                    ycc, candidate, _generated_presentation_include())
        samples = ((0, 0), (1, 1), (100, 18), (500, 100), (1000, 261), (2047, 480))
        for display, case in displays.items():
            ycc = "crt-rgb-" not in display
            vga = display == "disp/crt-rgb-vga.json"
            params = case[11]
            if ycc:
                default = tuple(params[key] for key in
                                ("DISPLAY_CUTOFF_Y", "DISPLAY_STOPBAND_Y",
                                 "DISPLAY_CUTOFF_BR", "DISPLAY_STOPBAND_BR"))
                filters = (default, (1.0, 2.0, 0.6, 1.2), (7.0, 8.0, 7.0, 8.0))
            else:
                default = (params["DISPLAY_CUTOFF"], params["DISPLAY_STOPBAND"], 0.0, 0.0)
                filters = (default, (1.0, 2.0, 0.0, 0.0), (7.0, 8.0, 0.0, 0.0))
            records = []
            for frame in (0, 1):
                for field in (0.0, 1.0):
                    self.assertTrue(_profile_presentation_oracle(
                        case[8], case[3][1], frame, field, case[10], case[9], modes, vga))
                    for filter_index, values in enumerate(filters):
                        for x, y in samples:
                            inputs = [float(case[2]), float(case[3][0]), float(case[3][1]), case[4],
                                      case[5], case[6], case[7], frame, field, case[9],
                                      *case[10], float(x), float(y), *values,
                                      params.get("USER_MONOCHROME", 0.0)]
                            words = [value if index == 7 else raster.float_bits(value)
                                     for index, value in enumerate(inputs)]
                            records.append((filter_index, tuple(words + [int(vga)])))
            count = len(records)
            while len(records) % 11:
                records.append(records[-1])
            patterns = []
            filter_signatures = []
            for pattern in range(3):
                words = [pattern] + [0] * 43 + [word for _, record in records for word in record]
                data = struct.pack(f"<{len(words)}I", *words)
                actual, device = vulkan_compute.execute_fragments(
                    vertex, producer, shaders[ycc, False], data, rows=len(records) // 11,
                    buffer_words=len(words), source_size=case[12])
                proposed, other = vulkan_compute.execute_fragments(
                    vertex, producer, shaders[ycc, True], data, rows=len(records) // 11,
                    buffer_words=len(words), source_size=case[12])
                self.assertEqual(device, other)
                pixels = list(struct.iter_unpack("<4I", actual))[:count]
                self.assertEqual(actual, proposed, f"fit replacement mismatch: {display}, pattern={pattern}")
                magenta = (raster.float_bits(1.0), 0, raster.float_bits(1.0), raster.float_bits(1.0))
                self.assertNotIn(magenta, pixels, f"unexpected texture-fit failure: {display}")
                self.assertGreater(len(set(pixels)), 2, display)
                patterns.append(tuple(pixels))
                filter_signatures.append(tuple(tuple(pixel for (index, _), pixel in zip(records, pixels)
                                                     if index == setting)
                                               for setting in range(len(filters))))
            self.assertEqual(len(set(patterns)), 3, f"texture patterns produced the same output: {display}")
            self.assertTrue(any(len(set(signatures)) > 1 for signatures in filter_signatures),
                            f"filter settings produced the same output: {display}")

    def test_profile_beam_output_width(self):
        """Check profile beam output widths against the adjusted scalar contract."""
        cases = []
        for case in _all_preset_presentation_cases():
            if case[1] == "disp/crt-cv-sd-send.json":
                continue
            vga = case[1] == "disp/crt-rgb-vga.json"
            for rate in sorted({case[9], 0.0, 250.0} if vga else {case[9]}):
                cases.append((case, 0.0 if vga else 32.0, rate))
        self.assertTrue(cases)
        legacy = list(cases[0][0])
        legacy[0], legacy[8] = "packaged-legacy-mode-0", 0
        cases.extend((tuple(legacy), working, rate)
                     for working, rate in ((32.0, 16.0), (0.0, 0.0), (0.0, 25.0)))
        words = [word for case, working, rate in cases
                 for word in (case[8], raster.float_bits(float(case[3][1])),
                              raster.float_bits(working), raster.float_bits(rate), 0)]
        reference = vulkan_compute.compile_shader(
            Path("integration") / "reference-profile-beam-width.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"])
        candidate = vulkan_compute.compile_shader(
            Path("integration") / "adjusted-width.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"])
        raster.require_no_fp64(candidate)
        actual, device = raster.dispatch_words(reference, words, 5)
        candidate_words = [word for case, working, rate in cases
                           for word in (case[8], raster.float_bits(rate if rate > 0 else working), 0, 0)]
        proposed, other = raster.dispatch_words(candidate, candidate_words, 4)
        self.assertEqual(device, other)
        for index, (case, working, rate) in enumerate(cases):
            selected = rate if rate > 0.0 else working
            clock, nominal_bits = width.profiles()[case[8]]
            nominal = raster.float_from_bits(nominal_bits)
            f32 = lambda value: raster.float_from_bits(raster.float_bits(value))
            if selected <= 0.0:
                output_width = nominal
            elif selected in (16.0, 32.0):
                output_width = f32(width.oracle(
                    width.Case(case[8], raster.float_bits(selected), 0, False, 0)))
            else:
                output_width = max(1.0, f32(f32(nominal * f32(selected * 1.0e6)) / f32(float(clock))))
            expected = raster.float_bits(output_width)
            with self.subTest(preset=case[0], mode=case[8], size=case[3], rate=rate):
                self.assertEqual(actual[index * 5 + 4], proposed[index * 4 + 2])
                if selected <= 0.0 or selected in (16.0, 32.0):
                    self.assertEqual(actual[index * 5 + 4], expected)
                else:
                    self.assertLessEqual(abs(actual[index * 5 + 4] - expected), 1)

    def test_send_beam_output_width(self):
        """Compare the timing-send beam's FP32 output width with direct demotion."""
        cases = [case for case in _all_preset_presentation_cases()
                 if case[1] == "disp/crt-cv-sd-send.json"]
        self.assertTrue(cases)
        directory = pseudo64_consumer_compilation.generated_beam_frame_include()
        words = [word for case in cases
                 for word in (case[8], raster.float_bits(float(case[3][1])), 0, 0)]
        reference = vulkan_compute.compile_shader(
            Path("integration") / "reference-beam-width.comp",
            [directory, vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"])
        candidate = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-beam-width.comp",
            [width.generated_width_include()])
        raster.require_no_fp64(candidate)
        actual, device = raster.dispatch_words(reference, words, 4)
        proposed, other = raster.dispatch_words(candidate, words, 4)
        self.assertEqual(device, other)
        for index, case in enumerate(cases):
            input_width = width.oracle(width.Case(case[8], raster.float_bits(32.0), 0, False, 0))
            expected = raster.float_bits(max(input_width * 0.5, 1.0))
            with self.subTest(preset=case[0], mode=case[8], size=case[3]):
                self.assertEqual(actual[index * 4 + 3], expected)
                self.assertEqual(proposed[index * 4 + 3], expected)

    def test_send_output_length_descriptors(self):
        """Check FP32 lengths and fitting for uniform, alternating and exceptional lines."""
        cases = (
            (262.0, 1365.0, 1.0, 1365.0, 1365.0, -1, 0, 1.0, 1, 262.0),
            (2.0, 1.0, 1.25, 1.0, 2.0, 0, 0, 2.0, 0, 4.0),
            (2.0, 1.0, 1.25, 1.0, 2.0, 0, 1, 4.0, 1, 5.0),
        )
        words = [word for height, nominal, value, odd, even, start, count, texture, _, _ in cases
                 for word in (raster.float_bits(height), raster.float_bits(nominal),
                              raster.float_bits(value), raster.float_bits(odd),
                              raster.float_bits(even), start & 0xffffffff, count,
                              raster.float_bits(texture), 0, 0)]
        shader = vulkan_compute.compile_shader(
            Path("integration") / "send-output-length.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"])
        actual, _ = raster.dispatch_words(shader, words, 10)
        for index, case in enumerate(cases):
            self.assertEqual(actual[index * 10 + 8], case[-2])
            self.assertEqual(actual[index * 10 + 9], raster.float_bits(case[-1]))

    def test_send_output_length_profile_controls(self):
        """Compare fixed-rate FP32 lengths with the profile-based storage oracle."""
        cases = _preset_profile_fields()
        self.assertTrue(cases)
        words = [word for mode, height, frame, field in cases
                 for word in (mode, raster.float_bits(float(height)), frame,
                              raster.float_bits(field), raster.float_bits(2048.0),
                              raster.float_bits(512.0), 0, 0)]
        shader = vulkan_compute.compile_shader(
            Path("integration") / "reference-send-presentation.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"])
        actual, _ = raster.dispatch_words(shader, words, 8)
        for index, ((mode, height, frame, field), preset) in enumerate(cases.items()):
            clocks, nominal = _field_clock_sum(mode, height, frame, field)
            input_width = width.oracle(width.Case(mode, raster.float_bits(32.0), 0, False, 0))
            output_width = max(input_width * 0.5, 1.0)
            product = float(Fraction(clocks) * Fraction.from_float(output_width))
            expected = max(math.ceil(float(Fraction.from_float(product) / nominal)), 1)
            self.assertEqual(actual[index * 8 + 5], raster.float_bits(expected),
                             f"profile control: {preset}, mode={mode}, height={height}")

    def test_send_fit_profile_controls(self):
        """Compare direct FP32 and P64 fit decisions at profile boundaries."""
        data = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(
            encoding="utf-8"))
        modes = [mode for profile in data["profiles"] for mode in profile["modes"]]
        cases = []
        for mode, height, frame, field in _preset_profile_fields():
            low, high = 0, 4096
            while low < high:
                middle = (low + high) // 2
                if _profile_presentation_oracle(mode, height, frame, field, (middle, 1024), 16.0, modes):
                    high = middle
                else:
                    low = middle + 1
            self.assertLess(low, 4096)
            for texture_width in (low - 1, low):
                cases.append((mode, height, frame, field, texture_width, int(texture_width == low)))
        words = [word for mode, height, frame, field, texture_width, _ in cases
                 for word in (mode, raster.float_bits(float(height)), frame, raster.float_bits(field),
                              raster.float_bits(float(texture_width)), raster.float_bits(1024.0), 0, 0)]
        shader = vulkan_compute.compile_shader(
            Path("integration") / "reference-send-presentation.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"])
        actual, _ = raster.dispatch_words(shader, words, 8)
        for index, case in enumerate(cases):
            self.assertEqual(actual[index * 8 + 6], case[-1], f"production fit: {case}")
            self.assertEqual(actual[index * 8 + 7], case[-1], f"P64 fit: {case}")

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

    def test_send_uniform_presentation_fp32(self):
        """Compare direct FP32 fitting and length for intended PCE send profiles."""
        selected = {}
        for case in _all_preset_presentation_cases():
            if case[1] == "disp/crt-cv-sd-send.json" and case[7] == 0.0:
                selected.setdefault((case[0], case[8], case[3][1]), case)
        self.assertEqual({case[8] for case in selected.values()}, {22, 23})
        self.assertEqual({case[0] for case in selected.values()},
                         {"consumer/pce-cv-send.json", "professional/pce-cv-send.json"})
        data = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(
            encoding="utf-8"))
        modes = [mode for profile in data["profiles"] for mode in profile["modes"]]
        cases = []
        for case in selected.values():
            mode = modes[case[8] - 1]
            nominal = mode["clocks_per_line"]
            lines = mode["field_lines"]["progressive"]["even"]
            self.assertEqual(mode["field_lines"]["progressive"]["odd"], lines)
            self.assertNotIn("line_clocks", mode)
            self.assertFalse(mode.get("line_overrides"))
            input_width = width.oracle(width.Case(case[8], raster.float_bits(32.0), 0, False, 0))
            output_width = max(1.0, input_width * 0.5)
            product = float(Fraction(nominal) * Fraction.from_float(output_width))
            required = math.ceil(float(Fraction.from_float(product) / nominal))
            self.assertEqual(required, 1017)
            sizes = (case[10], (required - 1, case[10][1]), (required, case[10][1]),
                     (case[10][0], lines - 1), (case[10][0], lines))
            for frame in (0, 1):
                for field in (0.0, 1.0):
                    for size in sizes:
                        cases.append((case, frame, field, size, int(size[0] >= required and size[1] >= lines)))
        words = [word for case, frame, field, size, _ in cases
                 for word in (case[8], raster.float_bits(float(case[3][1])), frame,
                              raster.float_bits(field), raster.float_bits(size[0]),
                              raster.float_bits(size[1]), 0, 0)]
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
        self.assertEqual({expected for _, _, _, _, expected in cases}, {0, 1})
        for index, (case, _, _, _, expected) in enumerate(cases):
            self.assertEqual(actual[index * 8 + 6], expected, f"production case {index}")
            self.assertEqual(proposed[index * 8 + 7], expected, f"FP32 case {index}")
            mode = modes[case[8] - 1]
            nominal = mode["clocks_per_line"]
            lines = mode["field_lines"]["progressive"]["even"]
            input_width = width.oracle(width.Case(case[8], raster.float_bits(32.0), 0, False, 0))
            output_width = max(1.0, input_width * 0.5)
            product = float(Fraction(lines * nominal) * Fraction.from_float(output_width))
            expected_length = math.ceil(float(Fraction.from_float(product) / nominal))
            self.assertEqual(expected_length, {262: 266425, 263: 267442}[lines])
            self.assertEqual(actual[index * 8 + 5], raster.float_bits(expected_length),
                             f"production length case {index}")
            self.assertEqual(proposed[index * 8 + 5], raster.float_bits(expected_length),
                             f"FP32 length case {index}")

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
        old_sampling = presentation_filter.compile_send_filter(False, reference_sampling=True)
        candidate = presentation_filter.compile_send_filter(True)
        uniform_candidate = presentation_filter.compile_send_filter(False, uniform_fp32=True)
        length_candidate = presentation_filter.compile_send_filter(False, uniform_length_fp32=True)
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
                self.assertEqual(raster.float_from_bits(header[0]), 1015.0)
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
                uniform_pixels, uniform_device = vulkan_compute.execute_fragments(
                    vertex, producer, uniform_candidate, data, rows=len(records) // 11,
                    buffer_words=len(words), source_size=(1024, 1024))
                length_pixels, length_device = vulkan_compute.execute_fragments(
                    vertex, producer, length_candidate, data, rows=len(records) // 11,
                    buffer_words=len(words), source_size=(1024, 1024))
                previous, sampling_device = vulkan_compute.execute_fragments(
                    vertex, producer, old_sampling, data, rows=len(records) // 11,
                    buffer_words=len(words), source_size=(1024, 1024))
                self.assertEqual(device, first_device)
                self.assertEqual(device, second_device)
                self.assertEqual(device, uniform_device)
                self.assertEqual(device, length_device)
                self.assertEqual(device, sampling_device)
                self.assertEqual(actual, previous, "send display sampling changed full-filter pixels")
                actual_pixels = list(struct.iter_unpack("<4I", actual))
                proposed_pixels = list(struct.iter_unpack("<4I", proposed))
                uniform_pixels = list(struct.iter_unpack("<4I", uniform_pixels))
                length_pixels = list(struct.iter_unpack("<4I", length_pixels))
                mismatches = [(records[i][0], actual_pixels[i], proposed_pixels[i])
                              for i in range(len(records)) if actual_pixels[i] != proposed_pixels[i]]
                self.assertEqual(mismatches[:5], [], f"send full-filter mismatches: {len(mismatches)}")
                uniform_mismatches = [(records[i][0], actual_pixels[i], uniform_pixels[i])
                                      for i in range(len(records)) if actual_pixels[i] != uniform_pixels[i]]
                self.assertEqual(uniform_mismatches[:5], [],
                                 f"send FP32 fit full-filter mismatches: {len(uniform_mismatches)}")
                length_mismatches = [(records[i][0], actual_pixels[i], length_pixels[i])
                                     for i in range(len(records)) if actual_pixels[i] != length_pixels[i]]
                self.assertEqual(length_mismatches[:5], [],
                                 f"send FP32 length full-filter mismatches: {len(length_mismatches)}")
                magenta = (raster.float_bits(1.0), 0, raster.float_bits(1.0), raster.float_bits(1.0))
                invalid = [records[i][0] for i, pixel in enumerate(actual_pixels) if pixel == magenta]
                self.assertEqual(invalid[:5], [], f"unexpected send failures: {len(invalid)}")
                self.assertGreater(len(set(actual_pixels)), 2)
                malformed = words.copy()
                malformed[33] += 1
                rejected, _ = vulkan_compute.execute_fragments(
                    vertex, producer, reference, struct.pack(f"<{len(malformed)}I", *malformed),
                    rows=len(records) // 11, buffer_words=len(malformed), source_size=(1024, 1024))
                self.assertTrue(all(pixel == magenta for pixel in struct.iter_unpack("<4I", rejected)))
                pixel_count += len(records)
        self.assertGreater(pixel_count, 0)

    def test_send_preset_filter_texture_states(self):
        """Exercise timing-send fitting across representative filters and sampled images."""
        selected = {}
        for case in _all_preset_presentation_cases():
            if case[0] == "consumer/pce-cv-send.json":
                selected.setdefault(case[8], case)
        self.assertEqual(set(selected), {22, 23})
        vertex = vulkan_compute.compile_shader(Path("integration") / "timing-texture.vert", [])
        timing_producer = timing_texture.compile_producer()
        copy = vulkan_compute.compile_shader(Path("integration") / "presentation-texture-copy.frag", [])
        producer = vulkan_compute.compile_shader(Path("integration") / "presentation-send-pattern-producer.frag", [])
        reference = presentation_filter.compile_send_filter(False)
        candidate = presentation_filter.compile_send_filter(True)
        for mode, case in selected.items():
            params = case[11]
            default = tuple(params[key] for key in ("DISPLAY_CUTOFF_Y", "DISPLAY_STOPBAND_Y",
                                                    "DISPLAY_CUTOFF_BR", "DISPLAY_STOPBAND_BR"))
            filters = (default, (1.0, 2.0, 0.6, 1.2), (7.0, 8.0, 7.0, 8.0))
            for frame, field in ((0, 0.0), (1, 0.0), (0, 1.0)):
                timing_words = [mode, raster.float_bits(float(case[3][1])), frame, raster.float_bits(field)]
                timing_words.extend([0] * (44 - len(timing_words)))
                timing_words[16] = raster.float_bits(float(case[3][0]))
                timing_words[17] = raster.float_bits(case[4])
                timing, device = vulkan_compute.execute_fragments(
                    vertex, timing_producer, copy, struct.pack("<44I", *timing_words))
                header = struct.unpack("<44I", timing)
                self.assertEqual(raster.float_from_bits(header[0]), 1015.0)
                self.assertEqual(raster.float_from_bits(header[1]), float(mode))
                records = [tuple(raster.float_bits(value)
                                 for value in (200.0 + lane * 40, 18.0 + lane * 15, *values))
                           for values in filters for lane in range(11)]
                patterns = []
                filter_signatures = []
                for pattern in range(3):
                    words = list(header) + [word for record in records for word in record] + [pattern]
                    data = struct.pack(f"<{len(words)}I", *words)
                    actual, first_device = vulkan_compute.execute_fragments(
                        vertex, producer, reference, data, rows=len(records) // 11,
                        buffer_words=len(words), source_size=case[12])
                    proposed, second_device = vulkan_compute.execute_fragments(
                        vertex, producer, candidate, data, rows=len(records) // 11,
                        buffer_words=len(words), source_size=case[12])
                    self.assertEqual(device, first_device)
                    self.assertEqual(device, second_device)
                    self.assertEqual(actual, proposed, f"send fit mismatch: {mode}, {frame}, {field}, {pattern}")
                    pixels = tuple(struct.iter_unpack("<4I", actual))
                    magenta = (raster.float_bits(1.0), 0, raster.float_bits(1.0), raster.float_bits(1.0))
                    self.assertNotIn(magenta, pixels)
                    self.assertGreater(len(set(pixels)), 2)
                    patterns.append(pixels)
                    filter_signatures.append(tuple(pixels[index:index + 11]
                                                   for index in range(0, len(pixels), 11)))
                self.assertEqual(len(set(patterns)), 3, f"send textures produced the same output: {mode}")
                self.assertTrue(any(len(set(signatures)) > 1 for signatures in filter_signatures),
                                f"send filters produced the same output: {mode}")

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

    def test_preset_bounded_offset_deskew_sampling(self):
        """Check deskew decisions against an independently rounded reference."""
        presets = _all_preset_presentation_cases()
        selected = [
            ("professional/psx-rgb.json", 5, 240, 0, 0, 0, 16.0, False),
            ("professional/psx-rgb.json", 5, 240, 0, 0, 55, 16.0, False),
            ("professional/psx-rgb.json", 5, 240, 0, 0, 73, 16.0, False),
            ("professional/psx-rgb.json", 5, 240, 0, 0, 255, 16.0, False),
            ("professional/psx-rgb.json", 5, 240, 0, 0, 262, 16.0, False),
            ("professional/sfc-rgb.json", 1, 224, 0, 1, 260, 16.0, False),
            ("computer/pckd863g.json", 23, 242, 0, 0, 233, 25.0, True),
            ("computer/teradrive.json", 11, 224, 0, 0, 233, 30.0, True),
        ]
        profiles = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(
            encoding="utf-8"))["profiles"]
        modes = [mode for profile in profiles for mode in profile["modes"]]
        records = []
        words = []
        for preset, mode, height, frame, field, line, rate, vga in selected:
            self.assertTrue(any(case[0] == preset and case[8] == mode and case[3][1] == height
                                for case in presets), (preset, mode, height))
            profile = modes[mode - 1]
            scan = ("interlaced" if height > profile["raster"].get("interlace_height_threshold", math.inf)
                    else "progressive")
            parity = "odd" if (frame + int(profile["first_field"] == "odd") + field) % 2 else "even"
            nominal = profile["clocks_per_line"]
            pair = profile.get("line_clocks", {"odd": nominal, "even": nominal})
            overrides = {item["line"]: item["clocks"] for item in profile.get("line_overrides", [])
                         if item["scan"] == scan and item["field"] == parity}
            clocks = sum(overrides.get(index + 1, pair["odd" if index % 2 == 0 else "even"])
                         for index in range(line))
            for lane in range(4):
                records.append((preset, mode, line, lane, nominal, clocks))
                words.extend((mode, raster.float_bits(float(height)), frame, raster.float_bits(float(field)),
                              line, raster.float_bits(rate), int(vga), lane, 0, *([0] * 15)))
        shader = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-deskew-offset.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include",
             raster.EXPERIMENT_SHADERCASES / "integration"],
        )
        raster.require_no_fp64(shader)
        geometry_words, device = raster.dispatch_words(shader, words, 24)
        for index, record in enumerate(records):
            _, _, _, _, nominal, clocks = record
            base = index * 24
            self.assertEqual(geometry_words[base + 9], raster.float_bits(float(clocks)), record)
            stored = raster.float_from_bits(geometry_words[base + 10])
            output_width = raster.float_from_bits(geometry_words[base + 11])
            product = float(Fraction(clocks) * Fraction.from_float(output_width))
            physical = float(Fraction.from_float(product) / nominal)
            self.assertEqual(stored, math.ceil(physical), record)
            words[base + 8] = raster.float_bits(float(Fraction.from_float(physical) - int(stored)))
        actual, other = raster.dispatch_words(shader, words, 24)
        self.assertEqual(device, other)
        for index, record in enumerate(records):
            base = index * 24
            with self.subTest(case=record):
                self.assertEqual(actual[base + 14:base + 16], actual[base + 19:base + 21])
                self.assertEqual(actual[base + 14], 1)
                if actual[base + 15]:
                    self.assertEqual(actual[base + 16:base + 18], actual[base + 21:base + 23])
                    self.assertLessEqual(abs(raster.float_from_bits(actual[base + 18])
                                             - raster.float_from_bits(actual[base + 23])), 2**-20)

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
                self.assertEqual(actual[:2], expected_words[:2])
                actual_offset = raster.float_from_bits(actual[2])
                proposed_offset = raster.float_from_bits(proposed[2])
                self.assertLessEqual(abs(actual_offset - offset), 2**-20)
                self.assertLessEqual(abs(proposed_offset - offset), 2**-20)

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
                self.assertEqual(actual[:2], expected[:2])
                actual_residual = raster.float_from_bits(actual[2])
                proposed_residual = raster.float_from_bits(proposed[2])
                self.assertLessEqual(abs(actual_residual - residual), 2**-20)
                self.assertLessEqual(abs(proposed_residual - residual), 2**-20)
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
                              line, 0xdeadbeef, 0xdeadbeef, 0xdeadbeef, 0)]
        reference = vulkan_compute.compile_shader(
            Path("integration") / "reference-profile-deskew.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"],
        )
        candidate = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-profile-deskew.comp",
            [width.generated_width_include(), geometry.generated_geometry_include()],
        )
        raster.require_no_fp64(candidate)
        actual, device = raster.dispatch_words(reference, words, 10)
        candidate_words = list(words)
        for index in range(len(cases)):
            candidate_words[index * 10 + 9] = actual[index * 10 + 9]
        proposed, other = raster.dispatch_words(candidate, candidate_words, 10)
        self.assertEqual(device, other)
        supported = unsupported = 0
        for index, (key, case) in enumerate(cases.items()):
            mode, rate, _, _, _, line = key
            nominal = int(raster.float_from_bits(width.profiles()[mode][1]))
            clocks = line * nominal if mode == 0 else case.clocks[0]
            output_width = raster.float_from_bits(actual[index * 10 + 9])
            product = consumer_precision.f64(Fraction.from_float(output_width) * clocks)
            physical = consumer_precision.f64(Fraction.from_float(product) / nominal)
            stored = math.ceil(physical)
            offset = consumer_precision.f64(Fraction.from_float(physical) - stored)
            expected = [clocks, stored, raster.float_bits(offset)]
            with self.subTest(case=key):
                actual_result = actual[index * 10 + 6:index * 10 + 9]
                self.assertEqual(actual_result[:2], expected[:2])
                if stored >= 2**24:
                    unsupported += 1
                    self.assertTrue(math.isnan(raster.float_from_bits(actual_result[2])))
                    self.assertEqual(proposed[index * 10 + 6:index * 10 + 9], [0xffffffff] * 3)
                else:
                    supported += 1
                    proposed_result = proposed[index * 10 + 6:index * 10 + 9]
                    self.assertEqual(proposed_result[:2], expected[:2])
                    proposed_offset = raster.float_from_bits(proposed_result[2])
                    self.assertLessEqual(abs(proposed_offset - offset), 2**-20)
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
        words = [word for case in cases for word in
                 (*case, 0, 0, 0, raster.float_bits(1e12 if case[1] == raster.float_bits(1e12) else 1.0))]
        candidate = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-profile-deskew.comp",
            [width.generated_width_include(), geometry.generated_geometry_include()],
        )
        raster.require_no_fp64(candidate)
        results, _ = raster.dispatch_words(candidate, words, 10)
        for index, case in enumerate(cases):
            with self.subTest(case=case):
                self.assertEqual(results[index * 10 + 6:index * 10 + 9], [0xffffffff] * 3)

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
                              raster.float_bits(end), 0xdeadbeef, 0xdeadbeef, 0xdeadbeef, 0)]
        reference = vulkan_compute.compile_shader(
            Path("integration") / "reference-profile-clamp.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"],
        )
        candidate = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-profile-clamp.comp",
            [width.generated_width_include(), geometry.generated_geometry_include()],
        )
        raster.require_no_fp64(candidate)
        actual, device = raster.dispatch_words(reference, words, 12)
        candidate_words = list(words)
        for index in range(len(records)):
            candidate_words[index * 12 + 11] = actual[index * 12 + 11]
        proposed, other = raster.dispatch_words(candidate, candidate_words, 12)
        self.assertEqual(device, other)
        for index, (case, first, end) in enumerate(records):
            nominal = int(raster.float_from_bits(width.profiles()[case.mode][1]))
            clocks = case.line * nominal if case.mode == 0 else case.clocks[0]
            adjusted_width = raster.float_from_bits(actual[index * 12 + 11])
            start_product = consumer_precision.f64(Fraction.from_float(adjusted_width) * clocks)
            start = consumer_precision.f64(Fraction.from_float(start_product) / nominal)
            bounds = []
            for endpoint in (first, end):
                product = consumer_precision.f64(Fraction.from_float(adjusted_width) * Fraction.from_float(endpoint))
                offset = consumer_precision.f64(Fraction.from_float(product) / nominal)
                bounds.append(math.ceil(consumer_precision.f64(Fraction.from_float(start)
                                                               + Fraction.from_float(offset))))
            denominator = 1 if case.mode == 0 else nominal
            range_bounds = [math.ceil(consumer_precision.f64(Fraction.from_float(consumer_precision.f64(
                Fraction.from_float(adjusted_width) * clock)) / denominator)) for clock in case.clocks]
            low = max(range_bounds[0], bounds[0])
            high = min(range_bounds[1], bounds[1])
            expected = [raster.float_bits(low), raster.float_bits(high), int(high > low)]
            with self.subTest(case=case.label, line=case.line, first=first, end=end):
                proposed_window = proposed[index * 12 + 8:index * 12 + 11]
                if proposed_window[2] == 0xffffffff:
                    self.assertEqual(proposed_window, [0xffffffff] * 3)
                else:
                    self.assertIn(proposed_window[2], (0, 1))
                    if proposed_window[2]:
                        proposed_low = raster.float_from_bits(proposed_window[0])
                        proposed_high = raster.float_from_bits(proposed_window[1])
                        self.assertLess(proposed_low, proposed_high)
                result = actual[index * 12 + 8:index * 12 + 11]
                if _clamp_nonuniform_subminimum(case, adjusted_width):
                    self.assertTrue(all(math.isnan(raster.float_from_bits(bits)) for bits in result[:2]))
                    self.assertEqual(result[2], 0)
                else:
                    if result[2]:
                        result_low = raster.float_from_bits(result[0])
                        result_high = raster.float_from_bits(result[1])
                        self.assertLess(result_low, result_high)

    def test_preset_pixel_clamp_windows(self):
        """Check pixel-domain clamp windows for automatically selected preset fields."""
        profiles = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(
            encoding="utf-8"))["profiles"]
        modes = [mode for profile in profiles for mode in profile["modes"]]
        fields = {(case[8], case[3][1], frame, field)
                  for case in _all_preset_presentation_cases()
                  if case[7] == case[11]["TIMING_MODE"]
                  for frame in (0, 1) for field in (0.0, 1.0)}
        cases = []
        for mode, height, frame, field in sorted(fields):
            profile = modes[mode - 1]
            scan = ("interlaced" if height > profile["raster"].get("interlace_height_threshold", math.inf)
                    else "progressive")
            parity = "odd" if (frame + int(profile["first_field"] == "odd") + int(field)) % 2 else "even"
            count = math.ceil(profile["field_lines"][scan][parity])
            nominal = profile["clocks_per_line"]
            pair = profile.get("line_clocks", {"odd": nominal, "even": nominal})
            overrides = {entry["line"]: entry["clocks"] for entry in profile.get("line_overrides", [])
                         if entry["scan"] == scan and entry["field"] == parity}
            clocks = [0]
            for line in range(count):
                clocks.append(clocks[-1] + overrides.get(
                    line + 1, pair["odd" if line % 2 == 0 else "even"]))
            lines = {0, 1, count - 1}
            lines.update(value for exception in overrides for value in (exception - 1, exception)
                         if 0 <= value < count)
            for line in sorted(lines):
                for first, end in ((0.0, 1.0), (3.25, 79.5), (95.5, 85.25),
                                   (0.0, float(nominal) + 100.5)):
                    start_clock, end_clock = clocks[line:line + 2]
                    low = max(start_clock, math.ceil(Fraction(start_clock) + Fraction.from_float(first)))
                    high = min(end_clock, math.ceil(Fraction(start_clock) + Fraction.from_float(end)))
                    cases.append((mode, height, frame, field, line, first, end, low, high))
        self.assertTrue(cases)
        words = [word for mode, height, frame, field, line, first, end, _, _ in cases
                 for word in (mode, 0, raster.float_bits(height), frame, raster.float_bits(field),
                              line, raster.float_bits(first), raster.float_bits(end), 0, 0, 0, 0)]
        shader = vulkan_compute.compile_shader(
            Path("integration") / "reference-profile-clamp.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"])
        actual, _ = raster.dispatch_words(shader, words, 12)
        for index, case in enumerate(cases):
            low, high = case[-2:]
            result = actual[index * 12 + 8:index * 12 + 11]
            if high - low > 2 or high <= low:
                self.assertEqual(result[2], int(high > low), case)
            if result[2]:
                result_low = raster.float_from_bits(result[0])
                result_high = raster.float_from_bits(result[1])
                self.assertLess(result_low, result_high)
        print(f"\nPixel-domain clamp audit: {len(cases)} preset-field windows")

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
        words = [word for case in cases for word in (*case, 0, 0, 0, raster.float_bits(2048))]
        candidate = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-profile-clamp.comp",
            [width.generated_width_include(), geometry.generated_geometry_include()],
        )
        raster.require_no_fp64(candidate)
        actual, _ = raster.dispatch_words(candidate, words, 12)
        for index, case in enumerate(cases):
            with self.subTest(case=case):
                self.assertEqual(actual[index * 12 + 8:index * 12 + 11], [0xffffffff] * 3)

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
        width_cases = sorted({(case.mode, case.rate) for case, *_ in records})
        width_shader = vulkan_compute.compile_shader(
            Path("integration") / "adjusted-width.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"])
        width_words = [word for mode, rate in width_cases for word in (mode, rate, 0, 0)]
        width_results, _ = raster.dispatch_words(width_shader, width_words, 4)
        adjusted_widths = {
            key: width_results[index * 4 + 2] for index, key in enumerate(width_cases)
        }
        words = []
        for (case, tracks, measurement, data_length, active_left, top, active_height, sync,
             porch, maximum, guard, factor, phase) in records:
            words.extend((case.mode, case.rate, raster.float_bits(case.height), case.frame,
                          raster.float_bits(case.field_odd), case.line, data_length, active_left,
                          raster.float_bits(tracks), top, active_height, sync, porch, maximum, guard,
                          factor, phase, measurement, adjusted_widths[(case.mode, case.rate)],
                          *([0xdeadbeef] * 8)))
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
            with self.subTest(case=(record[0].label, record[0].rate, record[0].line, record[1:3])):
                adjusted = raster.float_from_bits(adjusted_widths[(record[0].mode, record[0].rate)])
                if _clamp_nonuniform_subminimum(record[0], adjusted):
                    self.assertEqual([got[i] for i in (0, 1, 4, 5)],
                                     [expected[i] for i in (0, 1, 4, 5)])
                    self.assertTrue(math.isnan(raster.float_from_bits(expected[2])))
                    self.assertTrue(math.isnan(raster.float_from_bits(expected[6])))
                    self.assertEqual(expected[-1], 0)
                else:
                    self.assertEqual(got[-1], expected[-1])
                    if expected[-1]:
                        for value in got[:-1]:
                            self.assertFalse(math.isnan(raster.float_from_bits(value)))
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

    def test_send_clamp_physical_porch_and_texture_reads(self):
        """Check shipped PCE timing-send clamp windows, taps and actual texture output."""
        selected = {}
        for case in _all_preset_presentation_cases():
            if case[0] == "consumer/pce-cv-send.json":
                selected.setdefault(case[8], case)
        self.assertEqual(set(selected), {22, 23})
        profiles = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(
            encoding="utf-8"))["profiles"]
        modes = [mode for profile in profiles for mode in profile["modes"]]
        vertex = vulkan_compute.compile_shader(Path("integration") / "timing-texture.vert", [])
        timing_writer = timing_texture.compile_producer()
        copy = vulkan_compute.compile_shader(Path("integration") / "presentation-texture-copy.frag", [])
        source_writer = vulkan_compute.compile_shader(Path("integration") / "send-clamp-source.frag", [])
        shader = vulkan_compute.compile_shader(
            Path("integration") / "send-clamp-safety.frag",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"])
        raster.require_no_fp64(shader)

        def f32(value):
            """Round one arithmetic operation to binary32."""
            return raster.float_from_bits(raster.float_bits(value))

        def run(header, records, size):
            """Render the timing record and source image into separate sampled textures."""
            rows = (len(records) + 10) // 11
            padded = records + [(0, 1, 0, 0)] * (rows * 11 - len(records))
            words = list(header) + [word for record in padded for word in record]
            output, device = vulkan_compute.execute_fragments(
                vertex, source_writer, shader, struct.pack(f"<{len(words)}I", *words),
                rows=rows, buffer_words=len(words), source_size=size, timing_copy=True)
            return list(struct.iter_unpack("<4f", output))[:len(records)], device

        windows_checked = taps_checked = 0
        minimum_margin = math.inf
        control_header = control_size = None
        for mode, case in sorted(selected.items()):
            profile = modes[mode - 1]
            timing = profile["raster"]
            nominal = profile["clocks_per_line"]
            source_width, source_height = case[3]
            size = tuple(case[12])
            horizontal_mode = next(entry for entry in timing["horizontal_modes"]
                                   if entry["width"] == source_width)
            active_left = (nominal - timing["horizontal_front_porch_cycles"]
                           - source_width * horizontal_mode["clock_factor"])
            sync = timing["horizontal_sync_cycles"]
            porch_end = sync + timing["horizontal_clamp_back_porch_cycles"]
            safe_end = min(active_left, porch_end)
            self.assertGreater(safe_end, sync)
            for frame, field in ((0, 0.0), (1, 0.0), (0, 1.0), (257, 1.0)):
                timing_words = [mode, raster.float_bits(float(source_height)), frame, raster.float_bits(field)]
                timing_words.extend([0] * (44 - len(timing_words)))
                timing_words[16] = raster.float_bits(float(source_width))
                timing_words[17] = raster.float_bits(case[4])
                timing_data, device = vulkan_compute.execute_fragments(
                    vertex, timing_writer, copy, struct.pack("<44I", *timing_words))
                header = struct.unpack("<44I", timing_data)
                header_values = struct.unpack("<44f", timing_data)
                self.assertEqual(header_values[:2], (1015.0, float(mode)))
                actual_width = header_values[32]
                expected_width = f32(width.oracle(width.Case(mode, raster.float_bits(32.0), 0, False, 0)))
                self.assertEqual(actual_width, expected_width)
                line_count = profile["field_lines"]["progressive"]["even"]
                self.assertEqual(profile["field_lines"]["progressive"]["odd"], line_count)
                data_length = math.ceil(Fraction(line_count * nominal) * Fraction.from_float(actual_width)
                                        / nominal)
                self.assertEqual(header_values[36], float(data_length))
                self.assertEqual(header_values[37], float(size[0]))
                self.assertLessEqual(data_length, size[0] * size[1])

                def source(index):
                    """Return the independently generated source texel at a packed index."""
                    x, y = index % size[0], index // size[0]
                    if y == 0 and x < 11:
                        return header_values[x * 4:x * 4 + 4]
                    return (x / 1024.0, x / 1024.0, y / 1024.0, 1.0)

                records = [(line, count, frame, operation)
                           for line in range(line_count) for count in (1, 16, 32)
                           for operation in (0, 4, 1, 2)]
                pixels, other = run(header, records, size)
                self.assertEqual(device, other)
                for position in range(0, len(records), 4):
                    line, count, _, _ = records[position]
                    taps, windows, output, bypass = pixels[position:position + 4]
                    label = (mode, frame, field, line, count)
                    for lane, current in enumerate((line, line - 1 if line else 1)):
                        first, end = windows[lane * 2:lane * 2 + 2]
                        start, length = taps[lane * 2:lane * 2 + 2]
                        self.assertTrue(all(math.isfinite(value) and value.is_integer()
                                            for value in (first, end, start, length)), label)
                        first, end, start, length = map(int, (first, end, start, length))
                        self.assertTrue(0 <= first < end <= data_length, label)
                        self.assertTrue(first <= start < start + length <= end, label)
                        self.assertTrue(1 <= length <= count, label)
                        low, high = ((0, sync) if current < timing["vertical_sync_lines"]
                                     else (sync, safe_end))
                        first_clock = Fraction(first * nominal, 1) / Fraction.from_float(actual_width) - current * nominal
                        last_clock = Fraction((end - 1) * nominal, 1) / Fraction.from_float(actual_width) - current * nominal
                        self.assertGreaterEqual(first_clock, low, label)
                        self.assertLess(last_clock, high, label)
                        minimum_margin = min(minimum_margin, float(first_clock - low), float(high - last_clock))
                        windows_checked += 1
                        taps_checked += length

                    input_index = math.ceil(Fraction(line) * Fraction.from_float(actual_width))
                    self.assertLess(input_index, data_length, label)
                    original = source(input_index)
                    self.assertEqual(bypass, original, label)
                    reference = []
                    for channel in range(4):
                        averages = []
                        for lane in range(2):
                            start, length = map(int, taps[lane * 2:lane * 2 + 2])
                            total = 0.0
                            for index in range(start, start + length):
                                total = f32(total + source(index)[channel])
                            averages.append(f32(total * f32(1.0 / length)))
                        reference.append(f32(f32(averages[0] + averages[1]) * 0.5))
                    expected = (original[0], f32(original[1] - reference[1]),
                                f32(original[2] - reference[2]), original[3])
                    for got, want in zip(output, expected):
                        self.assertTrue(math.isclose(got, want, rel_tol=3e-6, abs_tol=2e-6),
                                        (label, output, expected))
                control_header, control_size = header, size

        self.assertGreater(windows_checked, 10000)
        self.assertGreater(taps_checked, windows_checked)
        self.assertIsNotNone(control_header)
        bad_version = list(control_header)
        bad_version[0] = raster.float_bits(1014.0)
        magenta = (1.0, 0.0, 1.0, 1.0)
        rejected, _ = run(bad_version, [(3, 16, 0, 1)], control_size)
        self.assertEqual(rejected[0], magenta)
        too_small, _ = run(control_header, [(3, 16, 0, 3)], control_size)
        self.assertEqual(too_small[0], magenta)
        unsafe = list(control_header)
        unsafe[22] = raster.float_bits(0.0)
        altered, _ = run(unsafe, [(3, 16, 0, 4)], control_size)
        altered_start = Fraction(int(altered[0][0]) * nominal, 1) / Fraction.from_float(actual_width) - 3 * nominal
        self.assertLess(altered_start, sync, "the physical oracle must detect a window entering sync")
        print(f"\nPCE timing-send clamp: {windows_checked} windows, {taps_checked} selected taps; "
              f"minimum observed physical margin {minimum_margin:.6f} clocks")

    def test_working_clamp_reports_unsupported_raster(self):
        """Unsupported raster geometry is diagnostic while padding remains black."""
        vertex = vulkan_compute.compile_shader(Path("integration") / "timing-texture.vert", [])
        producer = vulkan_compute.compile_shader(Path("integration") / "clamp-texture-producer.frag", [])
        shader = vulkan_compute.compile_shader(
            Path("integration") / "reference-clamp-texture.frag",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"])
        words = [raster.float_bits(0.5)] * 44
        words.extend((0, raster.float_bits(4.0), raster.float_bits(1.0), 5))
        words.extend((0, raster.float_bits(8.0), raster.float_bits(1.0), 5))
        words.extend((0, raster.float_bits(4.0), raster.float_bits(1.0), 4) * 9)
        actual, _ = vulkan_compute.execute_fragments(
            vertex, producer, shader, struct.pack("<88I", *words), buffer_words=88)
        pixels = list(struct.iter_unpack("<4I", actual))
        self.assertEqual(pixels[0], (raster.float_bits(1.0), 0, raster.float_bits(1.0), raster.float_bits(1.0)))
        self.assertEqual(pixels[1], (0, 0, 0, 0))
        self.assertEqual(pixels[2], (raster.float_bits(0.5),) * 4)

    def test_pixel_clamp_texture_matches_p64(self):
        """Compare pixel-domain clamp rendering against the prior P64 raster."""
        vertex = vulkan_compute.compile_shader(Path("integration") / "timing-texture.vert", [])
        producer = vulkan_compute.compile_shader(Path("integration") / "clamp-texture-producer.frag", [])
        shader = vulkan_compute.compile_shader(
            Path("integration") / "pixel-clamp-texture.frag",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"])
        words = [raster.float_bits(value) for index in range(11)
                 for value in (index / 16.0, index * index / 128.0, (10 - index) / 8.0, 1.0)]
        data = struct.pack("<44I", *words)
        actual, _ = vulkan_compute.execute_fragments(vertex, producer, shader, data)
        pixels = list(struct.iter_unpack("<4I", actual))
        self.assertEqual(len(pixels), 11)
        for index in range(0, 10, 2):
            self.assertEqual(pixels[index], pixels[index + 1], index)
        magenta = (raster.float_bits(1.0), 0, raster.float_bits(1.0), raster.float_bits(1.0))
        self.assertTrue(any(pixel != magenta for pixel in pixels))

    def test_sd_display_sample_positions(self):
        """Check production SD sampling against binary64 across real field lines."""
        profiles = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(
            encoding="utf-8"))["profiles"]
        modes = [mode for profile in profiles for mode in profile["modes"]]
        fields = {(case[8], case[3][1], frame, 0.0)
                  for case in _all_preset_presentation_cases()
                  if case[1] != "disp/crt-rgb-vga.json" and case[7] == case[11]["TIMING_MODE"]
                  for frame in (0, 1)}
        records = []
        complete_modes = set()
        for mode, height, frame, field in sorted(fields):
            profile = modes[mode - 1]
            scan = ("interlaced" if height > profile["raster"].get("interlace_height_threshold", math.inf)
                    else "progressive")
            parity = "odd" if (frame + int(profile["first_field"] == "odd")) % 2 else "even"
            count = math.ceil(profile["field_lines"][scan][parity])
            records.extend((mode, height, frame, field, line, lane, bypass)
                           for line in range(count) for lane in range(4) for bypass in (0, 1))
            if mode not in complete_modes:
                complete_modes.add(mode)
                output_width = raster.float_from_bits(raster.float_bits(width.oracle(
                    width.Case(mode, raster.float_bits(16.0), 0, False, 0))))
                records.extend((mode, height, frame, field, line, x + 4, bypass)
                               for line in (count // 2, count - 1)
                               for x in range(math.ceil(output_width) + 8) for bypass in (0, 1))
        self.assertTrue(records)
        shader = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "display-sampling-audit.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"])
        checked = 0
        for start in range(0, len(records), 4096):
            batch = records[start:start + 4096]
            words = [word for mode, height, frame, field, line, lane, bypass in batch
                     for word in (mode, raster.float_bits(height), frame, raster.float_bits(field),
                                  line, lane, bypass, 0, 0, *([0] * 13))]
            actual, _ = raster.dispatch_words(shader, words, 22)
            for index, record in enumerate(batch):
                result = actual[index * 22:index * 22 + 22]
                if result[21] == 2:
                    continue
                self.assertEqual(result[21], 1, record)
                line_start, x, shift, input_width, output_width, length = (
                    raster.float_from_bits(value) for value in result[7:13])
                field_index = (float(line_start) + float(x)) + float(shift)
                in_field = 0.0 <= field_index < length
                self.assertEqual((result[13], result[17]), (int(in_field), int(in_field)), record)
                if not in_field:
                    continue
                position = (field_index * input_width) / output_width
                whole = math.floor(position)
                expected = (whole, raster.float_bits(position - whole),
                            raster.float_bits(math.floor(position + 0.5)))
                self.assertEqual(tuple(result[14:17]), expected, record)
                self.assertEqual(tuple(result[18:21]), expected, record)
                checked += 1
        self.assertGreater(checked, 200000)

    def test_vga_display_sampling_priorities(self):
        """Check real VGA sampling and retain direct-FP32 counterexamples."""
        profiles = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(
            encoding="utf-8"))["profiles"]
        modes = [mode for profile in profiles for mode in profile["modes"]]
        fields = {(case[8], case[3][1], frame, field)
                  for case in _all_preset_presentation_cases()
                  if case[1] == "disp/crt-rgb-vga.json" and case[7] == case[11]["TIMING_MODE"]
                  for frame in (0, 1) for field in (0.0, 1.0)}
        records = []
        for mode, height, frame, field in sorted(fields):
            profile = modes[mode - 1]
            scan = ("interlaced" if height > profile["raster"].get("interlace_height_threshold", math.inf)
                    else "progressive")
            parity = "odd" if (frame + int(profile["first_field"] == "odd") + int(field > 0.5)) % 2 else "even"
            count = math.ceil(profile["field_lines"][scan][parity])
            for line in sorted({0, 1, 17, count // 2, count - 2, count - 1}):
                records.extend((mode, height, frame, field, line, lane, bypass, rate)
                               for lane in range(4) for bypass in (0, 1)
                               for rate in (0.0, 1.3, 6.5, 16.0, 32.0, 50.0, 100.0, 250.0))
        shader = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "display-sampling-audit.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"])
        mismatches = [0, 0, 0]
        identity_checked = 0
        split_fraction_mismatches = 0
        for start in range(0, len(records), 4096):
            batch = records[start:start + 4096]
            words = [word for mode, height, frame, field, line, lane, bypass, rate in batch
                     for word in (mode, raster.float_bits(height), frame, raster.float_bits(field),
                                  line, lane, bypass, raster.float_bits(rate), 1, *([0] * 13))]
            actual, _ = raster.dispatch_words(shader, words, 22)
            split_words = [word for mode, height, frame, field, line, lane, bypass, rate in batch
                           for word in (mode, raster.float_bits(height), frame, raster.float_bits(field),
                                        line, lane, bypass + 2, raster.float_bits(rate), 1, *([0] * 13))]
            split, _ = raster.dispatch_words(shader, split_words, 22)
            for index, record in enumerate(batch):
                result = actual[index * 22:index * 22 + 22]
                candidate = split[index * 22:index * 22 + 22]
                self.assertEqual(result[21], 1, record)
                self.assertEqual(candidate[21], 1, record)
                line_start, x, shift, input_width, output_width, length = (
                    raster.float_from_bits(value) for value in result[7:13])
                if output_width > 2048.0:
                    continue
                field_index = (float(line_start) + float(x)) + float(shift)
                in_field = 0.0 <= field_index < length
                self.assertEqual(result[13], int(in_field), record)
                self.assertEqual(candidate[17], int(in_field), record)
                if record[-1] == 0.0:
                    self.assertEqual(result[17], int(in_field), record)
                if not in_field:
                    continue
                position = (field_index * input_width) / output_width
                whole = math.floor(position)
                expected = (whole, raster.float_bits(position - whole),
                            raster.float_bits(math.floor(position + 0.5)))
                self.assertEqual(tuple(result[14:17]), expected, record)
                self.assertEqual((candidate[18], candidate[20]), (expected[0], expected[2]), record)
                split_fraction_mismatches += int(candidate[19] != expected[1])
                self.assertLessEqual(abs(raster.float_from_bits(candidate[19])
                                         - raster.float_from_bits(expected[1])), 2**-24, record)
                if record[-1] == 0.0:
                    self.assertEqual(tuple(result[18:21]), expected, record)
                    identity_checked += 1
                for component in range(3):
                    mismatches[component] += int(result[18 + component] != expected[component])
        self.assertGreater(identity_checked, 300)
        self.assertGreater(split_fraction_mismatches, 0)
        self.assertTrue(all(mismatches), f"Missing VGA direct-FP32 counterexamples: {mismatches}")

    def test_vga_display_split_boundaries(self):
        """Check field boundaries and invalid inputs for split VGA sampling."""
        cases = [
            ((0.0, 0.0, 0.0, 100.0, 1364.0, 2032.0), True),
            ((0.0, 0.0, -0.5, 100.0, 1364.0, 2032.0), True),
            ((0.0, 1.0, -1.0, 1.0, 1364.0, 2032.0), True),
            ((99.0, 1.0, -0.5, 100.0, 1364.0, 2032.0), True),
            ((99.0, 1.0, 0.0, 100.0, 1364.0, 2032.0), True),
            ((16777215.0, 1.0, -0.5, 16777216.0, 1.0, 16383.0), True),
            ((16777216.0, 0.0, 0.0, 16777216.0, 1.0, 16383.0), True),
            ((0.5, 0.0, 0.0, 100.0, 1364.0, 2032.0), False),
            ((0.0, 0.0, 0.5, 100.0, 1364.0, 2032.0), False),
            ((0.0, 0.0, 0.0, 100.0, 1364.5, 2032.0), False),
            ((0.0, 0.0, 0.0, 100.0, 1364.0, 0.0), False),
            ((0.0, 0.0, 0.0, 16777218.0, 1364.0, 2032.0), False),
        ]
        words = [word for values, _ in cases
                 for word in (*map(raster.float_bits, values), *([0] * 5))]
        shader = vulkan_compute.compile_shader(
            Path("integration") / "display-vga-position.comp",
            [raster.ROOT / "shaders" / "include"])
        raster.require_no_fp64(shader)
        actual, _ = raster.dispatch_words(shader, words, 11)
        for index, (values, supported) in enumerate(cases):
            result = actual[index * 11:index * 11 + 11]
            self.assertEqual(result[6], int(supported), values)
            if not supported:
                continue
            start, x, shift, length, input_width, output_width = values
            field_index = (float(start) + float(x)) + float(shift)
            in_field = 0.0 <= field_index < length
            self.assertEqual(result[7], int(in_field), values)
            if not in_field:
                continue
            position = field_index * input_width / output_width
            whole = math.floor(position)
            self.assertEqual(result[8], whole, values)
            self.assertLessEqual(abs(raster.float_from_bits(result[9])
                                     - (position - whole)), 2**-24, values)
            self.assertEqual(result[10], raster.float_bits(math.floor(position + 0.5)), values)

    def test_bandlimit_adjusted_width_priorities(self):
        """Check real SD bandlimit positions and separately rounded fraction controls."""
        rng = random.Random(63147)
        cases = set()
        for mode, height, frame, field in _preset_profile_fields():
            clocks, nominal = _field_clock_sum(mode, height, frame, field)
            adjusted_width = raster.float_from_bits(raster.float_bits(width.oracle(
                width.Case(mode, raster.float_bits(32.0), 0, False, 0))))
            length = math.ceil(Fraction(clocks) * Fraction.from_float(adjusted_width) / nominal)
            for index in (0, 1, 2, length - 1, length // 2,
                          *(rng.randrange(length) for _ in range(50))):
                cases.add((mode, index))
        cases.add((1, 208463))
        cases.add((1, 75737))
        cases = sorted(cases)
        shader = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "bandlimit-adjusted-audit.comp",
            [vulkan_compute.generate_timing_include(), presentation_filter._filter_taps(),
             raster.ROOT / "shaders" / "include"])
        production = vulkan_compute.compile_shader(
            Path("integration") / "bandlimit-position.comp",
            [vulkan_compute.generate_timing_include(), presentation_filter._filter_taps(),
             raster.ROOT / "shaders" / "include"])
        raster.require_no_fp64(production)
        fraction_mismatches = 0
        real_counterexample = False
        exceeds_one_ulp = False
        for start in range(0, len(cases), 4096):
            batch = cases[start:start + 4096]
            words = [word for mode, index in batch
                     for word in (mode, raster.float_bits(index), *([0] * 8))]
            actual, _ = raster.dispatch_words(shader, words, 10)
            production_words = [word for index, (mode, sample) in enumerate(batch)
                                for word in (raster.float_bits(sample), width.profiles()[mode][1],
                                             actual[index * 10 + 2], *([0] * 5))]
            mapped, _ = raster.dispatch_words(production, production_words, 8)
            for index, case in enumerate(batch):
                mode, sample = case
                output = actual[index * 10:index * 10 + 10]
                self.assertEqual(output[9], 0, case)
                nominal = raster.float_from_bits(width.profiles()[mode][1])
                adjusted = raster.float_from_bits(output[2])
                position = (float(sample) * nominal) / adjusted
                whole = math.floor(position)
                expected = (whole, raster.float_bits(position - whole),
                            raster.float_bits(math.floor(position + 0.5)))
                self.assertEqual(tuple(output[3:6]), expected, case)
                selected = mapped[index * 8 + 3:index * 8 + 6]
                self.assertEqual((selected[0], selected[2]), (expected[0], expected[2]), case)
                self.assertLessEqual(abs(raster.float_from_bits(selected[1])
                                         - raster.float_from_bits(expected[1])), 2**-24, case)
                if case == (1, 75737):
                    exceeds_one_ulp = abs(selected[1] - expected[1]) > 1
                fraction_mismatches += int(output[7] != expected[1])
                if case == (1, 208463):
                    exact = Fraction(sample * int(nominal), 1) / Fraction.from_float(adjusted)
                    exact_fraction = raster.float_bits(float(exact - math.floor(exact)))
                    real_counterexample = exact_fraction != expected[1]
        self.assertGreater(fraction_mismatches, 0)
        self.assertTrue(real_counterexample)
        self.assertTrue(exceeds_one_ulp)

    def test_bandlimit_sample_positions(self):
        """Check equal-width identity and real unequal-width positions independently."""
        rng = random.Random(63147)
        cases = []
        legacy_height = raster.float_from_bits(raster.float_bits(59.94))
        mode_limits = {0: math.ceil(raster.float_from_bits(width.profiles()[0][1]) * legacy_height)}
        for mode, height, frame, field in _preset_profile_fields():
            length = math.ceil(_field_clock_sum(mode, height, frame, field)[0])
            mode_limits[mode] = min(mode_limits.get(mode, length), length)
        for mode, (_, nominal_bits) in enumerate(width.profiles()):
            if mode not in mode_limits:
                continue
            nominal = raster.float_from_bits(nominal_bits)
            limit = mode_limits[mode]
            for index in (0, 1, int(nominal) - 1, int(nominal), limit // 2, limit - 1):
                cases.append((float(index), nominal, nominal,
                              (index, raster.float_bits(0.0), raster.float_bits(float(index)))))
            for _ in range(32):
                index = rng.randrange(limit)
                cases.append((float(index), nominal, nominal,
                              (index, raster.float_bits(0.0), raster.float_bits(float(index)))))
        for case in consumer_precision.cases():
            if case.family == 1:
                floor_bits, fraction_bits, nearest_bits, _ = consumer_precision.oracle(case)
                cases.append((case.start + case.x, case.input_width, case.output_width,
                              (int(raster.float_from_bits(floor_bits)), fraction_bits, nearest_bits)))
        words = [word for index, input_width, output_width, _ in cases
                 for word in (raster.float_bits(index), raster.float_bits(input_width),
                              raster.float_bits(output_width), 0, 0, 0, 0, 0)]
        shader = vulkan_compute.compile_shader(
            Path("integration") / "bandlimit-position.comp",
            [vulkan_compute.generate_timing_include(), presentation_filter._filter_taps(),
             raster.ROOT / "shaders" / "include"],
        )
        raster.require_no_fp64(shader)
        actual, _ = raster.dispatch_words(shader, words, 8)
        direct_mismatches = []
        for index, case in enumerate(cases):
            mapped = actual[index * 8 + 3:index * 8 + 6]
            self.assertEqual((mapped[0], mapped[2]), (case[3][0], case[3][2]), case[:3])
            if case[1] == case[2]:
                self.assertEqual(mapped[1], case[3][1], case[:3])
            else:
                self.assertLessEqual(abs(raster.float_from_bits(mapped[1])
                                         - raster.float_from_bits(case[3][1])), 2**-24, case[:3])
            direct = actual[index * 8 + 6:index * 8 + 8]
            if case[1] == case[2] and direct != [raster.float_bits(case[3][0]), case[3][1]]:
                direct_mismatches.append((case[:3], direct))
        self.assertTrue(direct_mismatches, "Expected a direct-FP32 equal-width rounding difference")
        invalid_words = [word for values in ((2**20, 1364.0, 2032.0),
                                             (0.5, 1364.0, 2032.0),
                                             (1.0, 1364.5, 2032.0))
                         for word in (*map(raster.float_bits, values), *([0] * 5))]
        rejected, _ = raster.dispatch_words(shader, invalid_words, 8)
        for index in range(3):
            self.assertEqual(rejected[index * 8 + 3:index * 8 + 6], [0xffffffff] * 3)

    def test_bandlimit_same_width_texture_sampling(self):
        """Check VGA identity and unequal-width sampling through the real filter."""
        vertex = vulkan_compute.compile_shader(Path("integration") / "timing-texture.vert", [])
        producer = vulkan_compute.compile_shader(Path("integration") / "clamp-texture-producer.frag", [])
        fragment = vulkan_compute.compile_shader(
            Path("integration") / "bandlimit-sampling.frag",
            [vulkan_compute.generate_timing_include(), presentation_filter._filter_taps(),
             raster.ROOT / "shaders" / "include"],
        )
        modes = (0, 1, 3, 5, 6, 11, 13, 19, 20, 22, 23)
        samples = [(float(index + 1) / 16.0, float(index * index) / 64.0,
                    float(10 - index) / 8.0, 1.0) for index in range(11)]
        for different_width in (False, True):
            for filter_type, bypass in ((0, False), (1, False), (0, True)):
                words = [raster.float_bits(value) for sample in samples for value in sample]
                words.extend(word for mode in modes
                             for word in (mode, int(different_width), filter_type, int(bypass)))
                actual, _ = vulkan_compute.execute_fragments(
                    vertex, producer, fragment, struct.pack("<88I", *words), buffer_words=88)
                expected = [samples[min(index * (2 if different_width else 1), 10)]
                            for index in range(11)]
                self.assertEqual(list(struct.iter_unpack("<4f", actual)), expected,
                                 (different_width, filter_type, bypass))

    def test_bandlimit_real_width_full_filter(self):
        """Check multi-tap SD filters and bypass against a binary64 position oracle."""
        vertex = vulkan_compute.compile_shader(Path("integration") / "timing-texture.vert", [])
        producer = vulkan_compute.compile_shader(Path("integration") / "clamp-texture-producer.frag", [])
        fragment = vulkan_compute.compile_shader(
            Path("integration") / "bandlimit-filter-oracle.frag",
            [vulkan_compute.generate_timing_include(), presentation_filter._filter_taps(),
             raster.ROOT / "shaders" / "include"],
        )
        samples = [(float(index + 1) / 16.0, float(index * index) / 128.0,
                    float(10 - index) / 16.0, 1.0) for index in range(11)]
        for mode in (1, 11, 23):
            nominal = raster.float_from_bits(width.profiles()[mode][1])
            adjusted = raster.float_from_bits(raster.float_bits(width.oracle(
                width.Case(mode, raster.float_bits(32.0), 0, False, 0))))
            for filter_type, bypass in ((0, False), (1, False), (0, True)):
                words = [raster.float_bits(value) for sample in samples for value in sample]
                words.extend(word for _ in samples for word in (mode, filter_type, int(bypass)))
                actual, _ = vulkan_compute.execute_fragments(
                    vertex, producer, fragment, struct.pack(f"<{len(words)}I", *words),
                    buffer_words=len(words))
                for lane, pixel in enumerate(struct.iter_unpack("<4f", actual)):
                    position = float(lane * nominal) / adjusted
                    whole = math.floor(position)
                    fraction = raster.float_from_bits(raster.float_bits(position - whole))
                    if bypass:
                        expected = samples[min(math.floor(position + 0.5), 10)]
                    else:
                        if filter_type == 0:
                            offsets = list(range(-3, 4))
                            weights = [math.exp(-((offset - fraction)**2) / (2 * 1.25**2))
                                       for offset in offsets]
                            gain = sum(math.exp(-(offset**2) / (2 * 1.25**2))
                                       for offset in offsets)
                            indices = [max(0, min(whole + offset, 10)) for offset in offsets]
                        else:
                            offsets = list(range(6, -1, -1))
                            weights = [0.5 * 0.5**(offset + fraction) for offset in offsets]
                            gain = sum(weights)
                            indices = [max(0, min(whole + 2 - offset, 10)) for offset in offsets]
                        expected = tuple(sum(weight * samples[index][channel]
                                             for weight, index in zip(weights, indices)) / gain
                                         for channel in range(4))
                    for channel in range(4):
                        self.assertAlmostEqual(pixel[channel], expected[channel], places=5,
                                               msg=f"mode={mode} filter={filter_type} lane={lane}")

    def test_profile_display_nearest_sampling(self):
        """Compare the historical arbitrary-width reference with real texture reads."""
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
