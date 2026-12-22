"""Compare generated profile raster procedures with independent JSON geometry."""

import argparse
from bisect import bisect_right
from dataclasses import dataclass
from fractions import Fraction
import hashlib
import json
import math
from pathlib import Path
import random
import struct
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from experiments.harness import pseudo64_raster_experiment as raster
from experiments.harness import pseudo64_width_experiment as width
from harness import vulkan_compute


@dataclass(frozen=True)
class Case:
    """One profile field, raster range, and in-field sample position."""

    label: str
    mode: int
    rate: int
    height: int
    frame: int
    field_odd: int
    line: int
    sample: int
    pattern: tuple
    exceptions: int
    clocks: tuple
    width: float
    bounds: tuple
    position: tuple
    physical_bounds: tuple


def generated_geometry_include():
    """Generate a bounded FP64-free GPU profile descriptor from raw JSON."""
    vulkan_compute.generate_timing_include()
    data = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(encoding="utf-8"))
    lines = [
        "struct ExperimentGeometry {",
        "    uint odd; uint even; uint nominal; float lines; uint exception_line; int exception_delta;",
        "};",
        "bool experiment_geometry_profile(int mode, float height, uint frame, float field_odd,",
        "                                 out ExperimentGeometry geometry) {",
    ]
    mode_id = 0
    for profile in data["profiles"]:
        for mode in profile["modes"]:
            mode_id += 1
            base = mode["clocks_per_line"]
            pair = mode.get("line_clocks", {"odd": base, "even": base})
            threshold = mode["raster"].get("interlace_height_threshold", 2147483647)
            if not 0 < base < 2**24 or any(not 0 < value < 2**24 for value in pair.values()):
                raise ValueError(f"{profile['name']}/{mode['name']}: line clocks outside supported range")
            lines.extend([
                f"    if (mode == {mode_id}) {{",
                f"        bool interlaced = height > {float(threshold):.1f};",
                f"        bool odd_field = ((frame + {int(mode['first_field'] == 'odd')}u"
                " + uint(field_odd > 0.5)) & 1u) != 0u;",
            ])
            for scan in ("progressive", "interlaced"):
                if scan not in mode["field_lines"] or scan not in mode["field_clocks"]:
                    if scan == "interlaced":
                        lines.append("        if (interlaced) return false;")
                    continue
                for parity in ("even", "odd"):
                    changes = [item for item in mode.get("line_overrides", [])
                               if item["scan"] == scan and item["field"] == parity]
                    if len(changes) > 1:
                        raise ValueError(f"{profile['name']}/{mode['name']}/{scan}/{parity}: multiple exceptions")
                    line = changes[0]["line"] if changes else 0
                    nominal = pair["odd" if line % 2 else "even"]
                    delta = changes[0]["clocks"] - nominal if changes else 0
                    line_count = mode["field_lines"][scan][parity]
                    count = math.ceil(line_count)
                    if (not 0 < count < 2**24 or line_count * 2 % 1 != 0
                            or (changes and (not 1 <= line <= count
                                             or not 0 < changes[0]["clocks"] < 2**24))):
                        raise ValueError(f"{profile['name']}/{mode['name']}/{scan}/{parity}: invalid field geometry")
                    max_clocks = (count // 2 * (pair["odd"] + pair["even"])
                                  + count % 2 * pair["odd"] + delta)
                    if not 0 < max_clocks < 2**24:
                        raise ValueError(f"{profile['name']}/{mode['name']}/{scan}/{parity}: field clocks out of range")
                    condition = ("interlaced" if scan == "interlaced" else "!interlaced")
                    condition += " && " + ("odd_field" if parity == "odd" else "!odd_field")
                    lines.append(
                        f"        if ({condition}) {{ geometry = ExperimentGeometry("
                        f"{pair['odd']}u, {pair['even']}u, {base}u, "
                        f"{float(mode['field_lines'][scan][parity]):.1f}, {line}u, {delta}); return true; }}"
                    )
            lines.extend(["        return false;", "    }"])
    lines.extend(["    return false;", "}"])
    content = ("\n".join(lines) + "\n").encode("utf-8")
    directory = vulkan_compute.CACHE / ("geometry-profiles-" + hashlib.sha256(content).hexdigest())
    output = directory / "pseudo64-geometry-data.inc"
    directory.mkdir(parents=True, exist_ok=True)
    if not output.is_file():
        with tempfile.TemporaryDirectory(prefix="geometry-profiles-", dir=vulkan_compute.CACHE) as temporary:
            staged = Path(temporary) / output.name
            staged.write_bytes(content)
            vulkan_compute.publish(staged, output)
    if output.read_bytes() != content:
        raise RuntimeError(f"Cached geometry include differs: {output}")
    return directory


def cases():
    """Derive representative field boundaries directly from the raw timing JSON."""
    data = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(encoding="utf-8"))
    selected = []
    omitted = []
    for rate_mhz in (0.0, 0.001, 0.0010005, 13.5, 13.500001, 32.0, 54.0):
        rate = raster.float_bits(rate_mhz)
        width_case = width.Case(0, rate, 0, False, 0)
        rounded_width = width.oracle(width_case)
        physical_width = width.oracle(width_case, physical=True)
        for line in (0, 1, 2, 233, 234, 237, 313):
            starts = tuple(math.ceil(float(Fraction.from_float(rounded_width) * value))
                           for value in (line, line + 1))
            physical = tuple(math.ceil(physical_width * value) for value in (line, line + 1))
            for sample in sorted({max(0, starts[0] - 1), starts[0], starts[1] - 1}):
                position_line = math.floor(float(Fraction(sample) / Fraction.from_float(rounded_width)))
                position_start = math.ceil(float(Fraction(position_line) * Fraction.from_float(rounded_width)))
                selected.append(Case("legacy/uniform", 0, rate, 240, 0, 0, line, sample,
                                     (1, 1, 1, 0), 0, (line, line + 1), rounded_width, starts,
                                     (sample - position_start, position_line), physical))
    mode_id = 0
    for profile in data["profiles"]:
        for mode in profile["modes"]:
            mode_id += 1
            name = f'{profile["name"]}/{mode["name"]}'
            threshold = mode["raster"].get("interlace_height_threshold", 2147483647)
            for scan in ("progressive", "interlaced"):
                if scan not in mode["field_lines"] or scan not in mode["field_clocks"]:
                    omitted.append(f"{name}/{scan}")
                    continue
                height = min(240, threshold) if scan == "progressive" else threshold + 1
                for frame in (0, 1):
                    for field_odd in (0, 1):
                        odd_field = ((frame + int(mode["first_field"] == "odd") + field_odd) & 1) != 0
                        parity = "odd" if odd_field else "even"
                        line_count = mode["field_lines"][scan][parity]
                        count = math.ceil(line_count)
                        base = mode["clocks_per_line"]
                        pair = mode.get("line_clocks", {"odd": base, "even": base})
                        changes = [item for item in mode.get("line_overrides", [])
                                   if item["scan"] == scan and item["field"] == parity]
                        pattern = (pair["odd"], pair["even"], base, line_count)
                        clocks = [0]
                        for line in range(count):
                            nominal = pair["odd" if line % 2 == 0 else "even"]
                            actual = next((item["clocks"] for item in changes if item["line"] == line + 1), nominal)
                            clocks.append(clocks[-1] + actual)
                        if clocks[-1] >= 2**24:
                            raise ValueError(f"{name}/{scan}/{parity} exceeds binary32 integer clock range")
                        lines = {0, 1, 2, count // 2, count - 2, count - 1}
                        for change in changes:
                            lines.update(range(change["line"] - 2, change["line"] + 2))
                        lines = sorted(line for line in lines if 0 <= line < count)
                        for rate_mhz in (0.001, 0.0010005, 13.5, 13.500001, 32.0, 54.0):
                            rate = raster.float_bits(rate_mhz)
                            width_case = width.Case(mode_id, rate, 0, False, 0)
                            rounded_width = width.oracle(width_case)
                            physical_width = width.oracle(width_case, physical=True)
                            starts = []
                            physical_starts = []
                            for clock in clocks:
                                product = float(Fraction(clock) * Fraction.from_float(rounded_width))
                                quotient = float(Fraction.from_float(product) / base)
                                starts.append(math.ceil(quotient))
                                physical_starts.append(math.ceil(physical_width * clock / base))
                            if starts[-1] >= 2**24:
                                raise ValueError(f"{name}/{scan}/{parity}: sample boundary exceeds 2^24")
                            for line in lines:
                                samples = {starts[line]}
                                if starts[line + 1] > starts[line]:
                                    samples.add(starts[line + 1] - 1)
                                if starts[line] > 0:
                                    samples.add(starts[line] - 1)
                                for sample in sorted(samples):
                                    position_line = bisect_right(starts, sample) - 1
                                    if position_line >= count:
                                        continue
                                    selected.append(Case(
                                        f"{name}/{scan}/{parity}", mode_id, rate, height, frame, field_odd,
                                        line, sample, pattern, len(changes), (clocks[line], clocks[line + 1]),
                                        rounded_width, (starts[line], starts[line + 1]),
                                        (sample - starts[position_line], position_line),
                                        (physical_starts[line], physical_starts[line + 1]),
                                    ))
    return selected, omitted


def compare(selected):
    """Compare production and double-free profile geometry to JSON-derived values."""
    generated = vulkan_compute.generate_timing_include()
    include = raster.ROOT / "shaders" / "include"
    reference_shader = vulkan_compute.compile_shader(
        Path("integration") / "reference-profile-geometry.comp", [generated, include]
    )
    candidate_shader = vulkan_compute.compile_shader(
        raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-profile-geometry.comp",
        [width.generated_width_include(), generated_geometry_include()],
    )
    raster.require_no_fp64(candidate_shader)
    words = []
    for case in selected:
        words.extend((case.mode, case.rate, raster.float_bits(case.height), case.frame,
                      raster.float_bits(case.field_odd), raster.float_bits(case.line),
                      raster.float_bits(case.sample), *([0xdeadbeef] * 13)))
    output, device = raster.dispatch_words(reference_shader, words, 20)
    candidate, candidate_device = raster.dispatch_words(candidate_shader, words, 20)
    if candidate_device != device:
        raise RuntimeError("Reference and candidate ran on different Vulkan devices")
    counts = {"width": 0, "descriptor": 0, "clock": 0, "bounds": 0, "position": 0, "physical": 0}
    candidate_counts = {"width": 0, "descriptor": 0, "clock": 0, "bounds": 0, "position": 0}
    examples = {}
    for index, case in enumerate(selected):
        actual = output[index * 20:index * 20 + 20]
        checks = {
            "width": (width.decode_double(actual, 7), case.width),
            "descriptor": ((tuple(raster.float_from_bits(word) for word in actual[9:13]), actual[13]),
                           (case.pattern, case.exceptions)),
            "clock": (tuple(raster.float_from_bits(word) for word in actual[14:16]), case.clocks),
            "bounds": (tuple(raster.float_from_bits(word) for word in actual[16:18]), case.bounds),
            "position": (tuple(raster.float_from_bits(word) for word in actual[18:20]), case.position),
        }
        for name, (gpu, expected) in checks.items():
            if gpu != expected:
                counts[name] += 1
                examples.setdefault(name, {"case": repr(case), "gpu": repr(gpu), "oracle": repr(expected)})
        got = candidate[index * 20:index * 20 + 20]
        for name, start, end in (("width", 7, 9), ("descriptor", 9, 14), ("clock", 14, 16),
                                 ("bounds", 16, 18), ("position", 18, 20)):
            if got[start:end] != actual[start:end]:
                candidate_counts[name] += 1
                examples.setdefault("candidate_" + name, {
                    "case": repr(case), "gpu": repr(got[start:end]), "reference": repr(actual[start:end]),
                })
        if case.bounds != case.physical_bounds:
            counts["physical"] += 1
            examples.setdefault("physical", {"case": repr(case), "rounded": repr(case.bounds),
                                             "physical": repr(case.physical_bounds)})
    return {"device": device, "cases": len(selected), "mismatches": counts,
            "candidate_mismatches": candidate_counts, "examples": examples}


def run_candidate_words(words):
    """Run explicit fixed-size candidate records, including unsupported inputs."""
    shader = vulkan_compute.compile_shader(
        raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-profile-geometry.comp",
        [width.generated_width_include(), generated_geometry_include()],
    )
    raster.require_no_fp64(shader)
    return raster.dispatch_words(shader, words, 20)


def prepare_retroarch(texture=False, deskew=False, clamp=False):
    """Stage an isolated nonuniform profile geometry compilation probe."""
    if sum((texture, deskew, clamp)) > 1:
        raise ValueError("Select only one compilation probe")
    data = (
        width.generated_width_include() / "pseudo64-width-data.inc",
        generated_geometry_include() / "pseudo64-geometry-data.inc",
    )
    source = raster.EXPERIMENT_SHADERCASES
    shader = ("pseudo64-timing-consumer.slang" if texture else
              "pseudo64-profile-clamp.slang" if clamp else
              "pseudo64-profile-deskew.slang" if deskew else "pseudo64-profile-geometry.slang")
    paths = [
        Path("integration") / shader,
        Path("integration") / "pseudo64-profile-raster.inc",
        Path("integration") / "pseudo64-profile-width.inc",
        Path("integration") / "pseudo64-raster.inc",
        Path("unit") / "pseudo64-mod.inc",
    ]
    if deskew:
        paths.append(Path("integration") / "pseudo64-deskew.inc")
    if clamp:
        paths.append(Path("integration") / "pseudo64-clamp.inc")
    contents = [(path, (source / path).read_bytes()) for path in paths]
    if texture:
        contents.append((Path("integration") / "timing-send-read.inc",
                         (raster.ROOT / "shaders" / "include" / "timing-send-read.inc").read_bytes()))
    contents.extend((Path("integration") / item.name, item.read_bytes()) for item in data)
    digest = hashlib.sha256()
    for path, content in contents:
        digest.update(str(path).encode("utf-8") + b"\0" + content + b"\0")
    directory = raster.ROOT / "var" / "pseudo64-geometry-compilation" / digest.hexdigest()
    for path, content in contents:
        target = directory / path
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            if target.read_bytes() != content:
                raise RuntimeError(f"Staged compilation probe differs: {target}")
        else:
            target.write_bytes(content)
    return raster.prepare_retroarch(directory, directory / paths[0])


def boundary_cases(random_count=4096):
    """Construct exact/adjacent boundary widths and reproducible synthetic inputs."""
    selected = []
    for clocks, nominal in ((1, 1), (3412, 3413), (3413, 3413),
                            (352396, 1364), (425572, 1364), (357364, 1364)):
        for boundary in (1, 2, 97, 4096, 479933, 486086, 8388608, 16777215, 16777216):
            nearest = float(Fraction(boundary * nominal, clocks))
            for value in (math.nextafter(nearest, -math.inf), nearest, math.nextafter(nearest, math.inf)):
                if 1 <= value <= 2**31:
                    selected.append((raster.double_bits(value), clocks, nominal))
    rng = random.Random(11383)
    for _ in range(random_count):
        bits = ((rng.randrange(16) + 1023) << 52) | rng.getrandbits(52)
        clocks = rng.randrange(1, 1000001)
        nominal = rng.randrange(1, 5001)
        selected.append((bits, clocks, nominal))
    return selected


def compare_boundaries(selected):
    """Compare separately rounded product/division against integer-limb arithmetic."""
    candidate_shader = vulkan_compute.compile_shader(
        raster.EXPERIMENT_SHADERCASES / "unit" / "pseudo64-profile-boundary.comp",
        [width.generated_width_include(), generated_geometry_include()],
    )
    raster.require_no_fp64(candidate_shader)
    reference_shader = vulkan_compute.compile_shader(raster.EXPERIMENT_SHADERCASES / "unit" / "reference-profile-boundary.comp", [])
    words = [word for bits, clocks, nominal in selected
             for word in (bits & 0xffffffff, bits >> 32, clocks, nominal, 0xdeadbeef)]
    reference, device = raster.dispatch_words(reference_shader, words, 5)
    candidate, candidate_device = raster.dispatch_words(candidate_shader, words, 5)
    if candidate_device != device:
        raise RuntimeError("Boundary shaders ran on different Vulkan devices")
    result = {"device": device, "cases": len(selected), "reference_oracle_mismatch": 0,
              "candidate_mismatch": 0, "outside_limit": 0, "max_absolute_samples": 0, "examples": {}}
    for index, (bits, clocks, nominal) in enumerate(selected):
        value = struct.unpack("<d", struct.pack("<Q", bits))[0]
        product = float(Fraction.from_float(value) * clocks)
        rounded = float(Fraction.from_float(product) / nominal)
        boundary = math.ceil(rounded)
        expected = boundary if boundary < 2**24 else 0xffffffff
        ref = reference[index * 5 + 4]
        got = candidate[index * 5 + 4]
        if expected == 0xffffffff:
            result["outside_limit"] += 1
        for key, actual, target in (("reference_oracle_mismatch", ref, expected),
                                    ("candidate_mismatch", got, ref)):
            if actual != target:
                result[key] += 1
                result["examples"].setdefault(key, {
                    "width_bits": hex(bits), "clocks": clocks, "nominal": nominal,
                    "reference": ref, "candidate": got, "oracle": expected,
                })
        if got != 0xffffffff and ref != 0xffffffff:
            result["max_absolute_samples"] = max(result["max_absolute_samples"], abs(got - ref))
    return result


def main():
    """Report reference geometry coverage and discrepancies."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--boundary-study", action="store_true", help="run synthetic boundary-rounding cases")
    parser.add_argument("--prepare-retroarch", action="store_true", help="stage a single-pass compilation probe")
    parser.add_argument("--prepare-retroarch-texture", action="store_true",
                        help="stage a single-pass timing-texture consumer probe")
    parser.add_argument("--prepare-retroarch-deskew", action="store_true",
                        help="stage a single-pass physical deskew probe")
    parser.add_argument("--prepare-retroarch-clamp", action="store_true",
                        help="stage a single-pass clamp window probe")
    args = parser.parse_args()
    if (args.prepare_retroarch or args.prepare_retroarch_texture
            or args.prepare_retroarch_deskew or args.prepare_retroarch_clamp):
        preset, configuration = prepare_retroarch(texture=args.prepare_retroarch_texture,
                                                  deskew=args.prepare_retroarch_deskew,
                                                  clamp=args.prepare_retroarch_clamp)
        print(f"Preset: {preset}\nPortable configuration: {configuration}")
        return
    if args.boundary_study:
        print(json.dumps(compare_boundaries(boundary_cases()), indent=2))
        return
    selected, omitted = cases()
    result = compare(selected)
    result["omitted_scans"] = omitted
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
