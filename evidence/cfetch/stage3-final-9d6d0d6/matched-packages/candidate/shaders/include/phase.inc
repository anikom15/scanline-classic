// Filename: phase.inc
//
// Copyright (C) 2026 W. M. Martinez
//
// This program is free software: you can redistribute it and/or modify
// it under the terms of the GNU General Public License as published by
// the Free Software Foundation, either version 3 of the License, or
// (at your option) any later version.
//
// This program is distributed in the hope that it will be useful,
// but WITHOUT ANY WARRANTY; without even the implied warranty of
// MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
// GNU General Public License for more details.
//
// You should have received a copy of the GNU General Public License
// along with this program.  If not, see <https://www.gnu.org/licenses/>.

#include "timing-properties.inc"
#include "timing-carrier-data.inc"

#ifndef PHASE_INC
#define PHASE_INC

// Adds residues without overflowing an unsigned 32-bit intermediate.
//
// Parameters:
//   - `a`, `b`: residues less than `modulus`
//   - `modulus`: positive modulus
//
// Returns: `(a + b) mod modulus`
uint phase_add_mod(uint a, uint b, uint modulus)
{
    return a >= modulus - b ? a - (modulus - b) : a + b;
}

// Multiplies unsigned integers modulo a positive 32-bit modulus.
//
// Parameters:
//   - `a`, `b`: unsigned factors
//   - `modulus`: positive modulus
//
// Returns: `(a * b) mod modulus`
uint phase_multiply_mod(uint a, uint b, uint modulus)
{
    a %= modulus;
    uint result = 0u;
    for (int bit = 0; bit < 32 && b != 0u; ++bit) {
        if ((b & 1u) != 0u)
            result = phase_add_mod(result, a, modulus);
        b >>= 1u;
        if (b != 0u)
            a = phase_add_mod(a, a, modulus);
    }
    return result;
}

// Finds the greatest common divisor of two unsigned integers.
//
// Parameters:
//   - `a`, `b`: nonnegative integers
//
// Returns: the greatest common divisor
uint phase_gcd(uint a, uint b)
{
    while (b != 0u) {
        uint remainder = a % b;
        a = b;
        b = remainder;
    }
    return a;
}

// Cancels a shared factor from a numerator and denominator.
//
// Parameters:
//   - `a`: nonzero numerator factor, replaced by its reduced value
//   - `b`: nonzero denominator factor, replaced by its reduced value
//
// Returns: nothing
void phase_cancel(inout uint a, inout uint b)
{
    uint divisor = phase_gcd(a, b);
    a /= divisor;
    b /= divisor;
}

// Converts generated decimal ticks into quarter-Hz carrier units.
//
// Parameters:
//   - `ticks`: low-first carrier ticks in units of 10^-5 Hz
//   - `quarters`: receives the carrier frequency in quarter-Hz units
//
// Returns: true when the ticks are exactly representable in 32-bit quarter-Hz units
bool phase_carrier_quarters(uvec2 ticks, out uint quarters)
{
    quarters = 0u;
    if (ticks.y >= 25000u)
        return false;
    uint remainder = ticks.y;
    for (int bit = 31; bit >= 0; --bit) {
        remainder = (remainder << 1u) | ((ticks.x >> uint(bit)) & 1u);
        if (remainder >= 25000u) {
            remainder -= 25000u;
            quarters |= 1u << uint(bit);
        }
    }
    return remainder == 0u;
}

// Converts a receiver override to quarter-Hz carrier units.
//
// Parameters:
//   - `parts`: whole MHz in [0, 10], 10^-6 MHz in [0, 999999], and
//     10^-11 MHz in [0, 99999]; each limb must be integral
//   - `quarters`: receives the positive frequency in quarter-Hz units
//
// Returns: true for a positive override exactly representable in quarter-Hz units
bool phase_receiver_quarters(vec3 parts, out uint quarters)
{
    quarters = 0u;
    if (!(parts.x >= 0.0 && parts.x <= 10.0 && parts.x == floor(parts.x)
          && parts.y >= 0.0 && parts.y <= 999999.0 && parts.y == floor(parts.y)
          && parts.z >= 0.0 && parts.z <= 99999.0 && parts.z == floor(parts.z)))
        return false;
    uint fractional = uint(parts.z);
    if (fractional % 25000u != 0u)
        return false;
    quarters = uint(parts.x) * 4000000u + uint(parts.y) * 4u + fractional / 25000u;
    return quarters != 0u;
}

// Computes a reduced 32-bit carrier-to-pixel-clock ratio.
//
// Parameters:
//   - `mode`: generated timing mode
//   - `receiver`: decimal carrier limbs, or a negative first component for the profile carrier
//   - `numerator`, `denominator`: receive the ratio; zero carrier returns zero-over-one
//
// Returns: true when the profile and carrier ratio are within the supported domain
bool phase_carrier_ratio(int mode, vec3 receiver, out uint numerator, out uint denominator)
{
    numerator = 0u;
    denominator = 1u;
    uvec2 ticks;
    uvec4 ratio = timing_profile_pixel_ratio_components(mode);
    if (!timing_profile_subcarrier_ticks_parts(mode, ticks))
        return false;
    bool override_carrier = !(receiver.x < 0.0);
    bool no_carrier = all(equal(ticks, uvec2(0u)));
    if (!override_carrier && no_carrier) {
        numerator = 0u;
        denominator = 1u;
        return true;
    }
    if (ratio.x == TIMING_PIXEL_RATIO_RELATIVE && !override_carrier
        && ratio.y != 0u && ratio.z != 0u) {
        numerator = ratio.z;
        denominator = ratio.y;
        return true;
    }
    uint carrier;
    if (!phase_carrier_quarters(ticks, carrier))
        return false;
    uint selected = carrier;
    if (override_carrier && !phase_receiver_quarters(receiver, selected))
        return false;
    if (ratio.x == TIMING_PIXEL_RATIO_FIXED) {
        if (ratio.z == 0u || ratio.z > 1073741823u)
            return false;
        numerator = selected;
        denominator = ratio.z * 4u;
        return true;
    }
    if (ratio.x != TIMING_PIXEL_RATIO_RELATIVE || ratio.y == 0u || ratio.z == 0u
        || carrier == 0u)
        return false;
    if (!override_carrier || selected == carrier) {
        numerator = ratio.z;
        denominator = ratio.y;
        return true;
    }
    uint a = selected;
    uint b = ratio.z;
    uint c = carrier;
    uint d = ratio.y;
    phase_cancel(a, c);
    phase_cancel(a, d);
    phase_cancel(b, c);
    phase_cancel(b, d);
    if (a > 0xffffffffu / b || c > 0xffffffffu / d)
        return false;
    numerator = a * b;
    denominator = c * d;
    return true;
}

// Computes field-dependent initial subcarrier phase with 32-bit modular arithmetic.
//
// Parameters:
//   - `mode`: generated timing mode; zero selects the legacy phase behavior
//   - `height`: source height selecting progressive or interlaced timing
//   - `frame_count`: zero-based frame index
//   - `field_odd`: values greater than one half toggle the first-field parity
//   - `phase_zero`: phase offset in degrees, restricted to [-180, 180]
//   - `receiver`: quarter-Hz decimal carrier limbs, or a negative first component for the profile carrier
//
// Returns: fractional cycles, or quiet NaN for inputs outside the supported domain
float phase_initial_subcarrier(int mode, float height, uint frame_count,
                               float field_odd, float phase_zero, vec3 receiver)
{
    if (mode == 0)
        return fract(phase_zero / 360.0);
    if (isnan(phase_zero) || isinf(phase_zero) || abs(phase_zero) > 180.0)
        return uintBitsToFloat(0x7fc00000u);
    float v_mode = timing_profile_v_mode(mode, height, 5.0);
    float first_odd = timing_profile_first_field_odd(mode, 0.0);
    if (!(v_mode == 5.0 || v_mode == 6.0)
        || !(first_odd == 0.0 || first_odd == 1.0))
        return uintBitsToFloat(0x7fc00000u);
    uint even_index = v_mode > 5.5 ? 2u : 0u;
    uint odd_index = even_index + 1u;
    uvec4 clocks = timing_profile_field_clock_numerators(mode);
    uvec4 divisors = timing_profile_field_clock_denominators(mode);
    uint numerator;
    uint denominator;
    if (divisors[even_index] != 1u || divisors[odd_index] != 1u
        || !phase_carrier_ratio(mode, receiver, numerator, denominator))
        return uintBitsToFloat(0x7fc00000u);
    uint even_ticks = phase_multiply_mod(clocks[even_index], numerator, denominator);
    uint odd_ticks = clocks[odd_index] == clocks[even_index] ? even_ticks
        : phase_multiply_mod(clocks[odd_index], numerator, denominator);
    uint pair = phase_add_mod(even_ticks, odd_ticks, denominator);
    uint ticks = phase_multiply_mod(pair, frame_count / 2u, denominator);
    if ((frame_count & 1u) != 0u) {
        bool first_is_odd = (first_odd > 0.5) != (field_odd > 0.5);
        ticks = phase_add_mod(ticks, first_is_odd ? odd_ticks : even_ticks, denominator);
    }
    return fract(float(ticks) / float(denominator) + phase_zero / 360.0);
}

#endif  // PHASE_INC
