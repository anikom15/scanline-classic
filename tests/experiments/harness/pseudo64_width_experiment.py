"""Shared profile-derived width oracles and generated test data."""

from dataclasses import dataclass
from fractions import Fraction
from functools import lru_cache
import hashlib
import json
import math
from pathlib import Path
import struct
import sys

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
        if mode == 0:
            continue  # Profile 0 is invalid; only catalog modes are emitted.
        bits = raster.double_bits(float(clock))
        lines.append(f"    if (mode == {mode}) {{ width = {width}u; "
                     f"clock = uvec2({bits & 0xffffffff}u, {bits >> 32}u); return true; }}")
    lines.extend(["    return false;", "}"])
    content = ("\n".join(lines) + "\n").encode("utf-8")
    directory = vulkan_compute.CACHE / ("width-profiles-" + hashlib.sha256(content).hexdigest())
    output = directory / "pseudo64-width-data.inc"
    directory.mkdir(parents=True, exist_ok=True)
    if not output.is_file():
        with vulkan_compute.staging_directory("width-profiles-") as temporary:
            staged = temporary / output.name
            staged.write_bytes(content)
            vulkan_compute.publish(staged, output)
    if output.read_bytes() != content:
        raise RuntimeError(f"Cached width profile include is invalid: {output}")
    return directory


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
