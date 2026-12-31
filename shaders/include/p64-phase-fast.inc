#include "p64-profile.inc"
#include "timing-properties.inc"

#ifndef P64_PHASE_FAST_INC
#define P64_PHASE_FAST_INC

// Integer clock and carrier data used by the bounded phase implementation.
//
// Fields:
//   - `even_clocks`, `odd_clocks`: whole field clocks as low-first limbs
//   - `carrier_ticks`: exact profile carrier frequency in decimal ticks
//   - `pixel_numerator`, `pixel_denominator`: tagged profile pixel-rate ratio
//   - `fixed_clock`: true when the profile uses a fixed pixel clock
//   - `first_odd`: true when the first field has odd parity
struct P64PhaseProfile {
    uvec2 even_clocks;
    uvec2 odd_clocks;
    uvec2 carrier_ticks;
    uvec2 pixel_numerator;
    uvec2 pixel_denominator;
    bool fixed_clock;
    bool first_odd;
};

// Exclusive upper bound for supported exact phase intermediates.
const uvec2 P64_PHASE_LIMIT = uvec2(0u, 2097152u);

// Compares two low-first unsigned 64-bit words.
//
// Parameters:
//   - `a`, `b`: words to compare
//
// Returns: true when `a` is greater than or equal to `b`
bool p64_phase_word_ge(uvec2 a, uvec2 b)
{
    return a.y > b.y || (a.y == b.y && a.x >= b.x);
}

// Subtracts one low-first unsigned word from another.
//
// Parameters:
//   - `a`: minuend; must be greater than or equal to `b`
//   - `b`: subtrahend
//
// Returns: the low-first word representing `a - b`
uvec2 p64_phase_word_sub(uvec2 a, uvec2 b)
{
    return uvec2(a.x - b.x, a.y - b.y - uint(a.x < b.x));
}

// Adds two low-first unsigned 64-bit words.
//
// Parameters:
//   - `a`, `b`: words to add
//
// Returns: the low-first sum; callers must ensure it does not overflow 64 bits
uvec2 p64_phase_word_add(uvec2 a, uvec2 b)
{
    uint low = a.x + b.x;
    return uvec2(low, a.y + b.y + uint(low < a.x));
}

// Adds two residues without overflowing the 64-bit word.
//
// Parameters:
//   - `a`, `b`: residues less than `modulus`
//   - `modulus`: positive modulus
//
// Returns: `(a + b) mod modulus`
uvec2 p64_phase_word_add_mod(uvec2 a, uvec2 b, uvec2 modulus)
{
    uvec2 remaining = p64_phase_word_sub(modulus, b);
    return p64_phase_word_ge(a, remaining)
        ? p64_phase_word_sub(a, remaining) : p64_phase_word_add(a, b);
}

// Reads one bit from a low-first unsigned word.
//
// Parameters:
//   - `value`: word containing the bit
//   - `bit`: bit index in the range [0, 63]
//
// Returns: true when the selected bit is set
bool p64_phase_word_bit(uvec2 value, uint bit)
{
    return bit < 32u
        ? ((value.x >> bit) & 1u) != 0u
        : ((value.y >> (bit - 32u)) & 1u) != 0u;
}

// Reduces a supported 53-bit value by an unsigned modulus.
//
// Parameters:
//   - `value`: nonnegative value represented by low-first limbs
//   - `modulus`: positive divisor
//
// Returns: `value mod modulus`
uvec2 p64_phase_word_remainder(uvec2 value, uvec2 modulus)
{
    if (all(equal(modulus, uvec2(1u, 0u))))
        return uvec2(0u);
    uvec2 result = uvec2(0u);
    for (int bit = 52; bit >= 0; --bit) {
        result = p64_phase_word_add_mod(result, result, modulus);
        if (p64_phase_word_bit(value, uint(bit)))
            result = p64_phase_word_add_mod(result, uvec2(1u, 0u), modulus);
    }
    return result;
}

// Multiplies two supported 53-bit values modulo a positive modulus.
//
// Parameters:
//   - `a`, `b`: unsigned factors
//   - `modulus`: positive modulus
//
// Returns: `(a * b) mod modulus`
uvec2 p64_phase_word_multiply_mod(uvec2 a, uvec2 b, uvec2 modulus)
{
    a = p64_phase_word_remainder(a, modulus);
    uvec2 result = uvec2(0u);
    for (uint bit = 0u; bit < 53u; ++bit) {
        if (p64_phase_word_bit(b, bit))
            result = p64_phase_word_add_mod(result, a, modulus);
        a = p64_phase_word_add_mod(a, a, modulus);
    }
    return result;
}

// Divides a supported 53-bit value by a positive divisor.
//
// Parameters:
//   - `value`: dividend
//   - `divisor`: positive divisor
//   - `remainder`: receives the division remainder
//
// Returns: the integer quotient as low-first limbs
uvec2 p64_phase_word_divide(uvec2 value, uvec2 divisor, out uvec2 remainder)
{
    uvec2 quotient = uvec2(0u);
    remainder = uvec2(0u);
    for (int bit = 52; bit >= 0; --bit) {
        remainder = p64_phase_word_add(remainder, remainder);
        if (p64_phase_word_bit(value, uint(bit)))
            remainder.x |= 1u;
        if (p64_phase_word_ge(remainder, divisor)) {
            remainder = p64_phase_word_sub(remainder, divisor);
            if (bit < 32)
                quotient.x |= 1u << uint(bit);
            else
                quotient.y |= 1u << uint(bit - 32);
        }
    }
    return quotient;
}

// Finds the greatest common divisor of two unsigned words.
//
// Parameters:
//   - `a`, `b`: nonnegative operands
//
// Returns: `gcd(a, b)`
uvec2 p64_phase_word_gcd(uvec2 a, uvec2 b)
{
    for (int i = 0; i < 80 && !all(equal(b, uvec2(0u))); ++i) {
        uvec2 remainder;
        p64_phase_word_divide(a, b, remainder);
        a = b;
        b = remainder;
    }
    return a;
}

// Shifts a low-first unsigned word right by one bit.
//
// Parameters:
//   - `value`: word to shift
//
// Returns: `value >> 1`
uvec2 p64_phase_word_shift_right(uvec2 value)
{
    return uvec2((value.x >> 1u) | (value.y << 31u), value.y >> 1u);
}

// Multiplies operands while enforcing the supported intermediate limit.
//
// Parameters:
//   - `a`, `b`: unsigned factors
//   - `result`: receives the product on success; undefined for use on failure
//
// Returns: true when the exact product is below `P64_PHASE_LIMIT`
bool p64_phase_word_multiply_checked(uvec2 a, uvec2 b, out uvec2 result)
{
    result = uvec2(0u);
    for (int bit = 0; bit < 53 && !all(equal(b, uvec2(0u))); ++bit) {
        if ((b.x & 1u) != 0u) {
            result = p64_phase_word_add(result, a);
            if (p64_phase_word_ge(result, P64_PHASE_LIMIT))
                return false;
        }
        b = p64_phase_word_shift_right(b);
        if (!all(equal(b, uvec2(0u)))) {
            if (p64_phase_word_ge(a, uvec2(0u, 1048576u)))
                return false;
            a = p64_phase_word_add(a, a);
        }
    }
    return true;
}

// Loads exact field-clock and carrier metadata for a supported timing profile.
//
// Parameters:
//   - `mode`: generated timing profile identifier
//   - `height`: source height used to select progressive or interlaced timing
//   - `profile`: receives the decoded integer profile on success
//
// Returns: true when the profile has supported integral field clocks and ratio
bool p64_phase_profile(int mode, float height, out P64PhaseProfile profile)
{
    float v_mode = timing_profile_v_mode(mode, height, 5.0);
    float first_odd = timing_profile_first_field_odd(mode, 0.0);
    if (!(v_mode == 5.0 || v_mode == 6.0)
        || !(first_odd == 0.0 || first_odd == 1.0))
        return false;

    bool interlaced = v_mode > 5.5;
    uvec4 numerators = timing_profile_field_clock_numerators(mode);
    uvec4 denominators = timing_profile_field_clock_denominators(mode);
    uint even_index = interlaced ? 2u : 0u;
    uint odd_index = even_index + 1u;
    if (denominators[even_index] != 1u || denominators[odd_index] != 1u)
        return false;

    P64ProfileCarrierTicks carrier = p64_profile_carrier_ticks(mode);
    uvec4 ratio = timing_profile_pixel_ratio_components(mode);
    if (carrier.valid != P64_PROFILE_VALID
        || !(ratio.x == TIMING_PIXEL_RATIO_RELATIVE || ratio.x == TIMING_PIXEL_RATIO_FIXED))
        return false;

    profile.even_clocks = uvec2(numerators[even_index], 0u);
    profile.odd_clocks = uvec2(numerators[odd_index], 0u);
    profile.carrier_ticks = carrier.value;
    profile.pixel_numerator = uvec2(ratio.y, 0u);
    profile.pixel_denominator = uvec2(ratio.z, 0u);
    profile.fixed_clock = ratio.x == TIMING_PIXEL_RATIO_FIXED;
    profile.first_odd = first_odd > 0.5;
    return true;
}

// Converts the documented decimal carrier limbs to exact integer ticks.
//
// Parameters:
//   - `parts`: whole MHz, 10^-6 MHz, and 10^-11 MHz limbs, respectively
//   - `ticks`: receives the positive carrier rate in 10^-11 MHz units
//
// Returns: true when all limbs are integral and within the supported ranges
bool p64_phase_receiver_ticks(vec3 parts, out uvec2 ticks)
{
    if (!(parts.x >= 0.0 && parts.x <= 10.0 && parts.x == floor(parts.x)
          && parts.y >= 0.0 && parts.y <= 999999.0 && parts.y == floor(parts.y)
          && parts.z >= 0.0 && parts.z <= 99999.0 && parts.z == floor(parts.z)))
        return false;
    uvec2 whole;
    uvec2 fraction;
    if (!p64_phase_word_multiply_checked(
            uvec2(uint(parts.x), 0u), uvec2(1215752192u, 23u), whole)
        || !p64_phase_word_multiply_checked(
            uvec2(uint(parts.y), 0u), uvec2(100000u, 0u), fraction))
        return false;
    ticks = p64_phase_word_add(
        p64_phase_word_add(whole, fraction), uvec2(uint(parts.z), 0u));
    return !all(equal(ticks, uvec2(0u)));
}

// Cancels a common factor from a numerator and denominator.
//
// Parameters:
//   - `a`: numerator, replaced by its reduced value
//   - `b`: denominator, replaced by its reduced value
//
// Returns: nothing; both in/out operands are divided by their greatest common divisor
void p64_phase_word_cancel(inout uvec2 a, inout uvec2 b)
{
    uvec2 divisor = p64_phase_word_gcd(a, b);
    uvec2 remainder;
    a = p64_phase_word_divide(a, divisor, remainder);
    b = p64_phase_word_divide(b, divisor, remainder);
}

// Builds the exact carrier-to-pixel-clock ratio for a profile and optional override.
//
// Parameters:
//   - `profile`: decoded timing-profile clock and carrier data
//   - `receiver`: decimal carrier limbs, or a negative first component for profile default
//   - `numerator`, `denominator`: receive the reduced ratio, or zero-over-one for no carrier
//
// Returns: true when the ratio and all intermediate values are supported
bool p64_phase_carrier_ratio(
    P64PhaseProfile profile, vec3 receiver, out uvec2 numerator, out uvec2 denominator)
{
    bool override_carrier = !(receiver.x < 0.0);
    if (profile.fixed_clock) {
        if (any(notEqual(profile.pixel_numerator, uvec2(0u)))
            || profile.pixel_denominator.y != 0u
            || profile.pixel_denominator.x == 0u
            || profile.pixel_denominator.x > 500000000u)
            return false;
        numerator = profile.carrier_ticks;
        if (!p64_phase_word_multiply_checked(
                profile.pixel_denominator, uvec2(100000u, 0u), denominator))
            return false;
    } else {
        if (profile.pixel_numerator.y != 0u || profile.pixel_denominator.y != 0u
            || profile.pixel_numerator.x == 0u || profile.pixel_denominator.x == 0u
            || profile.pixel_numerator.x > 16777216u
            || profile.pixel_denominator.x > 16777216u
            || profile.pixel_denominator.x
                < (profile.pixel_numerator.x + 499u) / 500u)
            return false;
        numerator = profile.pixel_denominator;
        denominator = profile.pixel_numerator;
    }
    if (all(equal(profile.carrier_ticks, uvec2(0u))) && !override_carrier) {
        numerator = uvec2(0u);
        denominator = uvec2(1u, 0u);
        return true;
    }
    if (all(equal(profile.carrier_ticks, uvec2(0u)))
        && !(profile.fixed_clock && override_carrier))
        return false;
    if (!override_carrier)
        return true;

    uvec2 receiver_ticks;
    if (!p64_phase_receiver_ticks(receiver, receiver_ticks))
        return false;
    if (profile.fixed_clock) {
        numerator = receiver_ticks;
        return true;
    }
    if (all(equal(receiver_ticks, profile.carrier_ticks)))
        return true;
    uvec2 a = receiver_ticks;
    uvec2 b = numerator;
    uvec2 c = profile.carrier_ticks;
    uvec2 d = denominator;
    p64_phase_word_cancel(a, c);
    p64_phase_word_cancel(a, d);
    p64_phase_word_cancel(b, c);
    p64_phase_word_cancel(b, d);
    return p64_phase_word_multiply_checked(a, b, numerator)
        && p64_phase_word_multiply_checked(c, d, denominator);
}

// Rounds a proper unsigned rational to binary32.
//
// Parameters:
//   - `remainder`: numerator with `remainder < denominator`
//   - `denominator`: positive divisor
//
// Returns: the correctly rounded binary32 value of the rational in [0, 1)
float p64_phase_ratio_float(uvec2 remainder, uvec2 denominator)
{
    if (all(equal(remainder, uvec2(0u))))
        return 0.0;
    uint exponent = 126u;
    remainder = p64_phase_word_add(remainder, remainder);
    for (int bit = 0; bit < 53 && !p64_phase_word_ge(remainder, denominator); ++bit) {
        remainder = p64_phase_word_add(remainder, remainder);
        --exponent;
    }
    remainder = p64_phase_word_sub(remainder, denominator);
    uint mantissa = 0u;
    for (int bit = 0; bit < 23; ++bit) {
        remainder = p64_phase_word_add(remainder, remainder);
        mantissa <<= 1u;
        if (p64_phase_word_ge(remainder, denominator)) {
            mantissa |= 1u;
            remainder = p64_phase_word_sub(remainder, denominator);
        }
    }
    remainder = p64_phase_word_add(remainder, remainder);
    if (p64_phase_word_ge(remainder, denominator)) {
        remainder = p64_phase_word_sub(remainder, denominator);
        if (!all(equal(remainder, uvec2(0u))) || (mantissa & 1u) != 0u)
            ++mantissa;
    }
    return uintBitsToFloat((exponent << 23u) + mantissa);
}

// Computes a rounded sum together with its floating-point residual.
//
// Parameters:
//   - `a`, `b`: finite binary32 addends
//
// Returns: `(sum, residual)` representing their exact sum
vec2 p64_phase_two_sum(float a, float b)
{
    precise float sum = a + b;
    precise float b_virtual = sum - a;
    precise float error = (a - (sum - b_virtual)) + (b - b_virtual);
    return vec2(sum, error);
}

// Adds a scalar to a two-component expansion.
//
// Parameters:
//   - `value`: high and low components of the input expansion
//   - `term`: scalar addend
//
// Returns: a normalized two-component expansion of the sum
vec2 p64_phase_add_two(vec2 value, float term)
{
    vec2 sum = p64_phase_two_sum(value.x, term);
    precise float tail = value.y + sum.y;
    return p64_phase_two_sum(sum.x, tail);
}

// Computes a binary32 product and its error term.
//
// Parameters:
//   - `a`, `b`: finite binary32 factors in the supported phase domain
//
// Returns: `(product, residual)` representing the product more accurately
vec2 p64_phase_product(float a, float b)
{
    precise float product = a * b;
    precise float a_split = 4097.0 * a;
    precise float b_split = 4097.0 * b;
    precise float a_high = a_split - (a_split - a);
    precise float b_high = b_split - (b_split - b);
    precise float a_low = a - a_high;
    precise float b_low = b - b_high;
    precise float error = ((a_high * b_high - product) + a_high * b_low
        + a_low * b_high) + a_low * b_low;
    return vec2(product, error);
}

// Adds a scalar to a three-component floating-point expansion.
//
// Parameters:
//   - `value`: high, middle, and low components of the input expansion
//   - `term`: scalar addend
//
// Returns: a three-component expansion of the sum
vec3 p64_phase_add_three(vec3 value, float term)
{
    vec2 a = p64_phase_two_sum(value.x, term);
    vec2 b = p64_phase_two_sum(value.y, a.y);
    vec2 c = p64_phase_two_sum(value.z, b.y);
    vec2 d = p64_phase_two_sum(a.x, b.x);
    vec2 e = p64_phase_two_sum(d.y, c.x);
    vec2 f = p64_phase_two_sum(d.x, e.x);
    precise float tail = e.y + c.y;
    return vec3(f.x, f.y, tail);
}

// Expands an exact proper rational into a three-component binary32 value.
//
// Parameters:
//   - `remainder`: numerator with `remainder < denominator`
//   - `denominator`: positive divisor
//
// Returns: a three-component expansion of the rational in [0, 1)
vec3 p64_phase_ratio_expansion(uvec2 remainder, uvec2 denominator)
{
    vec3 result = vec3(0.0);
    float scale = 1.0 / 16777216.0;
    for (int chunk = 0; chunk < 3; ++chunk) {
        uint digits = 0u;
        for (int bit = 0; bit < 24; ++bit) {
            remainder = p64_phase_word_add(remainder, remainder);
            digits <<= 1u;
            if (p64_phase_word_ge(remainder, denominator)) {
                digits |= 1u;
                remainder = p64_phase_word_sub(remainder, denominator);
            }
        }
        result = p64_phase_add_three(result, float(digits) * scale);
        scale *= 1.0 / 16777216.0;
    }
    return result;
}

// Computes a field-clock phase with a degree offset and rounds it to binary32.
//
// Parameters:
//   - `even_clocks`, `odd_clocks`: integer clocks per field parity
//   - `numerator`, `denominator`: carrier-to-pixel-clock ratio
//   - `frame_count`: zero-based frame index
//   - `first_odd`: whether the first field has odd parity
//   - `offset`: phase offset in degrees
//
// Returns: fractional cycles in [0, 1), or quiet NaN for nonfinite offsets
float p64_phase_offset_result(uvec2 even_clocks, uvec2 odd_clocks,
    uvec2 numerator, uvec2 denominator, uint frame_count, bool first_odd, float offset)
{
    if (isnan(offset) || isinf(offset))
        return uintBitsToFloat(0x7fc00000u);
    uvec2 even_ticks = p64_phase_word_multiply_mod(even_clocks, numerator, denominator);
    uvec2 odd_ticks = p64_phase_word_multiply_mod(odd_clocks, numerator, denominator);
    uvec2 pair = p64_phase_word_add_mod(even_ticks, odd_ticks, denominator);
    uvec2 ticks = p64_phase_word_multiply_mod(
        pair, uvec2(frame_count / 2u, 0u), denominator);
    if ((frame_count & 1u) != 0u)
        ticks = p64_phase_word_add_mod(ticks, first_odd ? odd_ticks : even_ticks, denominator);

    uint offset_bits = floatBitsToUint(offset);
    uint offset_exponent = (offset_bits >> 23u) & 255u;
    if (all(equal(ticks, uvec2(0u))) && offset_exponent > 0u && offset_exponent <= 9u) {
        if ((offset_bits & 0x80000000u) != 0u)
            return 1.0;
        uint scaled = ((offset_bits & 0x7fffffu) | 0x800000u) << (offset_exponent - 1u);
        uint result = scaled / 360u;
        uint remainder = scaled % 360u;
        if (result <= 0x800000u) {
            if (remainder > 180u || (remainder == 180u && (result & 1u) != 0u))
                ++result;
            return uintBitsToFloat(result);
        }
    }
    if (offset == 0.0)
        return p64_phase_ratio_float(ticks, denominator);

    vec3 phase = p64_phase_ratio_expansion(ticks, denominator);
    precise float leading = offset / 360.0;
    vec2 product = p64_phase_product(leading, 360.0);
    vec2 difference = p64_phase_two_sum(offset, -product.x);
    difference = p64_phase_add_two(difference, -product.y);
    precise float correction = (difference.x + difference.y) / 360.0;
    vec2 correction_product = p64_phase_product(correction, 360.0);
    difference = p64_phase_add_two(difference, -correction_product.x);
    difference = p64_phase_add_two(difference, -correction_product.y);
    precise float tail = (difference.x + difference.y) / 360.0;
    phase = p64_phase_add_three(phase, leading);
    phase = p64_phase_add_three(phase, correction);
    phase = p64_phase_add_three(phase, tail);
    for (int i = 0; i < 3; ++i) {
        if (phase.x < 0.0 || (phase.x == 0.0 && (phase.y < 0.0
            || (phase.y == 0.0 && phase.z < 0.0))))
            phase = p64_phase_add_three(phase, 1.0);
        else if (phase.x > 1.0 || (phase.x == 1.0 && (phase.y > 0.0
            || (phase.y == 0.0 && phase.z >= 0.0))))
            phase = p64_phase_add_three(phase, -1.0);
    }
    vec2 rounded = p64_phase_two_sum(phase.x, phase.y);
    precise float remainder = rounded.y + phase.z;
    uint bits = floatBitsToUint(rounded.x);
    if (remainder > 0.0) {
        float half_step = (uintBitsToFloat(bits + 1u) - rounded.x) * 0.5;
        if (remainder > half_step || (remainder == half_step && (bits & 1u) != 0u))
            ++bits;
    } else if (remainder < 0.0 && bits != 0u) {
        float half_step = (rounded.x - uintBitsToFloat(bits - 1u)) * 0.5;
        if (-remainder > half_step || (-remainder == half_step && (bits & 1u) != 0u))
            --bits;
    }
    return uintBitsToFloat(bits);
}

// Attempts the bounded exact phase path for a timing profile.
//
// Parameters:
//   - `mode`: generated timing profile identifier
//   - `height`: source height used to select progressive or interlaced timing
//   - `frame_count`: zero-based frame index
//   - `field_odd`: field-selection input; values greater than one half toggle parity
//   - `phase_zero`: phase offset in degrees, restricted to [-180, 180]
//   - `receiver`: decimal carrier limbs, or a negative first component for profile default
//   - `phase`: receives fractional cycles when the attempt succeeds
//
// Returns: true when supported inputs produce a phase; otherwise false
bool p64_phase_try_fast(
    int mode, float height, uint frame_count, float field_odd,
    float phase_zero, vec3 receiver, out float phase)
{
    if (isnan(phase_zero) || isinf(phase_zero) || abs(phase_zero) > 180.0)
        return false;
    P64PhaseProfile profile;
    if (!p64_phase_profile(mode, height, profile))
        return false;
    uvec2 numerator;
    uvec2 denominator;
    if (!p64_phase_carrier_ratio(profile, receiver, numerator, denominator))
        return false;
    bool first_odd = profile.first_odd != (field_odd > 0.5);
    phase = p64_phase_offset_result(profile.even_clocks, profile.odd_clocks,
        numerator, denominator, frame_count, first_odd, phase_zero);
    return true;
}

#endif
