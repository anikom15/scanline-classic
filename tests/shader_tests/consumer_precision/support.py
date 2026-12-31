"""Shared helpers for consumer precision tests."""

from fractions import Fraction
import math
import re
import json

from experiments.harness import pseudo64_raster_experiment as raster
from experiments.harness import pseudo64_width_experiment as width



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
                if stage["shaders"][name].startswith("send-"):
                    continue
                option = stage.get("options", {}).get(name, {})
                if option.get("scale_type") == ["absolute", "absolute"]:
                    source_size = tuple(int(value) for value in option["scale"])
                elif "scale_type" in option or "scale" in option:
                    raise ValueError(f"{path}: unsupported pre-filter scale for {pipeline_name}:{name}")
            if pipeline_name == display:
                break
        if source_size is None:
            raise ValueError(f"{path}: cannot determine filter input texture size")
        # Arcade General, profile 0, has no catalog modes; the arcade send tests cover it.
        if parameters["TIMING_PROFILE"] == 0:
            continue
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
        "noise-trace": 0, "noise-txrx-pixel": 0,
        "noise-txrx-dsp": 1, "noise-txrx-iq": 2,
        "sys-cv-rf-iq": 3, "sys-iq-filter": 4, "display-iq-filter": 4,
        "display-cv-rf-iq": 5, "send-timing": 6,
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
