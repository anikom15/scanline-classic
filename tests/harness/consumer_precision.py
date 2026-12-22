"""Compare production consumer arithmetic with a narrowed FP32 control."""

from dataclasses import dataclass
from fractions import Fraction
import hashlib
import math
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from experiments.harness import pseudo64_profile_geometry_experiment as geometry
from experiments.harness import pseudo64_raster_experiment as raster
from experiments.harness import pseudo64_width_experiment as width
from harness import timing_texture
from harness import vulkan_compute


@dataclass(frozen=True)
class Case:
    """Finite in-range consumer inputs; family zero is display, one bandlimit."""

    label: str
    family: int
    input_width: float
    output_width: float
    start: float
    x: float
    shift: float
    base_width: float
    clocks: float
    stored: float
    height: float


@dataclass(frozen=True)
class DeskewCase:
    """Binary64 width and integer clocks for a bounded physical line start."""

    width_bits: int
    clocks: int
    nominal: int
    stored: int
    physical: float


def line_from(path, prefix):
    """Extract one production statement, rejecting missing or ambiguous matches."""
    lines = (raster.ROOT / "shaders" / "include" / path).read_text(encoding="utf-8").splitlines()
    matches = [line.strip() for line in lines if line.strip().startswith(prefix)]
    if len(matches) != 1:
        raise ValueError(f"{path}: expected one statement starting {prefix!r}, found {len(matches)}")
    return matches[0]


def compile_reference():
    """Compile real consumer expressions and production precomputation functions."""
    display = "display-ybr-filter.inc"
    rgb = "display-rgb-filter.inc"
    statements = ("double field_output_index =", "double input_sample_pos =",
                  "double input_pos_floor =", "int input_index_int =", "float frac_offset =")
    display_lines = [line_from(display, prefix) for prefix in statements]
    rgb_lines = [line_from(rgb, prefix) for prefix in statements]
    if display_lines != rgb_lines:
        raise ValueError("RGB and component display mapping expressions differ")
    band = "sys-bandlimit-filter.inc"
    band_lines = [line_from(band, prefix) for prefix in statements[1:]]
    source = """#version 450
#extension GL_GOOGLE_include_directive : require
#include "timing-profiles.inc"
#include "contract.inc"
layout(local_size_x = 1) in;
layout(set = 0, binding = 0, std430) buffer Results { uint words[]; } results;
void main() {
    uint base = gl_GlobalInvocationID.x * 19u;
    double InputFrameWidth = packDouble2x32(uvec2(results.words[base + 1u], results.words[base + 2u]));
    double OutputFrameWidth = packDouble2x32(uvec2(results.words[base + 3u], results.words[base + 4u]));
    float start = uintBitsToFloat(results.words[base + 7u]);
    float output_x = uintBitsToFloat(results.words[base + 8u]);
    float row_shift_output = uintBitsToFloat(results.words[base + 9u]);
    float base_width = uintBitsToFloat(results.words[base + 10u]);
    float clocks = uintBitsToFloat(results.words[base + 11u]);
    float stored = uintBitsToFloat(results.words[base + 12u]);
    float height = uintBitsToFloat(results.words[base + 13u]);
    float floor_value;
    float fraction;
    float nearest;
    if (results.words[base] == 0u) {
        vec2 line_range = vec2(start, 0.0);
""" + "\n".join("        " + line for line in display_lines) + """
        floor_value = float(input_index_int);
        fraction = frac_offset;
        nearest = float(floor(input_sample_pos + 0.5));
    } else {
        float output_y = start;
        float output_width = 1.0;
        double input_frame_width = InputFrameWidth;
        double output_frame_width = OutputFrameWidth;
""" + "        " + line_from(band, "float field_output_index =") + "\n" \
        + "\n".join("        " + line for line in band_lines) + """
        floor_value = float(input_index_int);
        fraction = frac_offset;
        nearest = float(floor(input_sample_pos + 0.5));
    }
    results.words[base + 14u] = floatBitsToUint(floor_value);
    results.words[base + 15u] = floatBitsToUint(fraction);
    results.words[base + 16u] = floatBitsToUint(nearest);
    results.words[base + 17u] = floatBitsToUint(contract_hsync_sample_offset(clocks, base_width, OutputFrameWidth, stored));
    results.words[base + 18u] = floatBitsToUint(contract_data_length(OutputFrameWidth, height));
}
"""
    directory = vulkan_compute.CACHE / ("consumer-reference-" + hashlib.sha256(source.encode()).hexdigest())
    path = directory / "consumer-reference.comp"
    timing_texture.cache_text(path, source)
    return vulkan_compute.compile_shader(
        path, [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"])


def f64(value):
    """Round an exact fraction to binary64."""
    return float(value)


def oracle(case):
    """Independently round each binary64 operation and the final binary32 results."""
    a = Fraction.from_float
    field = f64(a(case.start) + a(case.x))
    if case.family == 0:
        field = f64(a(field) + a(case.shift))
    product = f64(a(field) * a(case.input_width))
    position = f64(a(product) / a(case.output_width))
    integer = math.floor(position)
    fraction = f64(a(position) - integer)
    nearest = math.floor(f64(a(position) + Fraction(1, 2)))
    sync_product = f64(a(case.clocks) * a(case.output_width))
    sync_quotient = f64(a(sync_product) / a(case.base_width))
    sync = f64(a(sync_quotient) - a(case.stored))
    length = math.ceil(f64(a(case.output_width) * a(case.height)))
    return tuple(raster.float_bits(value) for value in (integer, fraction, nearest, sync, length))


def cases():
    """Build bounded profile-derived and fractional-offset consumer cases."""
    selected = []
    offsets = (0.0, 0.5, -0.5, 2**-20, -2**-20,
               raster.float_from_bits(0x3effffff))
    for mode, (_, base_bits) in enumerate(width.profiles()):
        base_width = raster.float_from_bits(base_bits)
        for rate in (0.001, 13.5, 32.0, 54.0):
            working = width.oracle(width.Case(mode, raster.float_bits(rate), 0, False, 0))
            for family in (0, 1):
                input_width = working if family == 0 else base_width
                output_width = max(1.0, working * 0.5) if family == 0 else working
                for line in (0, 1, 17, 119, 234):
                    clocks = line * base_width
                    stored = math.ceil(float(Fraction.from_float(float(clocks))
                                             * Fraction.from_float(output_width)
                                             / Fraction.from_float(base_width)))
                    for x in (0, 1):
                        if x >= math.ceil(output_width):
                            continue
                        for shift in offsets if family == 0 else (0.0,):
                            if stored + x + shift < 0:
                                continue
                            selected.append(Case(f"mode={mode},rate={rate},line={line}", family,
                                                 input_width, output_width, float(stored), float(x),
                                                 shift, base_width, float(clocks), float(stored), 240.0))
    mode = 5
    rate = 0x4290480f
    base_width = raster.float_from_bits(width.profiles()[mode][1])
    working = width.oracle(width.Case(mode, rate, 0, False, 0))
    selected.append(Case("seed=42031,length-boundary", 0, working, working * 0.5,
                         0.0, 0.0, 0.0, base_width, 0.0, 0.0, 313.0))
    return selected


def compare(selected):
    """Execute the production and FP32 control shaders with identical cases."""
    words = []
    for case in selected:
        raw_input = raster.double_bits(case.input_width)
        raw_output = raster.double_bits(case.output_width)
        words.extend((case.family, raw_input & 0xffffffff, raw_input >> 32,
                      raw_output & 0xffffffff, raw_output >> 32,
                      raster.float_bits(case.input_width), raster.float_bits(case.output_width),
                      *(raster.float_bits(item) for item in (case.start, case.x, case.shift,
                                                            case.base_width, case.clocks,
                                                            case.stored, case.height)),
                      *([0xdeadbeef] * 5)))
    reference = compile_reference()
    candidate = vulkan_compute.compile_shader(
        raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-consumer-float.comp", [])
    raster.require_no_fp64(candidate)
    actual, device = raster.dispatch_words(reference, words, 19)
    control, other = raster.dispatch_words(candidate, words, 19)
    if device != other:
        raise RuntimeError(f"Vulkan devices differ: {device}; {other}")
    return [(case, tuple(actual[i * 19 + 14:i * 19 + 19]),
             tuple(control[i * 19 + 14:i * 19 + 19]), oracle(case))
            for i, case in enumerate(selected)], device


def deskew_cases(random_count=4096):
    """Build profile-derived and synthetic boundary cases, counting unsupported inputs."""
    inputs = set(geometry.boundary_cases(random_count=random_count))
    for case in cases():
        inputs.add((raster.double_bits(case.output_width), int(case.clocks), int(case.base_width)))
    for whole in (1, 100, 2**16, 2**23):
        for fraction in (0.25 + 2**-25, 0.25 + 3 * 2**-25, 0.5, 0.75):
            boundary = whole + fraction
            for value in (math.nextafter(boundary, -math.inf), boundary, math.nextafter(boundary, math.inf)):
                inputs.add((raster.double_bits(value), 1, 1))
    selected = []
    omitted = {"endpoint_limit": 0}
    for bits, clocks, nominal in sorted(inputs):
        value = struct.unpack("<d", struct.pack("<Q", bits))[0]
        product = f64(Fraction.from_float(value) * clocks)
        physical = f64(Fraction.from_float(product) / nominal)
        stored = math.ceil(physical)
        if stored >= 2**24:
            omitted["endpoint_limit"] += 1
        else:
            selected.append(DeskewCase(bits, clocks, nominal, stored, physical))
    return selected, omitted


def compare_deskew(selected):
    """Execute actual FP64 deskew and the bounded FP64-free candidate."""
    words = [word for case in selected
             for word in (case.width_bits & 0xffffffff, case.width_bits >> 32, case.clocks,
                          case.nominal, case.stored, 0xdeadbeef, 0xdeadbeef, 0xdeadbeef)]
    reference = vulkan_compute.compile_shader(
        Path("integration") / "reference-consumer-deskew.comp", [raster.ROOT / "shaders" / "include"],
    )
    candidate = vulkan_compute.compile_shader(
        raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-consumer-deskew.comp",
        [width.generated_width_include(), geometry.generated_geometry_include()],
    )
    raster.require_no_fp64(candidate)
    actual, device = raster.dispatch_words(reference, words, 8)
    proposed, other = raster.dispatch_words(candidate, words, 8)
    if device != other:
        raise RuntimeError(f"Vulkan devices differ: {device}; {other}")
    return [(case, tuple(actual[i * 8 + 5:i * 8 + 8]), tuple(proposed[i * 8 + 5:i * 8 + 8]))
            for i, case in enumerate(selected)], device
