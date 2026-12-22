// Test-only binary64-width arithmetic using 32-bit unsigned limbs.
#include "../unit/pseudo64-mod.inc"
#include "pseudo64-raster.inc"
#include "pseudo64-width-data.inc"

uvec2 experiment_width_shift(uvec2 value)
{
    return uvec2(value.x << 1u, (value.y << 1u) | (value.x >> 31u));
}

uvec2 experiment_width_product(uint a, uint b)
{
    uvec2 result = uvec2(0u);
    uvec2 factor = uvec2(a, 0u);
    for (int bit = 0; bit < 24; ++bit) {
        if ((b & 1u) != 0u)
            result = experiment_sum(result, factor);
        factor = experiment_width_shift(factor);
        b >>= 1u;
    }
    return result;
}

int experiment_width_exponent(uint bits)
{
    uint exponent = (bits >> 23u) & 255u;
    return exponent == 0u ? -126 : int(exponent) - 127;
}

uint experiment_width_significand(uint bits)
{
    uint exponent = (bits >> 23u) & 255u;
    return (bits & 0x7fffffu) | (exponent == 0u ? 0u : 0x800000u);
}

uvec2 experiment_width_one()
{
    return uvec2(0u, 0x3ff00000u);
}

uvec2 experiment_width_divide(uint base_bits, uint rate_bits, uvec2 clock)
{
    uvec2 numerator = experiment_width_product(
        experiment_width_significand(base_bits), experiment_width_significand(rate_bits));
    uvec2 denominator = uvec2(clock.x, (clock.y & 0xfffffu) | 0x100000u);
    int exponent = experiment_width_exponent(base_bits) + experiment_width_exponent(rate_bits)
        - (int((clock.y >> 20u) & 0x7ffu) - 1023) + 6;
    for (int bit = 0; bit < 53 && !experiment_bit(numerator, 52u); ++bit) {
        numerator = experiment_width_shift(numerator);
        --exponent;
    }
    if (!experiment_ge(numerator, denominator)) {
        numerator = experiment_width_shift(numerator);
        --exponent;
    }
    if (exponent < 0)
        return experiment_width_one();
    uvec2 remainder = experiment_sub(numerator, denominator);
    uvec2 significand = uvec2(0u, 0x100000u);
    for (int bit = 51; bit >= 0; --bit) {
        remainder = experiment_width_shift(remainder);
        if (experiment_ge(remainder, denominator)) {
            remainder = experiment_sub(remainder, denominator);
            if (bit < 32)
                significand.x |= 1u << uint(bit);
            else
                significand.y |= 1u << uint(bit - 32);
        }
    }
    remainder = experiment_width_shift(remainder);
    if (experiment_ge(remainder, denominator)) {
        remainder = experiment_sub(remainder, denominator);
        if (remainder != uvec2(0u) || (significand.x & 1u) != 0u)
            significand = experiment_sum(significand, uvec2(1u, 0u));
    }
    if (significand.y == 0x200000u) {
        significand = uvec2((significand.x >> 1u) | (significand.y << 31u), significand.y >> 1u);
        ++exponent;
    }
    return uvec2(significand.x, ((uint(exponent + 1023) << 20u) | (significand.y & 0xfffffu)));
}

vec3 experiment_width_pack(uvec2 width)
{
    int exponent = int((width.y >> 20u) & 0x7ffu) - 1023;
    uvec2 significand = uvec2(width.x, (width.y & 0xfffffu) | 0x100000u);
    uint high = (significand.y << 3u) | (significand.x >> 29u);
    uint discarded = significand.x & 0x1fffffffu;
    bool round_up = discarded > 0x10000000u || (discarded == 0x10000000u && (high & 1u) != 0u);
    if (round_up)
        ++high;
    int high_exponent = exponent;
    if (high == 0x1000000u) {
        high >>= 1u;
        ++high_exponent;
    }
    if (high_exponent > 127)
        return vec3(uintBitsToFloat(0x7f800000u), 0.0, 0.0);
    float first = uintBitsToFloat((uint(high_exponent + 127) << 23u) | (high & 0x7fffffu));
    int residual = int(discarded) - (round_up ? 0x20000000 : 0);
    precise float scale = exp2(float(exponent - 52));
    precise float middle_units = float(residual);
    precise float middle = middle_units * scale;
    precise float low = float(residual - int(middle_units)) * scale;
    return vec3(first, middle, low);
}

uvec2 experiment_profile_width(int mode, float working, float output_rate, bool output_path,
                               out uvec2 clock, out vec3 parts)
{
    uint width;
    if (!experiment_width_profile(mode, width, clock)) {
        parts = vec3(uintBitsToFloat(0x7fc00000u), 0.0, 0.0);
        clock = uvec2(0u, 0x7ff80000u);
        return clock;
    }
    float rate = output_path && output_rate > 0.0 ? output_rate : working;
    uvec2 result;
    if (!(rate > 0.0)) {
        uint significand = experiment_width_significand(width);
        int exponent = experiment_width_exponent(width);
        result = uvec2(significand << 29u,
            (uint(exponent + 1023) << 20u) | ((significand >> 3u) & 0xfffffu));
    } else {
        float hz = rate * 1.0e6;
        if (isinf(hz)) {
            result = uvec2(0u, 0x7ff00000u);
            parts = vec3(uintBitsToFloat(0x7f800000u), 0.0, 0.0);
            return result;
        }
        result = hz > 0.0 ? experiment_width_divide(width, floatBitsToUint(hz), clock)
                          : experiment_width_one();
    }
    parts = experiment_width_pack(result);
    return result;
}
