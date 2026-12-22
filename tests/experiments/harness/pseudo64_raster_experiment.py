"""Compare experimental FP32 raster boundaries with GPU FP64 and exact oracles."""

import argparse
from dataclasses import dataclass
from fractions import Fraction
import json
import math
import os
from pathlib import Path
import random
import re
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from harness import vulkan_compute


ROOT = vulkan_compute.ROOT
EXPERIMENT_SHADERCASES = ROOT / "tests" / "experiments" / "shadercases"
CHUNK_SIZE = 8192


@dataclass(frozen=True)
class Case:
    """A uniform raster boundary and its independently derived binary64 width."""

    label: str
    width: float
    line: int
    physical_width: Fraction | None = None
    mode_index: int | None = None
    clock_start: int | None = None
    base_width: int | None = None
    sample_rate: int | None = None


def double_bits(value):
    """Return the raw bits of a binary64 value."""
    return struct.unpack("<Q", struct.pack("<d", value))[0]


def float_bits(value):
    """Return a value rounded to binary32 as raw bits."""
    return struct.unpack("<I", struct.pack("<f", value))[0]


def float_from_bits(value):
    """Decode a binary32 bit pattern."""
    return struct.unpack("<f", struct.pack("<I", value))[0]


def profile_cases():
    """Generate uniform-line cases from every timing mode at three sample rates."""
    document = json.loads((ROOT / "presetdata" / "timing-profiles.json").read_text(encoding="utf-8"))
    cases = []
    mode_index = 0
    for profile in document["profiles"]:
        for mode in profile["modes"]:
            mode_index += 1
            if "pixel_clock_hz" in mode:
                pixel_clock = Fraction(str(mode["pixel_clock_hz"]))
            else:
                pixel_clock = Fraction(str(mode["subcarrier_hz"])) * Fraction(*mode["pixel_clock_multiplier"])
            # The working-width contract divides by the generated binary64 clock.
            clock64 = Fraction.from_float(float(pixel_clock))
            max_line = math.floor(mode["field_lines"]["progressive"][mode["first_field"]])
            for rate in (13500000, 32000000, 54000000):
                width = float(Fraction(mode["clocks_per_line"] * rate, 1) / clock64)
                physical_width = Fraction(mode["clocks_per_line"] * rate, 1) / pixel_clock
                for line in range(max_line + 1):
                    pair = mode.get("line_clocks")
                    odd = pair["odd"] if pair else mode["clocks_per_line"]
                    even = pair["even"] if pair else mode["clocks_per_line"]
                    start = line // 2 * (odd + even) + line % 2 * odd
                    for override in mode.get("line_overrides", []):
                        if override["scan"] == "progressive" and override["field"] == mode["first_field"] \
                                and line >= override["line"]:
                            nominal = odd if override["line"] % 2 else even
                            start += override["clocks"] - nominal
                    cases.append(Case(f'{profile["name"]}/{mode["name"]}/{rate}', width, line, physical_width,
                                      mode_index, start, mode["clocks_per_line"], rate))
    return cases


def boundary_cases():
    """Generate representable widths on either side of integer products."""
    cases = []
    for line in (1, 2, 3, 7, 37, 234, 237, 313):
        for boundary in (1, 97, 4096, 479933, 486086, 1000000, 8388608):
            width = float(Fraction(boundary, line))
            for variant, value in (("below", math.nextafter(width, -math.inf)),
                                   ("at", width), ("above", math.nextafter(width, math.inf))):
                if 1.0 <= value <= 2**31:
                    cases.append(Case(f"boundary/{boundary}/{variant}", value, line))
    return cases


def random_cases():
    """Generate reproducible widths and raster lines in a bounded working range."""
    rng = random.Random(7411)
    cases = []
    for index in range(4096):
        raw = ((1023 + rng.randrange(15)) << 52) | rng.getrandbits(52)
        width = struct.unpack("<d", struct.pack("<Q", raw))[0]
        cases.append(Case(f"seed/7411/{index}", width, rng.randrange(315)))
    return cases


def dispatch_words(spirv, words, stride):
    """Execute bounded chunks and concatenate the returned 32-bit words."""
    if len(words) % stride:
        raise ValueError("Incomplete shader input record")
    output = []
    device = None
    for offset in range(0, len(words), CHUNK_SIZE * stride):
        chunk = words[offset:offset + CHUNK_SIZE * stride]
        raw, current = vulkan_compute.execute(spirv, struct.pack(f"<{len(chunk)}I", *chunk), len(chunk) // stride)
        if device is not None and current != device:
            raise RuntimeError(f"Vulkan device changed during comparison:\n{device}\n{current}")
        device = current
        output.extend(struct.unpack(f"<{len(chunk)}I", raw))
    if device is None:
        raise ValueError("At least one shader case is required")
    return output, device


def require_no_fp64(spirv):
    """Reject candidate SPIR-V containing binary64 types or capability."""
    disassembler = vulkan_compute.tool("spirv-dis")
    assembly = vulkan_compute.run_checked([str(disassembler), str(spirv)]).stdout.decode("utf-8")
    if re.search(r"\b(?:OpCapability\s+Float64|OpTypeFloat\s+64)\b", assembly):
        raise RuntimeError("The candidate SPIR-V unexpectedly contains FP64")


def compare(cases):
    """Run production FP64 and experimental FP32 shaders for matching inputs."""
    if not cases:
        raise ValueError("At least one case is required")
    include = ROOT / "shaders" / "include"
    generated = vulkan_compute.generate_timing_include()
    packed_shader = vulkan_compute.compile_shader(Path("unit") / "frame-width.comp", [include])
    reference_shader = vulkan_compute.compile_shader(Path("integration") / "raster-width.comp", [generated, include])
    candidate_shader = vulkan_compute.compile_shader(EXPERIMENT_SHADERCASES / "integration" / "pseudo64-raster.comp", [])
    require_no_fp64(candidate_shader)

    widths = list(dict.fromkeys(double_bits(case.width) for case in cases))
    width_words = []
    for raw in widths:
        width_words.extend((raw & 0xFFFFFFFF, raw >> 32, 0, 0, 0, 0))
    packed, device = dispatch_words(packed_shader, width_words, 6)
    representations = {}
    for index, raw in enumerate(widths):
        item = packed[index * 6:index * 6 + 6]
        if item[0] | item[1] << 32 != raw or item[5] != 1:
            raise AssertionError(f"GPU width transport failed: {raw:016x}: {item}")
        parts = item[2:5]
        original = Fraction.from_float(struct.unpack("<d", struct.pack("<Q", raw))[0])
        represented = sum((Fraction.from_float(float_from_bits(part)) for part in parts), Fraction())
        if represented != original:
            raise AssertionError(f"GPU width components do not preserve {raw:016x}: {parts}")
        pair = sum((Fraction.from_float(float_from_bits(part)) for part in parts[:2]), Fraction())
        representations[raw] = (parts, original - pair)

    reference_words = []
    candidate_words = []
    for case in cases:
        raw = double_bits(case.width)
        reference_words.extend((raw & 0xFFFFFFFF, raw >> 32, float_bits(case.line), 0, 0))
        candidate_words.extend((*representations[raw][0], float_bits(case.line), 0, 0, 0))
    reference, reference_device = dispatch_words(reference_shader, reference_words, 5)
    candidate, candidate_device = dispatch_words(candidate_shader, candidate_words, 7)
    if reference_device != device or candidate_device != device:
        raise RuntimeError("Paired shaders ran on different Vulkan devices")

    results = []
    for index, case in enumerate(cases):
        exact = Fraction.from_float(case.width) * case.line
        fp64_boundary = math.ceil(float(exact))
        exact_boundary = -(-exact.numerator // exact.denominator)
        physical = case.physical_width * case.line if case.physical_width is not None else None
        physical_boundary = -(-physical.numerator // physical.denominator) if physical is not None else None
        expected = float_bits(fp64_boundary)
        baseline = reference[index * 5 + 3]
        if baseline != expected:
            raise AssertionError(
                f"FP64 GPU disagrees with rounded rational oracle for {case}: "
                f"GPU={float_from_bits(baseline)} expected={fp64_boundary}"
            )
        results.append({
            "case": case,
            "parts": representations[double_bits(case.width)][0],
            "pair_input_error": representations[double_bits(case.width)][1],
            "fp64": baseline,
            "exact": float_bits(exact_boundary),
            "physical": float_bits(physical_boundary) if physical_boundary is not None else None,
            "narrow": reference[index * 5 + 4],
            "two_float": candidate[index * 7 + 4],
            "three_float": candidate[index * 7 + 5],
            "rounded_three_float": candidate[index * 7 + 6],
        })
    return results, device


def summarize(results, reference="fp64"):
    """Summarize mismatch counts and reproducible first examples."""
    summary = {}
    compared = sum(item[reference] is not None for item in results)
    for key in ("fp64", "exact", "narrow", "two_float", "three_float", "rounded_three_float"):
        if key == reference:
            continue
        different = [item for item in results if item[reference] is not None and item[key] != item[reference]]
        examples = []
        for item in different[:3]:
            case = item["case"]
            examples.append({
                "label": case.label,
                "width_hex": case.width.hex(),
                "width_bits": f"{double_bits(case.width):016x}",
                "component_bits": [f"{part:08x}" for part in item["parts"]],
                "line": case.line,
                reference: float_from_bits(item[reference]),
                key: float_from_bits(item[key]),
            })
        summary[key] = {
            "cases_compared": compared,
            "mismatches": len(different),
            "max_absolute_samples": max(
                (abs(float_from_bits(item[key]) - float_from_bits(item[reference])) for item in different),
                default=0,
            ),
            "examples": examples,
        }
    return summary


def category_counts(results):
    """Report each comparison by profile, adversarial, and seeded case category."""
    groups = {"profile": [], "boundary": [], "seeded": []}
    for item in results:
        label = item["case"].label
        category = "boundary" if label.startswith("boundary/") else "seeded" if label.startswith("seed/") else "profile"
        groups[category].append(item)
    return {
        category: {
            "cases": len(items),
            "physical_reference_cases": sum(item["physical"] is not None for item in items),
            "two_float_input_loss": sum(bool(item["pair_input_error"]) for item in items),
            "physical_vs_fp64": sum(
                item["physical"] is not None and item["physical"] != item["fp64"] for item in items
            ),
            **{
                key + "_vs_fp64": sum(item[key] != item["fp64"] for item in items)
                for key in ("exact", "narrow", "two_float", "three_float", "rounded_three_float")
            },
        }
        for category, items in groups.items()
    }


def compare_profile_geometry(cases):
    """Compare actual first-field profile geometry with independent timing math."""
    include = ROOT / "shaders" / "include"
    generated = vulkan_compute.generate_timing_include()
    shader = vulkan_compute.compile_shader(Path("integration") / "profile-raster.comp", [generated, include])
    words = []
    for case in cases:
        if case.mode_index is None or case.clock_start is None or case.base_width is None \
                or case.physical_width is None or case.sample_rate is None:
            raise ValueError(f"Case lacks profile geometry: {case}")
        words.extend((float_bits(case.sample_rate / 1000000), case.mode_index, float_bits(case.line), 0, 0, 0))
    output, device = dispatch_words(shader, words, 6)
    mismatches = []
    for index, case in enumerate(cases):
        assert case.clock_start is not None and case.base_width is not None and case.physical_width is not None
        product = float(Fraction.from_float(case.width) * case.clock_start)
        fp64_value = float(Fraction.from_float(product) / case.base_width)
        expected = float_bits(math.ceil(fp64_value))
        width_bits = output[index * 6 + 3] | output[index * 6 + 4] << 32
        if width_bits != double_bits(case.width):
            raise AssertionError(f"Working-width GPU disagrees with FP64 operation oracle: {case}")
        actual = output[index * 6 + 5]
        if actual != expected:
            raise AssertionError(f"Profile raster GPU disagrees with FP64 operation oracle: {case}")
        physical = case.physical_width * Fraction(case.clock_start, case.base_width)
        physical_boundary = -(-physical.numerator // physical.denominator)
        if actual != float_bits(physical_boundary):
            mismatches.append({
                "label": case.label,
                "line": case.line,
                "clock_start": case.clock_start,
                "fp64": float_from_bits(actual),
                "physical": physical_boundary,
            })
    return {
        "device": device,
        "cases": len(cases),
        "fp64_vs_physical_mismatches": len(mismatches),
        "max_absolute_samples": max((abs(item["fp64"] - item["physical"]) for item in mismatches), default=0),
        "examples": mismatches[:3],
        "scope": "actual profile descriptor, progressive scan, first field, source height 240",
    }


def prepare_retroarch(directory, shader):
    """Prepare a single-pass RetroArch compilation probe under var."""
    directory.mkdir(parents=True, exist_ok=True)
    relative_shader = os.path.relpath(shader, directory)
    preset = directory / f"aaa-generic-{shader.stem}.slangp"
    configuration = directory / "retroarch.json"
    contents = {
        preset: f"shaders = 1\nshader0 = {relative_shader}\nfilter_linear0 = false\n"
                "scale_type0 = source\nscale0 = 1.0\n",
        configuration: json.dumps({
            "preset_dir": ".",
            "timeout_seconds": 120,
            "systems": {"sfc": {"presets": [preset.name]}},
        }, indent=2) + "\n",
    }
    for path, content in contents.items():
        if path.exists():
            existing = path.read_text(encoding="utf-8")
            matches = json.loads(existing) == json.loads(content) if path == configuration else existing == content
            if not matches:
                raise RuntimeError(f"Refusing to overwrite an existing different file: {path}")
        else:
            path.write_text(content, encoding="utf-8")
    return preset, configuration


def main():
    """Report exploratory results without claiming sampled equivalence."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prepare-retroarch", action="store_true", help="prepare a single-pass compilation probe")
    args = parser.parse_args()
    if args.prepare_retroarch:
        preset, configuration = prepare_retroarch(
            ROOT / "var" / "pseudo64-compilation" / "experiments",
            EXPERIMENT_SHADERCASES / "integration" / "pseudo64-raster.slang",
        )
        print(f"Preset: {preset}\nPortable configuration: {configuration}")
        return
    profile = profile_cases()
    boundaries = boundary_cases()
    random_sample = random_cases()
    cases = profile + boundaries + random_sample
    results, device = compare(cases)
    geometry = compare_profile_geometry(profile)
    if geometry["device"] != device:
        raise RuntimeError("Profile geometry and differential shaders ran on different Vulkan devices")
    print(json.dumps({
        "status": "exploratory; not a proof of equivalence",
        "device": device,
        "case_count": len(cases),
        "profile_cases": len(profile),
        "boundary_cases": len(boundaries),
        "random_cases": len(random_sample),
        "scope": "uniform raster start only; profile-derived widths; no texture reads",
        "categories": category_counts(results),
        "comparison_with_fp64_gpu": summarize(results),
        "comparison_with_exact_product_of_binary64_width": summarize(results, "exact"),
        "comparison_with_exact_profile_clock": summarize(results, "physical"),
        "actual_profile_geometry": geometry,
    }, indent=2))


if __name__ == "__main__":
    main()
