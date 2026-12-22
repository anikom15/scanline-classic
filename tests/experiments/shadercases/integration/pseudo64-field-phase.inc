// Integer-field phase experiment; operands and modulus are below 2^53.
#include "../unit/pseudo64-mod.inc"
#include "pseudo64-raster.inc"

float experiment_ratio_float(uvec2 remainder, uvec2 denominator)
{
    if (remainder == uvec2(0u))
        return 0.0;
    uint exponent = 126u;
    remainder = experiment_sum(remainder, remainder);
    for (int bit = 0; bit < 53 && !experiment_ge(remainder, denominator); ++bit) {
        remainder = experiment_sum(remainder, remainder);
        --exponent;
    }
    remainder = experiment_sub(remainder, denominator);
    uint mantissa = 0u;
    for (int bit = 0; bit < 23; ++bit) {
        remainder = experiment_sum(remainder, remainder);
        mantissa <<= 1u;
        if (experiment_ge(remainder, denominator)) {
            mantissa |= 1u;
            remainder = experiment_sub(remainder, denominator);
        }
    }
    remainder = experiment_sum(remainder, remainder);
    if (experiment_ge(remainder, denominator)) {
        remainder = experiment_sub(remainder, denominator);
        if (remainder != uvec2(0u) || (mantissa & 1u) != 0u)
            ++mantissa;
    }
    return uintBitsToFloat((exponent << 23u) + mantissa);
}

uvec2 experiment_field_phase_ticks(uvec2 even_clocks, uvec2 odd_clocks,
                                   uvec2 numerator, uvec2 denominator,
                                   uint frame_count, bool first_odd)
{
    uvec2 even_ticks = experiment_multiply_mod(even_clocks, numerator, denominator);
    uvec2 odd_ticks = experiment_multiply_mod(odd_clocks, numerator, denominator);
    uvec2 pair = experiment_add_mod(even_ticks, odd_ticks, denominator);
    uvec2 result = experiment_multiply_mod(pair, uvec2(frame_count / 2u, 0u), denominator);
    if ((frame_count & 1u) != 0u)
        result = experiment_add_mod(result, first_odd ? odd_ticks : even_ticks, denominator);
    return result;
}

float experiment_field_phase(uvec2 even_clocks, uvec2 odd_clocks,
                             uvec2 numerator, uvec2 denominator,
                             uint frame_count, bool first_odd)
{
    return experiment_ratio_float(experiment_field_phase_ticks(
        even_clocks, odd_clocks, numerator, denominator, frame_count, first_odd), denominator);
}

vec3 experiment_add_three(vec3 value, float term)
{
    vec2 a = experiment_two_sum(value.x, term);
    vec2 b = experiment_two_sum(value.y, a.y);
    vec2 c = experiment_two_sum(value.z, b.y);
    vec2 d = experiment_two_sum(a.x, b.x);
    vec2 e = experiment_two_sum(d.y, c.x);
    vec2 f = experiment_two_sum(d.x, e.x);
    precise float tail = e.y + c.y;
    return vec3(f.x, f.y, tail);
}

vec3 experiment_ratio_expansion(uvec2 remainder, uvec2 denominator)
{
    vec3 result = vec3(0.0);
    float scale = 1.0 / 16777216.0;
    for (int chunk = 0; chunk < 3; ++chunk) {
        uint digits = 0u;
        for (int bit = 0; bit < 24; ++bit) {
            remainder = experiment_sum(remainder, remainder);
            digits <<= 1u;
            if (experiment_ge(remainder, denominator)) {
                digits |= 1u;
                remainder = experiment_sub(remainder, denominator);
            }
        }
        result = experiment_add_three(result, float(digits) * scale);
        scale *= 1.0 / 16777216.0;
    }
    return result;
}

float experiment_normalize_offset(float offset)
{
    if (abs(offset) <= 180.0)
        return offset;
    uint bits = floatBitsToUint(offset);
    uint exponent = (bits >> 23u) & 255u;
    uint significand = (bits & 0x7fffffu) | 0x800000u;
    float remainder;
    if (exponent < 150u) {
        uint shift = 150u - exponent;
        uint whole = significand >> shift;
        uint fraction = significand & ((1u << shift) - 1u);
        remainder = float(whole % 360u) + float(fraction) / float(1u << shift);
    } else {
        uint whole = significand % 360u;
        for (uint bit = 150u; bit < exponent; ++bit)
            whole = (whole * 2u) % 360u;
        remainder = float(whole);
    }
    if ((bits & 0x80000000u) != 0u)
        remainder = -remainder;
    if (remainder > 180.0)
        remainder -= 360.0;
    else if (remainder < -180.0)
        remainder += 360.0;
    return remainder;
}

float experiment_field_phase_offset(uvec2 even_clocks, uvec2 odd_clocks,
                                    uvec2 numerator, uvec2 denominator,
                                    uint frame_count, bool first_odd, float offset)
{
    if (isnan(offset) || isinf(offset))
        return uintBitsToFloat(0x7fc00000u);
    offset = experiment_normalize_offset(offset);
    uvec2 ticks = experiment_field_phase_ticks(
        even_clocks, odd_clocks, numerator, denominator, frame_count, first_odd);
    uint offset_bits = floatBitsToUint(offset);
    uint offset_exponent = (offset_bits >> 23u) & 255u;
    if (ticks == uvec2(0u) && offset_exponent > 0u && offset_exponent <= 9u) {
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
        return experiment_ratio_float(ticks, denominator);
    vec3 phase = experiment_ratio_expansion(ticks, denominator);
    precise float leading = offset / 360.0;
    vec2 product = experiment_product(leading, 360.0);
    vec2 difference = experiment_two_sum(offset, -product.x);
    difference = experiment_add(difference, -product.y);
    precise float correction = (difference.x + difference.y) / 360.0;
    vec2 correction_product = experiment_product(correction, 360.0);
    difference = experiment_add(difference, -correction_product.x);
    difference = experiment_add(difference, -correction_product.y);
    precise float tail = (difference.x + difference.y) / 360.0;
    phase = experiment_add_three(phase, leading);
    phase = experiment_add_three(phase, correction);
    phase = experiment_add_three(phase, tail);
    for (int i = 0; i < 3; ++i) {
        if (phase.x < 0.0 || (phase.x == 0.0 && (phase.y < 0.0
            || (phase.y == 0.0 && phase.z < 0.0))))
            phase = experiment_add_three(phase, 1.0);
        else if (phase.x > 1.0 || (phase.x == 1.0 && (phase.y > 0.0
            || (phase.y == 0.0 && phase.z >= 0.0))))
            phase = experiment_add_three(phase, -1.0);
    }
    vec2 rounded = experiment_two_sum(phase.x, phase.y);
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
