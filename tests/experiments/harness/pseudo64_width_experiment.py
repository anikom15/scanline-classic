"""Compare profile-derived width production with a double-free Vulkan candidate."""

import argparse
from dataclasses import dataclass
from fractions import Fraction
from functools import lru_cache
import hashlib
import json
import math
from pathlib import Path
import random
import re
import statistics
import struct
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from experiments.harness import pseudo64_raster_experiment as raster
from harness import vulkan_compute


@dataclass(frozen=True)
class Case:
    """Mode, binary32 MHz inputs, width path, and uniform raster line."""

    mode: int
    working: int
    output: int
    output_path: bool
    line: int


@lru_cache(maxsize=1)
def profiles():
    """Read independently derived physical clocks and binary32 line widths."""
    data = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(encoding="utf-8"))
    result = [(Fraction(13500000), raster.float_bits(858.0))]
    for profile in data["profiles"]:
        for mode in profile["modes"]:
            clock = (Fraction(mode["pixel_clock_hz"]) if "pixel_clock_hz" in mode
                     else Fraction(str(mode["subcarrier_hz"])) * Fraction(*mode["pixel_clock_multiplier"]))
            width = raster.float_bits(mode["clocks_per_line"])
            if not math.isfinite(float(clock)) or float(clock) < 2**-1022 \
                    or not math.isfinite(raster.float_from_bits(width)) or raster.float_from_bits(width) < 1:
                raise ValueError(f'Unsupported width profile: {profile["name"]}/{mode["name"]}')
            result.append((clock, width))
    return tuple(result)


def generated_width_include():
    """Generate an FP64-free profile lookup using production-rounded clock bits."""
    vulkan_compute.generate_timing_include()
    lines = ["bool experiment_width_profile(int mode, out uint width, out uvec2 clock) {"]
    for mode, (clock, width) in enumerate(profiles()):
        bits = raster.double_bits(float(clock))
        lines.append(f"    if (mode == {mode}) {{ width = {width}u; "
                     f"clock = uvec2({bits & 0xffffffff}u, {bits >> 32}u); return true; }}")
    lines.extend(["    return false;", "}"])
    content = ("\n".join(lines) + "\n").encode("utf-8")
    directory = vulkan_compute.CACHE / ("width-profiles-" + hashlib.sha256(content).hexdigest())
    output = directory / "pseudo64-width-data.inc"
    directory.mkdir(parents=True, exist_ok=True)
    if not output.is_file():
        with tempfile.TemporaryDirectory(prefix="width-profiles-", dir=vulkan_compute.CACHE) as temporary:
            staged = Path(temporary) / output.name
            staged.write_bytes(content)
            vulkan_compute.publish(staged, output)
    if output.read_bytes() != content:
        raise RuntimeError(f"Cached width profile include is invalid: {output}")
    return directory


def cases():
    """Sample all modes, working/output selection and binary32 edge cases."""
    rates = [raster.float_bits(value) for value in (0.0, -1.0, 13.5, 16.0, 32.0, 54.0, 32.125)]
    rates += [1, 0x80000000, 0x7f800000, 0xff800000, 0x7fc00000, 0x7f7fffff]
    selected = []
    for mode in range(len(profiles())):
        for rate in rates:
            for output_path, output in ((False, 0), (True, 0), (True, raster.float_bits(16.0))):
                selected.append(Case(mode, rate, output, output_path, 237))
        for output in (raster.float_bits(-1), 0x7f800000, 0xff800000, 0x7fc00000, 1):
            selected.append(Case(mode, raster.float_bits(32), output, True, 234))
        for midpoint in (0x3f801000, 0x3f803000):
            for rate in (midpoint - 1, midpoint, midpoint + 1):
                selected.append(Case(mode, rate, 0, False, 237))
        clock, base = profiles()[mode]
        for target in (1, 2, 1024, 2**24, 2**31):
            nominal = raster.float_bits(target * float(clock) / raster.float_from_bits(base) / 1e6)
            for rate in (nominal - 1, nominal, nominal + 1):
                selected.append(Case(mode, rate, 0, False, 0 if target >= 2**24 else 237))
        for line in (233, 234, 235, 236, 237, 238):
            selected.append(Case(mode, raster.float_bits(32), 0, False, line))
        for line in (1, 3, 7, 234, 237, 313):
            for boundary in (97, 4096, 479933, 486086, 8388608):
                nominal = raster.float_bits(boundary / line * float(clock)
                                            / raster.float_from_bits(base) / 1e6)
                for rate in (nominal - 1, nominal, nominal + 1):
                    selected.append(Case(mode, rate, 0, False, line))
    for mode in (-1, len(profiles())):
        selected.append(Case(mode, raster.float_bits(32), 0, False, 237))
    rng = random.Random(12479)
    for _ in range(2048):
        mode = rng.randrange(len(profiles()))
        rate = raster.float_bits(rng.uniform(0.01, 128.0))
        selected.append(Case(mode, rate, 0, False, rng.randrange(314)))
    return selected


def oracle(case, physical=False):
    """Model the binary32 rate conversion and independently derived width."""
    catalog = profiles()
    if not 0 <= case.mode < len(catalog):
        return math.nan
    clock, base_bits = catalog[case.mode]
    base = Fraction.from_float(raster.float_from_bits(base_bits))
    working = raster.float_from_bits(case.working)
    output = raster.float_from_bits(case.output)
    requested = output if case.output_path and output > 0 else working
    if not requested > 0:
        return base if physical else float(base)
    try:
        hz = raster.float_from_bits(raster.float_bits(requested * 1e6))
    except OverflowError:
        hz = math.inf
    if math.isinf(hz):
        return math.inf
    denominator = clock if physical else Fraction.from_float(float(clock))
    width = base * Fraction.from_float(hz) / denominator
    return max(Fraction(1), width) if physical else max(1.0, float(width))


def decode_double(words, offset):
    """Decode a little-endian binary64 stored in two uint words."""
    return struct.unpack("<d", struct.pack("<II", words[offset], words[offset + 1]))[0]


def same_float(a, b):
    """Compare IEEE classifications and values, ignoring NaN payload and zero sign."""
    return (math.isnan(a) and math.isnan(b)) or a == b


def encode(selected):
    """Encode fixed-size storage records; output slots contain poison values."""
    words = []
    for case in selected:
        words.extend((case.mode & 0xffffffff, case.working, case.output, int(case.output_path),
                      raster.float_bits(case.line), *([0xdeadbeef] * 9)))
    return words


def run_reference(selected):
    """Execute the actual generated profile, FP64 width and pack routines."""
    include = raster.ROOT / "shaders" / "include"
    shader = vulkan_compute.compile_shader(
        Path("integration") / "reference-profile-width.comp",
        [vulkan_compute.generate_timing_include(), include],
    )
    return raster.dispatch_words(shader, encode(selected), 14)


def run_candidate(selected):
    """Execute the double-free producer and its direct raster consumer."""
    shader = vulkan_compute.compile_shader(
        raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-profile-width.comp", [generated_width_include()]
    )
    raster.require_no_fp64(shader)
    return raster.dispatch_words(shader, encode(selected), 14)


def division_cases(random_count=16384):
    """Generate bounded synthetic operands and near-halfway binary64 quotients."""
    rng = random.Random(42027)
    selected = []
    for _ in range(random_count):
        base_exponent = rng.randrange(0, 16)
        rate_exponent = rng.randrange(12, 27)
        target_exponent = rng.randrange(0, 31)
        base = ((base_exponent + 127) << 23) | rng.getrandbits(23)
        rate = ((rate_exponent + 127) << 23) | rng.getrandbits(23)
        clock_exponent = base_exponent + rate_exponent - target_exponent
        clock = ((clock_exponent + 1023) << 52) | rng.getrandbits(52)
        selected.append((base, rate, clock))
    for exponent in range(31):
        for low in (0, 1, rng.getrandbits(52)):
            base = raster.float_bits(858.0)
            rate = raster.float_bits(32000000.0)
            product = Fraction.from_float(raster.float_from_bits(base)) * Fraction.from_float(raster.float_from_bits(rate))
            target_bits = ((exponent + 1023) << 52) | low
            lower = Fraction.from_float(struct.unpack("<d", struct.pack("<Q", target_bits))[0])
            upper = Fraction.from_float(struct.unpack("<d", struct.pack("<Q", target_bits + 1))[0])
            midpoint = (lower + upper) / 2
            nearest_clock = raster.double_bits(float(product / midpoint))
            for clock in range(nearest_clock - 2, nearest_clock + 3):
                selected.append((base, rate, clock))
    return selected


def compare_division(selected):
    """Compare synthetic limb division with FP64 GPU operations and exact arithmetic."""
    words = [word for base, rate, clock in selected
             for word in (base, rate, clock & 0xffffffff, clock >> 32, 0xdeadbeef, 0xdeadbeef)]
    reference_shader = vulkan_compute.compile_shader(raster.EXPERIMENT_SHADERCASES / "unit" / "reference-width-divide.comp", [])
    candidate_shader = vulkan_compute.compile_shader(
        raster.EXPERIMENT_SHADERCASES / "unit" / "pseudo64-width-divide.comp", [generated_width_include()]
    )
    raster.require_no_fp64(candidate_shader)
    reference, device = raster.dispatch_words(reference_shader, words, 6)
    candidate, candidate_device = raster.dispatch_words(candidate_shader, words, 6)
    if device != candidate_device:
        raise RuntimeError("Division shaders ran on different Vulkan devices")
    result = {"device": device, "cases": len(selected), "candidate_mismatch": 0,
              "reference_oracle_mismatch": 0, "max_candidate_ulp": 0, "examples": {}}
    for index, (base, rate, clock_bits) in enumerate(selected):
        start = index * 6
        reference_bits = reference[start + 4] | reference[start + 5] << 32
        candidate_bits = candidate[start + 4] | candidate[start + 5] << 32
        clock = struct.unpack("<d", struct.pack("<Q", clock_bits))[0]
        exact = (Fraction.from_float(raster.float_from_bits(base))
                 * Fraction.from_float(raster.float_from_bits(rate)) / Fraction.from_float(clock))
        oracle_bits = raster.double_bits(max(1.0, float(exact)))
        for label, actual, expected in (("candidate_mismatch", candidate_bits, reference_bits),
                                        ("reference_oracle_mismatch", reference_bits, oracle_bits)):
            if actual != expected:
                result[label] += 1
                result["examples"].setdefault(label, {
                    "base_bits": hex(base), "rate_bits": hex(rate), "clock_bits": hex(clock_bits),
                    "reference_bits": hex(reference_bits), "candidate_bits": hex(candidate_bits),
                    "oracle_bits": hex(oracle_bits),
                })
        result["max_candidate_ulp"] = max(result["max_candidate_ulp"], abs(candidate_bits - reference_bits))
    return result


def packing_cases(random_count=16384):
    """Cover high/low rounding transitions and seeded widths in the transport range."""
    rng = random.Random(42028)
    discarded = {0, 1, (1 << 28) - 1, 1 << 28, (1 << 28) + 1, (1 << 29) - 1}
    for exponent in range(24, 28):
        midpoint = (1 << exponent) + (1 << (exponent - 24))
        for delta in (-1, 0, 1):
            residual = midpoint + delta
            discarded.update((residual, (1 << 29) - residual))
    selected = []
    for exponent in range(31):
        for high in (0, 1, (1 << 23) - 1, rng.getrandbits(23)):
            for low in sorted(discarded):
                selected.append(((exponent + 1023) << 52) | (high << 29) | low)
    selected.extend((((rng.randrange(31) + 1023) << 52) | rng.getrandbits(52))
                    for _ in range(random_count))
    endpoint = raster.double_bits(float(2**31))
    selected.extend((endpoint - 1, endpoint, endpoint + 1))
    return selected


def packing_oracle(bits):
    """Round exact binary64 residuals independently into three binary32 values."""
    width = struct.unpack("<d", struct.pack("<Q", bits))[0]
    remainder = Fraction.from_float(width)
    parts = []
    for _ in range(3):
        part = raster.float_bits(float(remainder))
        parts.append(part)
        remainder -= Fraction.from_float(raster.float_from_bits(part))
    return parts


def subnormal_cases():
    """Sample signed subnormal bit boundaries and the adjacent normal values."""
    positive = {0, 0x7fffff, 0x800000, 0x800001}
    for exponent in range(23):
        boundary = 1 << exponent
        positive.update(value for value in (boundary - 1, boundary, boundary + 1)
                        if 0 <= value <= 0x800001)
    return sorted(positive) + [value | 0x80000000 for value in sorted(positive)]


def subnormal_study():
    """Report input-comparison and conversion behavior without assuming denormal support."""
    rates = subnormal_cases()
    words = [word for rate in rates for word in (rate, 0xdeadbeef, 0xdeadbeef)]
    shader = vulkan_compute.compile_shader(raster.EXPERIMENT_SHADERCASES / "unit" / "width-rate-subnormal.comp", [])
    output, device = raster.dispatch_words(shader, words, 3)
    result = {"device": device, "cases": len(rates), "positive_subnormal_cases": 0,
              "positive_subnormal_compared_as_zero": 0, "positive_normal_compared_as_zero": 0,
              "hz_conversion_differences": 0, "examples": {}}
    for index, bits in enumerate(rates):
        value = raster.float_from_bits(bits)
        comparison, hz_bits = output[index * 3 + 1:index * 3 + 3]
        subnormal = bits & 0x80000000 == 0 and 0 < bits < 0x800000
        if subnormal:
            result["positive_subnormal_cases"] += 1
            if not comparison:
                result["positive_subnormal_compared_as_zero"] += 1
        if 0x800000 <= bits <= 0x800001 and not comparison:
            result["positive_normal_compared_as_zero"] += 1
        expected_hz = raster.float_bits(value * 1e6)
        if not same_float(raster.float_from_bits(hz_bits), raster.float_from_bits(expected_hz)):
            result["hz_conversion_differences"] += 1
            result["examples"].setdefault("hz_conversion", {
                "rate_bits": hex(bits), "gpu_bits": hex(hz_bits), "gradual_bits": hex(expected_hz),
            })
    selection = [
        Case(mode, rate, output_rate, output_path, 0)
        for mode in (0, 1, 2)
        for rate in rates
        for output_rate, output_path in ((0, False), (0, True), (raster.float_bits(32), True))
    ]
    selection.extend(
        Case(mode, raster.float_bits(32), rate, True, 0)
        for mode in (0, 1, 2) for rate in rates
    )
    result["selection"] = compare(selection)
    if result["selection"]["device"] != device:
        raise RuntimeError("Subnormal tests ran on different Vulkan devices")
    return result


def compare_packing(selected):
    """Compare component rounding and reconstruction with FP64 GPU and rational oracles."""
    words = [word for bits in selected for word in (bits & 0xffffffff, bits >> 32, 0, 0, 0, 0)]
    reference_shader = vulkan_compute.compile_shader(
        Path("unit") / "frame-width.comp", [raster.ROOT / "shaders" / "include"]
    )
    candidate_shader = vulkan_compute.compile_shader(
        raster.EXPERIMENT_SHADERCASES / "unit" / "pseudo64-width-pack.comp", [generated_width_include()]
    )
    raster.require_no_fp64(candidate_shader)
    reference, device = raster.dispatch_words(reference_shader, words, 6)
    candidate, candidate_device = raster.dispatch_words(candidate_shader, words, 6)
    if device != candidate_device:
        raise RuntimeError("Packing shaders ran on different Vulkan devices")
    result = {"device": device, "cases": len(selected), "in_range": 0,
              "candidate_mismatch": 0, "reference_oracle_mismatch": 0,
              "candidate_reconstruction_mismatch": 0, "reference_reconstruction_mismatch": 0,
              "zero_sign_differences": 0, "examples": {}}
    for index, bits in enumerate(selected):
        start = index * 6
        ref_parts = reference[start + 2:start + 5]
        got_parts = candidate[start + 2:start + 5]
        oracle_parts = packing_oracle(bits)
        for label, actual, expected in (("candidate_mismatch", got_parts, ref_parts),
                                        ("reference_oracle_mismatch", ref_parts, oracle_parts)):
            if not all(same_float(raster.float_from_bits(a), raster.float_from_bits(b))
                       for a, b in zip(actual, expected)):
                result[label] += 1
                result["examples"].setdefault(label, {
                    "width_bits": hex(bits), "reference": list(map(hex, ref_parts)),
                    "candidate": list(map(hex, got_parts)), "oracle": list(map(hex, oracle_parts)),
                })
        result["zero_sign_differences"] += sum(
            a != b and raster.float_from_bits(a) == 0.0 and raster.float_from_bits(b) == 0.0
            for a, b in zip(got_parts, ref_parts)
        )
        if bits <= raster.double_bits(float(2**31)):
            result["in_range"] += 1
            width = Fraction.from_float(struct.unpack("<d", struct.pack("<Q", bits))[0])
            reconstructed = sum((Fraction.from_float(raster.float_from_bits(part)) for part in got_parts), Fraction())
            if reconstructed != width:
                result["candidate_reconstruction_mismatch"] += 1
                result["examples"].setdefault("candidate_reconstruction_mismatch", {
                    "width_bits": hex(bits), "candidate": list(map(hex, got_parts)),
                })
            if reference[start] | reference[start + 1] << 32 != bits:
                result["reference_reconstruction_mismatch"] += 1
                result["examples"].setdefault("reference_reconstruction_mismatch", {"width_bits": hex(bits)})
    return result


def compare(selected):
    """Compare actual producer/consumer results against both independent clocks."""
    reference, device = run_reference(selected)
    candidate, candidate_device = run_candidate(selected)
    if candidate_device != device:
        raise RuntimeError("Reference and candidate ran on different Vulkan devices")
    counts = {
        "width_mismatch": 0, "oracle_mismatch": 0, "clock_mismatch": 0,
        "parts_bits_mismatch": 0, "reconstruction_mismatch": 0,
        "raster_mismatch": 0, "raster_oracle_mismatch": 0,
        "raster_omitted": 0, "physical_width_difference": 0, "physical_boundary_difference": 0,
        "physical_rounded_width_difference": 0, "physical_boundary_difference_without_subnormal": 0,
        "subnormal_oracle_mismatch": 0, "in_transport_range": 0, "raster_compared": 0,
        "finite": 0, "infinite": 0, "nan": 0,
    }
    examples = {}
    max_width_ulp = 0

    def record(name, case, ref, got):
        """Count a mismatch and retain its first reproducible input."""
        counts[name] += 1
        if name not in examples:
            examples[name] = {"case": repr(case), "reference": repr(ref), "candidate": repr(got)}

    for index, case in enumerate(selected):
        start = index * 14
        ref = reference[start:start + 14]
        got = candidate[start:start + 14]
        width = decode_double(ref, 5)
        candidate_width = decode_double(got, 5)
        expected = oracle(case)
        physical = oracle(case, physical=True)
        counts["nan" if math.isnan(width) else "infinite" if math.isinf(width) else "finite"] += 1
        if not same_float(width, candidate_width):
            record("width_mismatch", case, width.hex(), candidate_width.hex())
            if math.isfinite(width) and math.isfinite(candidate_width) and width >= 0 and candidate_width >= 0:
                max_width_ulp = max(max_width_ulp, abs(raster.double_bits(width) - raster.double_bits(candidate_width)))
        if not same_float(width, expected):
            record("oracle_mismatch", case, expected, width)
            selected_rate = (case.output if case.output_path and raster.float_from_bits(case.output) > 0
                             else case.working)
            if 0 < selected_rate < 0x800000:
                counts["subnormal_oracle_mismatch"] += 1
        if 0 <= case.mode < len(profiles()):
            expected_clock = float(profiles()[case.mode][0])
            if not same_float(decode_double(ref, 7), expected_clock) or ref[7:9] != got[7:9]:
                record("clock_mismatch", case, expected_clock, (decode_double(ref, 7), decode_double(got, 7)))
        elif not math.isnan(decode_double(ref, 7)) or not math.isnan(decode_double(got, 7)):
            record("clock_mismatch", case, math.nan, (decode_double(ref, 7), decode_double(got, 7)))
        ref_parts = [raster.float_from_bits(value) for value in ref[9:12]]
        got_parts = [raster.float_from_bits(value) for value in got[9:12]]
        if not all(same_float(a, b) for a, b in zip(ref_parts, got_parts)):
            record("parts_bits_mismatch", case, ref[9:12], got[9:12])
        if math.isfinite(width) and 1 <= width <= 2**31:
            counts["in_transport_range"] += 1
            represented = sum((Fraction.from_float(value) for value in got_parts), Fraction())
            if represented != Fraction.from_float(width):
                record("reconstruction_mismatch", case, width.hex(), str(represented))
        if isinstance(physical, Fraction) and Fraction.from_float(width) != physical:
            counts["physical_width_difference"] += 1
            if width != float(physical):
                counts["physical_rounded_width_difference"] += 1
        ref_start, ref_end = (raster.float_from_bits(word) for word in ref[12:14])
        got_start, got_end = (raster.float_from_bits(word) for word in got[12:14])
        if math.isfinite(ref_start) and math.isfinite(ref_end):
            if not math.isfinite(got_start) or not math.isfinite(got_end):
                record("raster_omitted", case, (ref_start, ref_end), (got_start, got_end))
            else:
                counts["raster_compared"] += 1
                if (ref_start, ref_end) != (got_start, got_end):
                    record("raster_mismatch", case, (ref_start, ref_end), (got_start, got_end))
                exact_start = math.ceil(float(Fraction.from_float(width) * case.line))
                exact_end = math.ceil(float(Fraction.from_float(width) * (case.line + 1)))
                if (ref_start, ref_end) != (exact_start, exact_end):
                    record("raster_oracle_mismatch", case, (exact_start, exact_end), (ref_start, ref_end))
                if isinstance(physical, Fraction):
                    physical_range = (math.ceil(physical * case.line), math.ceil(physical * (case.line + 1)))
                    if physical_range != (ref_start, ref_end):
                        counts["physical_boundary_difference"] += 1
                        if same_float(width, expected):
                            counts["physical_boundary_difference_without_subnormal"] += 1
    return {"device": device, "cases": len(selected), **counts,
            "max_candidate_width_ulp": max_width_ulp, "examples": examples}


def prepare_retroarch():
    """Stage a self-contained, generated-profile compilation probe under var."""
    data = generated_width_include() / "pseudo64-width-data.inc"
    source = raster.EXPERIMENT_SHADERCASES
    paths = [
        Path("integration") / "pseudo64-profile-width.slang",
        Path("integration") / "pseudo64-profile-width.inc",
        Path("integration") / "pseudo64-raster.inc",
        Path("unit") / "pseudo64-mod.inc",
    ]
    contents = [(path, (source / path).read_bytes()) for path in paths]
    contents.append((Path("integration") / data.name, data.read_bytes()))
    digest = hashlib.sha256()
    for path, content in contents:
        digest.update(str(path).encode("utf-8") + b"\0" + content + b"\0")
    directory = raster.ROOT / "var" / "pseudo64-width-compilation" / digest.hexdigest()
    for path, content in contents:
        target = directory / path
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            if target.read_bytes() != content:
                raise RuntimeError(f"Staged compilation probe differs: {target}")
        else:
            target.write_bytes(content)
    return raster.prepare_retroarch(directory, directory / paths[0])


def benchmark():
    """Measure isolated producer-plus-uniform-raster dispatches on Vulkan."""
    include = raster.ROOT / "shaders" / "include"
    shaders = {
        "fp64": vulkan_compute.compile_shader(
            Path("integration") / "reference-profile-width.comp",
            [vulkan_compute.generate_timing_include(), include],
        ),
        "limbs": vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-profile-width.comp", [generated_width_include()]
        ),
    }
    raster.require_no_fp64(shaders["limbs"])
    representative = [
        Case(mode, raster.float_bits(rate), 0, False, 237)
        for mode in range(len(profiles())) for rate in (13.5, 16, 32, 54)
    ]
    adversarial = [case for case in cases()
                   if case.line in (234, 237) and 0 < case.mode < len(profiles())
                   and 0 < raster.float_from_bits(case.working) < 1000 and not case.output_path]
    workloads = {"representative": representative, "boundary_inputs": adversarial}
    report = {}
    device = None
    for label, inputs in workloads.items():
        selected = [inputs[index % len(inputs)] for index in range(1024)]
        words = encode(selected)
        data = struct.pack(f"<{len(words)}I", *words)
        report[label] = {"invocations": len(selected)}
        for name, shader in shaders.items():
            samples = []
            for attempt in range(7):
                _, metadata = vulkan_compute.execute(shader, data, len(selected), timestamps=True)
                current = next((line for line in metadata.splitlines() if line.startswith("Vulkan GPU ")), None)
                match = re.search(r"^GPU dispatch nanoseconds: (\d+)$", metadata, re.MULTILINE)
                if current is None or match is None:
                    raise RuntimeError(f"Missing Vulkan timestamp or device metadata: {metadata}")
                if device is not None and current != device:
                    raise RuntimeError("Benchmark dispatches ran on different Vulkan devices")
                device = current
                if attempt >= 2:
                    samples.append(int(match.group(1)))
            report[label][name] = {
                "median_ns": statistics.median(samples), "min_ns": min(samples),
                "max_ns": max(samples), "samples_ns": samples,
            }
    return {"device": device, "scope": "single compute dispatch; two warmups and five measured runs",
            "workloads": report}


def main():
    """Collect production reference cases for the width experiment."""
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--reference-only", action="store_true", help="run only the production FP64 reference")
    action.add_argument("--prepare-retroarch", action="store_true", help="stage a single-pass compilation probe")
    action.add_argument("--benchmark", action="store_true", help="measure isolated GPU dispatch timestamps")
    action.add_argument("--arithmetic-study", action="store_true", help="compare synthetic division and packing")
    action.add_argument("--subnormal-study", action="store_true", help="measure rate comparison and selection")
    args = parser.parse_args()
    if args.prepare_retroarch:
        preset, configuration = prepare_retroarch()
        print(f"Preset: {preset}\nPortable configuration: {configuration}")
        return
    if args.benchmark:
        print(json.dumps(benchmark(), indent=2))
        return
    if args.arithmetic_study:
        print(json.dumps({"division": compare_division(division_cases()),
                          "packing": compare_packing(packing_cases())}, indent=2))
        return
    if args.subnormal_study:
        print(json.dumps(subnormal_study(), indent=2))
        return
    selected = cases()
    if args.reference_only:
        output, device = run_reference(selected)
        classifications = {"finite": 0, "infinite": 0, "nan": 0}
        for index in range(len(selected)):
            value = decode_double(output, index * 14 + 5)
            category = "nan" if math.isnan(value) else "infinite" if math.isinf(value) else "finite"
            classifications[category] += 1
        result = {"device": device, "cases": len(selected), "classifications": classifications}
    else:
        result = compare(selected)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
