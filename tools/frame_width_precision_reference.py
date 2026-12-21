"""Reference SFC PAL frame-width precision and experiment with CPU shader math.

The rational reference is derived independently from the timing profile. The C++
experiment executes the shader's packing and width-validation functions on the
CPU; it does not validate GLSL, HLSL, compiler translation, or GPU behavior.
"""

import json
import math
import re
import shutil
import struct
import subprocess
import tempfile
from fractions import Fraction
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]

HARNESS = r"""
#include <cmath>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <limits>
#include <random>
using std::isinf;
using std::isnan;
static_assert(std::numeric_limits<float>::is_iec559 && std::numeric_limits<float>::digits == 24,
    "The experiment requires IEEE binary32");
static_assert(std::numeric_limits<double>::is_iec559 && std::numeric_limits<double>::digits == 53,
    "The experiment requires IEEE binary64");
#define precise
struct vec3 {
    float x, y, z;
    vec3(float a, float b, float c) : x(a), y(b), z(c) {}
};
#include "frame-width-transport.inc"

bool roundtrips(double value) {
    double result = frame_width_unpack(frame_width_pack(value));
    return std::memcmp(&value, &result, sizeof(value)) == 0;
}

int main(int argc, char **argv) {
    if (argc != 6)
        return 6;
    const double pal_width = std::strtod(argv[1], nullptr);
    if (!roundtrips(1.0) || !roundtrips(2147483648.0) || !roundtrips(pal_width))
        return 1;
    if (std::ceil(237.0 * pal_width) != std::strtod(argv[2], nullptr)
        || std::ceil(237.0 * double(float(pal_width))) != std::strtod(argv[3], nullptr))
        return 2;
    if (std::ceil(237.0 * frame_width_unpack(frame_width_pack(pal_width)))
        != std::ceil(237.0 * pal_width))
        return 3;
    if (std::ceil(234.0 * pal_width) != std::strtod(argv[4], nullptr)
        || std::ceil(float(234.0 * pal_width)) != std::strtod(argv[5], nullptr))
        return 7;
    std::mt19937_64 random(7411);
    for (int i = 0; i < 100000; ++i) {
        std::uint64_t bits = ((std::uint64_t(1023) + random() % 31) << 52)
            | (random() & ((std::uint64_t(1) << 52) - 1));
        double value;
        std::memcpy(&value, &bits, sizeof(value));
        if (!roundtrips(value))
            return 4;
    }
    double invalid = std::numeric_limits<double>::quiet_NaN();
    double infinite = std::numeric_limits<double>::infinity();
    if (!isnan(frame_width_unpack(frame_width_pack(invalid)))
        || !isinf(frame_width_unpack(frame_width_pack(infinite))))
        return 5;
    const double samples[] = {invalid, infinite, -infinite, 0.0, -0.0, -1.0,
        std::numeric_limits<double>::denorm_min(), 1.0, pal_width,
        std::numeric_limits<double>::max()};
    for (double value : samples)
        if (frame_width_positive_finite(value) != (value > 0.0 && std::isfinite(value)))
            return 8;
    return 0;
}
"""


def binary32(value):
    """Round a finite value to IEEE binary32."""
    return struct.unpack("<f", struct.pack("<f", value))[0]


def main():
    """Print exact profile-derived boundaries and run the CPU experiment."""
    profiles = json.loads((ROOT / "presetdata" / "timing-profiles.json").read_text(encoding="utf-8"))
    sfc = next(profile for profile in profiles["profiles"] if profile["name"] == "sfc")
    pal = next(mode for mode in sfc["modes"] if mode["name"] == "pal")
    pixel_clock = Fraction(str(pal["subcarrier_hz"])) * Fraction(*pal["pixel_clock_multiplier"])
    exact_width = Fraction(pal["clocks_per_line"] * 32000000, 1) / pixel_clock
    width = float(exact_width)
    width32 = binary32(width)
    line237 = math.ceil(float(Fraction.from_float(width) * 237))
    line237_width32 = math.ceil(float(Fraction.from_float(width32) * 237))
    line234_value = float(Fraction.from_float(width) * 234)
    line234 = math.ceil(line234_value)
    line234_value32 = math.ceil(binary32(line234_value))
    print(f"SFC PAL 32 MHz width: exact {exact_width}, binary64 {width!r}")
    print(f"Line 237 boundary: binary64 width {line237}, binary32 width {line237_width32}")
    print(f"Line 234 boundary: binary64 product {line234}, binary32 product {line234_value32}")

    compiler = shutil.which("g++")
    if compiler is None:
        raise SystemExit("g++ is required for the CPU shader experiment")
    with tempfile.TemporaryDirectory() as directory:
        source = Path(directory) / "transport.cpp"
        executable = Path(directory) / "transport"
        source.write_text(HARNESS, encoding="utf-8")
        # GLSL's double literal suffix is not part of C++11 syntax.
        shader_source = (ROOT / "shaders" / "include" / "frame-width-transport.inc").read_text(encoding="utf-8")
        (Path(directory) / "frame-width-transport.inc").write_text(
            re.sub(r"(?<=\d)lf\b", "", shader_source), encoding="utf-8"
        )
        subprocess.run(
            [compiler, "-O0", "-std=c++11", "-I", str(ROOT / "shaders" / "include"),
             str(source), "-o", str(executable)],
            check=True,
        )
        result = subprocess.run(
            [str(executable), width.hex(), str(line237), str(line237_width32),
             str(line234), str(line234_value32)],
            check=False,
        )
        if result.returncode:
            raise SystemExit(f"CPU shader experiment failed (check {result.returncode})")
    print("CPU pack/unpack and finite-width checks passed; GPU behavior was not tested.")


if __name__ == "__main__":
    main()
