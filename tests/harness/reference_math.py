"""Independent reference arithmetic for the clamp and limiter GPU tests.

The functions follow the documented formulas, so expected values never come from the
shader under test. Shader output is compared against them with an absolute tolerance.
"""

import math
import struct

# Mask that gives 32-bit unsigned wraparound in the reference hash.
MASK = 0xFFFFFFFF


def float_word(value):
    """Return the binary32 bit pattern of a value.

    Parameters:
      - `value`: number to encode

    Returns: unsigned 32-bit integer with the binary32 encoding of `value`
    """
    return struct.unpack("<I", struct.pack("<f", value))[0]


def binary32(value):
    """Round a value to the nearest binary32 number.

    Parameters:
      - `value`: number to round

    Returns: the binary32 value as a Python float
    """
    return struct.unpack("<f", struct.pack("<f", value))[0]


def hash_u32(x):
    """Reference integer hash from shaders/include/random.inc.

    Parameters:
      - `x`: unsigned 32-bit input

    Returns: unsigned 32-bit hash
    """
    x ^= x >> 17
    x = (x * 0xED5AD4BB) & MASK
    x ^= x >> 11
    x = (x * 0xAC4C1B51) & MASK
    x ^= x >> 15
    x = (x * 0x31848BAB) & MASK
    x ^= x >> 14
    return x


def hash_float(x, y):
    """Reference hash_float(uvec2(x, y)) from shaders/include/random.inc.

    Parameters:
      - `x`, `y`: unsigned 32-bit coordinates

    Returns: value in [0, 1]
    """
    return hash_u32(((x * 0x9E3779B9) & MASK) ^ y) * (1.0 / 4294967295.0)


def reference_walk(frame, stream):
    """Independent evaluation of clamp_walk from its documented weighting.

    Parameters:
      - `frame`: frame counter
      - `stream`: stream salt

    Returns: weighted average of the last eight hashes, capped at 0.999999
    """
    total = 0.0
    weighted = 0.0
    weight = 1.0
    for i in range(8):
        tick = frame - i if frame >= i else 0
        weighted += weight * hash_float(tick, stream)
        total += weight
        weight *= 0.75
    return min(weighted / total, 0.999999)


def expected_taps(window, frame, stream, count):
    """Independent evaluation of the window choice and centred taps.

    Parameters:
      - `window`: (first, end) sample indices of the accepted window
      - `frame`: frame counter for the walk
      - `stream`: stream salt for the walk, as the shader forms it
      - `count`: requested tap count

    Returns: (first tap, tap count) as floats
    """
    first, end = window
    chosen = first + math.floor(reference_walk(frame, stream) * (end - first))
    span = min(end - first, count)
    start = min(max(chosen - math.floor((span - 1) * 0.5), first), end - span)
    return (float(start), float(span))
