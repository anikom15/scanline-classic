"""Compare a uint-limb timing modular multiply against FP64 and integer oracles."""

import argparse
from dataclasses import dataclass
from fractions import Fraction
import json
from pathlib import Path
import random
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from experiments.harness import pseudo64_raster_experiment as raster
from harness import vulkan_compute


LIMIT = 2**53


@dataclass(frozen=True)
class Case:
    """Operands for an exact, positive-modulus timing multiplication."""

    label: str
    a: int
    b: int
    modulus: int


def profile_cases():
    """Derive representative phase operands from each profile's field clocks."""
    document = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(encoding="utf-8"))
    cases = []
    for profile in document["profiles"]:
        for mode in profile["modes"]:
            if "pixel_clock_multiplier" in mode:
                ratio = Fraction(*mode["pixel_clock_multiplier"])
                numerator, denominator = ratio.denominator, ratio.numerator
            else:
                numerator = int(Fraction(str(mode.get("subcarrier_hz", 0))) * 100000)
                denominator = mode["pixel_clock_hz"] * 100000
            for scan, fields in mode["field_clocks"].items():
                for parity, value in fields.items():
                    clocks = Fraction(*value) if isinstance(value, list) else Fraction(value)
                    for frame in (0, 1, 0x7FFFFFFF, 0xFFFFFFFF):
                        label = f'{profile["name"]}/{mode["name"]}/{scan}/{parity}/{frame}'
                        cases.append(Case(label + "/field", clocks.numerator // clocks.denominator,
                                          numerator, denominator))
                        cases.append(Case(label + "/frame", (clocks.numerator // clocks.denominator) % denominator,
                                          frame // 2, denominator))
    return cases


def boundary_cases():
    """Cover modular edges and the largest exactly represented integer operands."""
    cases = []
    for modulus in (1, 2, 3, 5, 2**24 - 1, 2**24 + 1, 2**32 - 1, 2**32 + 1, 2**52 + 1, LIMIT - 1):
        for a in (0, 1, modulus - 1, modulus, min(modulus + 1, LIMIT - 1), LIMIT - 1):
            for b in (0, 1, 2, 2**32 - 1, LIMIT - 1):
                cases.append(Case("boundary", a, b, modulus))
    return cases


def random_cases():
    """Generate deterministic operand triples across the permitted integer range."""
    rng = random.Random(7411)
    return [
        Case(f"seed/7411/{index}", rng.randrange(LIMIT), rng.randrange(LIMIT),
             rng.randrange(1, 2**24 if index % 2 else LIMIT))
        for index in range(1024)
    ]


def limbs(value):
    """Return a nonnegative integer as two least-significant-first 32-bit words."""
    return value & 0xFFFFFFFF, value >> 32


def compare(cases):
    """Run the actual FP64 helper and the experimental limb helper on the GPU."""
    if not cases:
        raise ValueError("At least one case is required")
    for case in cases:
        if not (0 <= case.a < LIMIT and 0 <= case.b < LIMIT and 0 < case.modulus < LIMIT):
            raise ValueError(f"Unsupported modular multiplication input: {case}")
    include = raster.ROOT / "shaders" / "include"
    generated = vulkan_compute.generate_timing_include()
    reference_shader = vulkan_compute.compile_shader(Path("unit") / "reference-mod.comp", [generated, include])
    candidate_shader = vulkan_compute.compile_shader(raster.EXPERIMENT_SHADERCASES / "unit" / "pseudo64-mod.comp", [])
    raster.require_no_fp64(candidate_shader)
    reference_words = []
    candidate_words = []
    for case in cases:
        for value in (case.a, case.b, case.modulus):
            reference_words.extend(limbs(raster.double_bits(float(value))))
            candidate_words.extend(limbs(value))
        reference_words.extend((0, 0))
        candidate_words.extend((0, 0))
    reference, reference_device = raster.dispatch_words(reference_shader, reference_words, 8)
    candidate, candidate_device = raster.dispatch_words(candidate_shader, candidate_words, 8)
    if reference_device != candidate_device:
        raise RuntimeError("Modular shaders ran on different Vulkan devices")
    results = []
    for index, case in enumerate(cases):
        reference_raw = reference[index * 8 + 6] | reference[index * 8 + 7] << 32
        reference_float = struct.unpack("<d", struct.pack("<Q", reference_raw))[0]
        if not reference_float.is_integer() or not 0 <= reference_float < case.modulus:
            raise AssertionError(f"Invalid FP64 modular result for {case}: {reference_float}")
        candidate_value = candidate[index * 8 + 6] | candidate[index * 8 + 7] << 32
        results.append({
            "case": case,
            "oracle": case.a * case.b % case.modulus,
            "fp64": int(reference_float),
            "limbs": candidate_value,
        })
    return results, reference_device


def summarize(results):
    """Report differences against Python's exact integer arithmetic."""
    summary = {}
    for key in ("fp64", "limbs"):
        different = [item for item in results if item[key] != item["oracle"]]
        summary[key] = {
            "mismatches": len(different),
            "examples": [{
                "label": item["case"].label,
                "a": item["case"].a,
                "b": item["case"].b,
                "modulus": item["case"].modulus,
                "expected": item["oracle"],
                "actual": item[key],
            } for item in different[:3]],
        }
    return summary


def main():
    """Measure the bounded experimental limb algorithm without declaring equivalence."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prepare-retroarch", action="store_true", help="prepare a single-pass compilation probe")
    args = parser.parse_args()
    if args.prepare_retroarch:
        preset, configuration = raster.prepare_retroarch(
            raster.ROOT / "var" / "pseudo64-phase-compilation" / "experiments",
            raster.EXPERIMENT_SHADERCASES / "unit" / "pseudo64-mod.slang",
        )
        print(f"Preset: {preset}\nPortable configuration: {configuration}")
        return
    profile, boundary, seeded = profile_cases(), boundary_cases(), random_cases()
    results, device = compare(profile + boundary + seeded)
    print(json.dumps({
        "status": "exploratory; not a proof of equivalence or a complete phase implementation",
        "device": device,
        "profile_cases": len(profile),
        "boundary_cases": len(boundary),
        "seeded_cases": len(seeded),
        "comparison_with_integer_oracle": summarize(results),
    }, indent=2))


if __name__ == "__main__":
    main()
