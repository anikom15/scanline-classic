"""Compare integer-field phase with the real GPU contract and a rational oracle."""

import argparse
from dataclasses import dataclass, replace
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import random
import re
import statistics
import struct
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from experiments.harness import pseudo64_phase_experiment as modular
from experiments.harness import pseudo64_raster_experiment as raster
from harness import vulkan_compute


@dataclass(frozen=True)
class Case:
    """Profile-derived inputs for the field-phase experiment."""

    label: str
    mode: int
    height: int
    frame: int
    field_odd: int
    even: int
    odd: int
    numerator: int
    denominator: int
    first_odd: bool
    receiver_parts: tuple[int, int, int] | None = None
    phase_zero: float = 0.0


def generated_profile_include():
    """Generate an FP64-free experimental profile lookup under the Vulkan cache."""
    vulkan_compute.generate_timing_include()
    document = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(encoding="utf-8"))
    lines = [
        "struct ExperimentProfile {",
        "    uvec2 even_clocks; uvec2 odd_clocks; uvec2 carrier_ticks;",
        "    uvec2 pixel_numerator; uvec2 pixel_denominator;",
        "    bool fixed_clock; bool first_odd;",
        "};",
        "bool experiment_profile(int mode, float height, out ExperimentProfile profile) {",
    ]

    def literal(value):
        """Render a bounded integer as two GLSL limbs."""
        if not 0 <= value < modular.LIMIT:
            raise ValueError(f"Experimental profile integer outside range: {value}")
        low, high = modular.limbs(value)
        return f"uvec2({low}u, {high}u)"

    mode_id = 0
    for profile in document["profiles"]:
        for mode in profile["modes"]:
            mode_id += 1
            name = f'{profile["name"]}/{mode["name"]}'
            clocks = mode["field_clocks"]
            scans = {}
            for scan, fields in clocks.items():
                scans[scan] = {}
                for parity, value in fields.items():
                    count = Fraction(*value) if isinstance(value, list) else Fraction(value)
                    if count.denominator != 1:
                        raise ValueError(f"{name}/{scan}/{parity}: non-integral field clocks are unsupported")
                    scans[scan][parity] = int(count)
            threshold = mode["raster"].get("interlace_height_threshold", 2147483647)
            ticks = Fraction(str(mode.get("subcarrier_hz", 0))) * 100000
            if ticks.denominator != 1:
                raise ValueError(f"{name}: carrier frequency is not an integer number of ticks")
            fixed = "pixel_clock_hz" in mode
            pixel = Fraction(mode["pixel_clock_hz"]) if fixed else Fraction(*mode["pixel_clock_multiplier"])
            lines.extend([f"    if (mode == {mode_id}) {{", f"        bool interlaced = height > {float(threshold):.1f};"])
            if "interlaced" not in scans:
                lines.append("        if (interlaced) return false;")
            interlaced = scans.get("interlaced", scans["progressive"])
            for parity in ("even", "odd"):
                field = f"{parity}_clocks"
                lines.append(
                    f"        profile.{field} = interlaced ? {literal(interlaced[parity])}"
                    f" : {literal(scans['progressive'][parity])};"
                )
            lines.extend([
                f"        profile.carrier_ticks = {literal(int(ticks))};",
                f"        profile.pixel_numerator = {literal(pixel.numerator)};",
                f"        profile.pixel_denominator = {literal(pixel.denominator)};",
                f"        profile.fixed_clock = {'true' if fixed else 'false'};",
                f"        profile.first_odd = {'true' if mode['first_field'] == 'odd' else 'false'};",
                "        return true;",
                "    }",
            ])
    lines.extend(["    return false;", "}"])
    content = ("\n".join(lines) + "\n").encode("utf-8")
    directory = vulkan_compute.CACHE / ("phase-profiles-" + hashlib.sha256(content).hexdigest())
    output = directory / "pseudo64-profile-data.inc"
    directory.mkdir(parents=True, exist_ok=True)
    if not output.is_file():
        with tempfile.TemporaryDirectory(prefix="phase-profiles-", dir=vulkan_compute.CACHE) as temporary:
            staged = Path(temporary) / output.name
            staged.write_bytes(content)
            vulkan_compute.publish(staged, output)
    if output.read_bytes() != content:
        raise RuntimeError(f"Cached experimental profile include is invalid: {output}")
    return directory


def prepare_generated_retroarch():
    """Stage an isolated generated-profile compilation probe under var."""
    data = generated_profile_include() / "pseudo64-profile-data.inc"
    source = raster.EXPERIMENT_SHADERCASES
    paths = [
        Path("integration") / "pseudo64-generated-phase.slang",
        Path("integration") / "pseudo64-profile-phase.inc",
        Path("integration") / "pseudo64-field-phase.inc",
        Path("integration") / "pseudo64-raster.inc",
        Path("unit") / "pseudo64-mod.inc",
    ]
    contents = [(path, (source / path).read_bytes()) for path in paths]
    contents.append((Path("integration") / data.name, data.read_bytes()))
    digest = hashlib.sha256()
    for path, content in contents:
        digest.update(str(path).encode("utf-8") + b"\0" + content + b"\0")
    directory = raster.ROOT / "var" / "pseudo64-generated-phase-compilation" / digest.hexdigest()
    for path, content in contents:
        target = directory / path
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            if target.read_bytes() != content:
                raise RuntimeError(f"Staged compilation probe differs: {target}")
        else:
            target.write_bytes(content)
    return raster.prepare_retroarch(directory, directory / paths[0])


def profile_cases():
    """Build cases from JSON; report scans that the raw JSON does not describe."""
    document = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(encoding="utf-8"))
    rng = random.Random(7411)
    frames = [0, 1, 2, 3, 7, 2**24 - 1, 2**24, 2**31 - 1, 2**32 - 1]
    frames.extend(rng.randrange(2**32) for _ in range(8))
    cases, omitted = [], []
    mode_id = 0
    for profile in document["profiles"]:
        for mode in profile["modes"]:
            mode_id += 1
            name = f'{profile["name"]}/{mode["name"]}'
            carrier_ticks = Fraction(str(mode.get("subcarrier_hz", 0))) * 100000
            if carrier_ticks.denominator != 1:
                raise ValueError(f"{name}: carrier frequency is not an integer number of ticks")
            if "pixel_clock_multiplier" in mode:
                ratio = Fraction(*mode["pixel_clock_multiplier"])
                numerator, denominator = (ratio.denominator if carrier_ticks else 0), ratio.numerator
            else:
                numerator = int(carrier_ticks)
                denominator = mode["pixel_clock_hz"] * 100000
            for scan in ("progressive", "interlaced"):
                if scan not in mode["field_clocks"]:
                    omitted.append(f"{name}/{scan}: not specified in raw JSON")
                    continue
                clocks = mode["field_clocks"][scan]
                even = Fraction(*clocks["even"]) if isinstance(clocks["even"], list) else Fraction(clocks["even"])
                odd = Fraction(*clocks["odd"]) if isinstance(clocks["odd"], list) else Fraction(clocks["odd"])
                if even.denominator != 1 or odd.denominator != 1:
                    omitted.append(f"{name}/{scan}: fractional field clocks")
                    continue
                height = 1 if scan == "progressive" else mode["raster"]["interlace_height_threshold"] + 1
                for field_odd in (0, 1):
                    first_odd = (mode["first_field"] == "odd") != bool(field_odd)
                    for frame in frames:
                        cases.append(Case(f"{name}/{scan}", mode_id, height, frame, field_odd,
                                          int(even), int(odd), numerator, denominator, first_odd))
    return cases, omitted


def receiver_profile_cases(cases):
    """Generate bounded PAL-M and PAL-N receiver overrides from profile JSON."""
    document = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(encoding="utf-8"))
    modes = [mode for profile in document["profiles"] for mode in profile["modes"]]
    receivers = ((3, 575611, 0), (3, 582056, 25000))
    frames = {0, 1, 3, 2**24, 2**32 - 1}
    selected, omitted = [], set()
    for case in cases:
        if case.frame not in frames:
            continue
        mode = modes[case.mode - 1]
        for parts in receivers:
            ticks = parts[0] * 100000000000 + parts[1] * 100000 + parts[2]
            if "pixel_clock_multiplier" in mode:
                carrier_ticks = Fraction(str(mode.get("subcarrier_hz", 0))) * 100000
                if carrier_ticks <= 0 or carrier_ticks.denominator != 1:
                    omitted.add(f"{case.label}: carrier ticks cannot form override ratio")
                    continue
                ratio = Fraction(ticks, int(carrier_ticks)) / Fraction(*mode["pixel_clock_multiplier"])
            else:
                ratio = Fraction(ticks, mode["pixel_clock_hz"] * 100000)
            if ratio.numerator >= modular.LIMIT or ratio.denominator >= modular.LIMIT:
                omitted.add(f"{case.label}/{parts}: reduced ratio outside the contract's integer range")
                continue
            selected.append(replace(case, numerator=ratio.numerator, denominator=ratio.denominator,
                                    receiver_parts=parts))
    return selected, sorted(omitted)


def seeded_receiver_cases(cases):
    """Generate mixed receiver overrides and offsets from a deterministic seed."""
    document = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(encoding="utf-8"))
    modes = [mode for profile in document["profiles"] for mode in profile["modes"]]
    rng = random.Random(29017)
    selected, omitted = [], []
    for index in range(1024):
        case = rng.choice(cases)
        mode = modes[case.mode - 1]
        parts = (rng.randrange(11), rng.randrange(1000000), rng.randrange(100000))
        ticks = parts[0] * 100000000000 + parts[1] * 100000 + parts[2]
        if ticks == 0:
            omitted.append(f"seed/29017/{index}: zero receiver")
            continue
        if "pixel_clock_multiplier" in mode:
            carrier = Fraction(str(mode.get("subcarrier_hz", 0))) * 100000
            if carrier <= 0 or carrier.denominator != 1:
                omitted.append(f"seed/29017/{index}: invalid carrier")
                continue
            ratio = Fraction(ticks, int(carrier)) / Fraction(*mode["pixel_clock_multiplier"])
        else:
            ratio = Fraction(ticks, mode["pixel_clock_hz"] * 100000)
        if ratio.numerator >= modular.LIMIT or ratio.denominator >= modular.LIMIT:
            omitted.append(f"seed/29017/{index}: reduced ratio outside the contract's integer range")
            continue
        selected.append(replace(case, numerator=ratio.numerator, denominator=ratio.denominator,
                                receiver_parts=parts, phase_zero=rng.uniform(-720.0, 720.0)))
    return selected, omitted


def wrap_boundary_cases(cases):
    """Sample offsets adjacent to the binary32 value that cancels profile phase."""
    rng = random.Random(9202)
    result = []
    for _ in range(500):
        case = rng.choice(cases)
        offset = -float(oracle(case)) * 360
        if offset == 0:
            continue
        bits = raster.float_bits(offset)
        for delta in (-1, 0, 1):
            result.append(replace(case, phase_zero=raster.float_from_bits(bits + delta)))
    return result


def seeded_offset_cases(cases):
    """Sample deterministic binary32 offsets within a representative range."""
    rng = random.Random(9202)
    return [replace(rng.choice(cases), phase_zero=rng.uniform(-720.0, 720.0)) for _ in range(4096)]


def full_range_offset_cases(cases):
    """Sample finite binary32 offsets across the entire exponent range."""
    rng = random.Random(54021)
    bits = [0x43340000, 0x43340001, 0x43b40000, 0x4affffff, 0x4b000000,
            0x5a000001, 0x7f7fffff]
    bits += [value | 0x80000000 for value in bits]
    while len(bits) < 2048:
        value = rng.getrandbits(32)
        if (value >> 23) & 255 != 255:
            bits.append(value)
    return [replace(rng.choice(cases), phase_zero=raster.float_from_bits(value)) for value in bits]


def normalize_offset(offset):
    """Normalize a binary32 offset exactly into [-180, 180)."""
    value = Fraction.from_float(raster.float_from_bits(raster.float_bits(offset)))
    return float((value + 180) % 360 - 180)


def oracle(case):
    """Compute phase exactly from JSON-derived field clocks and the carrier ratio."""
    first = case.odd if case.first_odd else case.even
    elapsed = (case.frame // 2) * (case.even + case.odd) + (case.frame % 2) * first
    phase = Fraction((elapsed * case.numerator) % case.denominator, case.denominator)
    offset = raster.float_from_bits(raster.float_bits(case.phase_zero))
    return (phase + Fraction.from_float(offset) / 360) % 1


def fraction_float_bits(value):
    """Round a nonnegative rational below one directly to binary32, ties to even."""
    if not 0 <= value < 1:
        raise ValueError(f"Fraction outside [0, 1): {value}")
    if not value:
        return 0
    numerator, denominator = value.numerator, value.denominator
    exponent = numerator.bit_length() - denominator.bit_length()
    if (numerator << -exponent) < denominator:
        exponent -= 1
    if exponent < -126:
        quotient, remainder = divmod(numerator << 149, denominator)
        if 2 * remainder > denominator or (2 * remainder == denominator and quotient & 1):
            quotient += 1
        return quotient
    quotient, remainder = divmod(numerator << (23 - exponent), denominator)
    if 2 * remainder > denominator or (2 * remainder == denominator and quotient & 1):
        quotient += 1
    if quotient == 2**24:
        quotient >>= 1
        exponent += 1
    return ((exponent + 127) << 23) | (quotient - 2**23)


def case_words(cases, generated_profiles=False):
    """Encode phase inputs and poison candidate operands when profiles are generated."""
    if not cases:
        raise ValueError("At least one phase case is required")
    words = []
    for case in cases:
        if not (0 <= case.even < modular.LIMIT and 0 <= case.odd < modular.LIMIT
                and 0 <= case.numerator < modular.LIMIT and 0 < case.denominator < modular.LIMIT
                and 0 <= case.frame < 2**32 and case.field_odd in (0, 1)):
            raise ValueError(f"Unsupported field phase input: {case}")
        words.extend((case.mode, raster.float_bits(case.height), case.frame, case.field_odd))
        for value in (case.even, case.odd, case.numerator, case.denominator):
            words.extend((0xDEADBEEF, 0xDEADBEEF) if generated_profiles else modular.limbs(value))
        parts = case.receiver_parts if case.receiver_parts is not None else (-1, 0, 0)
        words.extend((0xDEADBEEF if generated_profiles else int(case.first_odd),
                      *(raster.float_bits(value) for value in parts),
                      raster.float_bits(case.phase_zero), 0))
    return words


def compare(cases, generated_profiles=False, production_api=False):
    """Dispatch the production phase contract and the bounded limb candidate."""
    words = case_words(cases, generated_profiles)
    include = raster.ROOT / "shaders" / "include"
    generated = vulkan_compute.generate_timing_include()
    reference = vulkan_compute.compile_shader(Path("integration") / "reference-field-phase.comp", [generated, include])
    if production_api:
        candidate = vulkan_compute.compile_shader(
            Path("integration") / "pseudo64-profile-phase.comp", [generated, include])
    elif generated_profiles:
        candidate = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-generated-phase.comp",
            [generated_profile_include()])
    else:
        candidate = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-field-phase.comp", [])
    raster.require_no_fp64(candidate)
    actual, device = raster.dispatch_words(reference, words, 18)
    proposed, candidate_device = raster.dispatch_words(candidate, words, 18)
    if device != candidate_device:
        raise RuntimeError("Phase shaders ran on different Vulkan devices")
    return [
        {"case": case, "oracle": oracle(case), "expected": fraction_float_bits(oracle(case)),
         "fp64": actual[index * 18 + 17], "limbs": proposed[index * 18 + 17]}
        for index, case in enumerate(cases)
    ], device


def summarize(results):
    """Summarize binary32 differences and circular phase errors against the oracle."""
    summary = {}
    for key in ("fp64", "limbs"):
        different = [item for item in results if item[key] != item["expected"]]
        errors = []
        fp64_errors = []
        wrap_equivalent = 0
        for item in results:
            actual = Fraction.from_float(raster.float_from_bits(item[key])) % 1
            distance = abs(actual - item["oracle"])
            errors.append(min(distance, 1 - distance))
            reference = Fraction.from_float(raster.float_from_bits(item["fp64"])) % 1
            distance = abs(actual - reference)
            fp64_errors.append(min(distance, 1 - distance))
        for item in different:
            actual = Fraction.from_float(raster.float_from_bits(item[key])) % 1
            expected = Fraction.from_float(raster.float_from_bits(item["expected"])) % 1
            wrap_equivalent += actual == expected
        summary[key] = {
            "bit_mismatches": len(different),
            "phase_mismatches": sum(
                Fraction.from_float(raster.float_from_bits(item[key])) % 1
                != Fraction.from_float(raster.float_from_bits(item["expected"])) % 1
                for item in results
            ),
            "wrap_equivalent_bit_mismatches": wrap_equivalent,
            "bit_mismatches_vs_fp64": sum(item[key] != item["fp64"] for item in results),
            "max_circular_error_cycles": float(max(errors)),
            "max_circular_error_vs_fp64_cycles": float(max(fp64_errors)),
            "examples": [{
                "label": item["case"].label,
                "frame": item["case"].frame,
                "field_odd": item["case"].field_odd,
                "receiver_parts": item["case"].receiver_parts,
                "phase_zero": item["case"].phase_zero,
                "expected_bits": f'{item["expected"]:08x}',
                "actual_bits": f'{item[key]:08x}',
            } for item in different[:3]],
        }
    return summary


def benchmark():
    """Measure timestamped Vulkan dispatches for representative profile phase cases."""
    cases, _ = profile_cases()
    overrides, omitted = receiver_profile_cases(cases)
    if omitted:
        raise RuntimeError(f"Cannot benchmark omitted receiver cases: {omitted}")
    workloads = {
        "profile_carrier": [case for case in cases if case.frame in (1, 2**32 - 1)],
        "receiver_override": [case for case in overrides if case.frame in (1, 2**32 - 1)],
        "large_offset_normalization": [case for case in cases if case.frame in (1, 2**32 - 1)],
    }
    include = raster.ROOT / "shaders" / "include"
    profile_shaders = {
        "fp64": vulkan_compute.compile_shader(
            Path("integration") / "reference-field-phase.comp", [vulkan_compute.generate_timing_include(), include]
        ),
        "limbs": vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-generated-phase.comp", [generated_profile_include()]
        ),
    }
    synthetic_shaders = {
        "fp64": vulkan_compute.compile_shader(
            Path("integration") / "reference-synthetic-phase.comp", [vulkan_compute.generate_timing_include(), include]
        ),
        "limbs": vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-synthetic-phase.comp", [generated_profile_include()]
        ),
    }
    raster.require_no_fp64(profile_shaders["limbs"])
    raster.require_no_fp64(synthetic_shaders["limbs"])
    report = {}
    device = None
    encoded = {}
    for label, inputs in workloads.items():
        offset = raster.float_from_bits(0x7f7fffff) if label == "large_offset_normalization" else 0.1
        selected = [replace(inputs[index % len(inputs)], phase_zero=offset) for index in range(1024)]
        encoded[label] = (case_words(selected, generated_profiles=True), profile_shaders, offset)
    stress = []
    for index in range(1024):
        stress.extend((0, 0, index * 4096, 0, *modular.limbs(357368), *modular.limbs(357364),
                       *modular.limbs(225851433717), 6, 1, 1,
                       *(raster.float_bits(value) for value in (3.0, 654352.0, 96162.0)),
                       raster.float_bits(0.1), 0))
    encoded["synthetic_fibonacci_gcd"] = (stress, synthetic_shaders, 0.1)
    for label, (words, shaders, offset) in encoded.items():
        data = struct.pack(f"<{len(words)}I", *words)
        count = len(words) // 18
        report[label] = {"invocations": count, "phase_zero": offset}
        for key, shader in shaders.items():
            samples = []
            for attempt in range(7):
                _, metadata = vulkan_compute.execute(shader, data, count, timestamps=True)
                lines = metadata.splitlines()
                current = next((line for line in lines if line.startswith("Vulkan GPU ")), None)
                match = re.search(r"^GPU dispatch nanoseconds: (\d+)$", metadata, re.MULTILINE)
                if current is None or match is None:
                    raise RuntimeError(f"Missing Vulkan timestamp or device metadata: {metadata}")
                if device is not None and current != device:
                    raise RuntimeError("Benchmark dispatches ran on different Vulkan devices")
                device = current
                if attempt >= 2:
                    samples.append(int(match.group(1)))
            report[label][key] = {
                "median_ns": statistics.median(samples),
                "min_ns": min(samples),
                "max_ns": max(samples),
                "samples_ns": samples,
            }
    return {"device": device, "scope": "single compute dispatch; two warmups and five measured runs", "workloads": report}


def main():
    """Run the bounded profile experiment or prepare its compilation probe."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prepare-retroarch", action="store_true", help="prepare a single-pass compilation probe")
    parser.add_argument("--generated-profiles", action="store_true", help="derive profile operands on the GPU")
    parser.add_argument("--benchmark", action="store_true", help="measure bounded Vulkan dispatch timestamps")
    args = parser.parse_args()
    if args.benchmark and args.prepare_retroarch:
        parser.error("--benchmark and --prepare-retroarch cannot be combined")
    if args.benchmark:
        print(json.dumps(benchmark(), indent=2))
        return
    if args.prepare_retroarch:
        if args.generated_profiles:
            preset, configuration = prepare_generated_retroarch()
        else:
            preset, configuration = raster.prepare_retroarch(
                raster.ROOT / "var" / "pseudo64-field-phase-compilation" / "experiments",
                raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-field-phase.slang",
            )
        print(f"Preset: {preset}\nPortable configuration: {configuration}")
        return
    cases, omitted = profile_cases()
    results, device = compare(cases, args.generated_profiles)
    overrides, override_omitted = receiver_profile_cases(cases)
    override_results, override_device = compare(overrides, args.generated_profiles)
    if device != override_device:
        raise RuntimeError("Profile and receiver override comparisons ran on different Vulkan devices")
    offset_cases = [
        replace(case, phase_zero=offset)
        for case in cases if case.frame in (1, 2**32 - 1)
        for offset in (-180.0, -1.0, 0.1, 1.0, 180.0)
    ]
    offset_results, offset_device = compare(offset_cases, args.generated_profiles)
    if device != offset_device:
        raise RuntimeError("Profile and offset comparisons ran on different Vulkan devices")
    wrap_cases = wrap_boundary_cases(cases)
    wrap_results, wrap_device = compare(wrap_cases, args.generated_profiles)
    random_cases = seeded_offset_cases(cases)
    random_results, random_device = compare(random_cases, args.generated_profiles)
    receiver_random, receiver_omitted = seeded_receiver_cases(cases)
    receiver_results, receiver_device = compare(receiver_random, args.generated_profiles)
    full_range_cases = full_range_offset_cases(cases)
    full_range_results, full_range_device = compare(full_range_cases, args.generated_profiles)
    normalized_cases = [replace(case, phase_zero=normalize_offset(case.phase_zero)) for case in full_range_cases]
    normalized_results, normalized_device = compare(normalized_cases, args.generated_profiles)
    normalized_reference = [
        dict(item, fp64=reference["fp64"]) for item, reference in zip(full_range_results, normalized_results)
    ]
    if any(current != device for current in (wrap_device, random_device, receiver_device,
                                             full_range_device, normalized_device)):
        raise RuntimeError("Offset stress comparisons ran on different Vulkan devices")
    print(json.dumps({
        "status": "bounded integer-field experiment; not a complete phase implementation",
        "gpu_generated_profiles": args.generated_profiles,
        "device": device,
        "cases": len(cases),
        "omitted_scans": omitted,
        "comparison_with_exact_rational": summarize(results),
        "receiver_override_cases": len(overrides),
        "receiver_override_omissions": override_omitted,
        "receiver_override_comparison": summarize(override_results),
        "offset_cases": len(offset_cases),
        "offset_comparison": summarize(offset_results),
        "wrap_boundary_cases": len(wrap_cases),
        "wrap_boundary_comparison": summarize(wrap_results),
        "seeded_offset_cases": len(random_cases),
        "seeded_offset_comparison": summarize(random_results),
        "seeded_receiver_cases": len(receiver_random),
        "seeded_receiver_omissions": receiver_omitted,
        "seeded_receiver_comparison": summarize(receiver_results),
        "full_range_offset_cases": len(full_range_cases),
        "full_range_comparison_with_legacy_fp64": summarize(full_range_results),
        "full_range_comparison_with_normalized_fp64": summarize(normalized_reference),
    }, indent=2))


if __name__ == "__main__":
    main()
