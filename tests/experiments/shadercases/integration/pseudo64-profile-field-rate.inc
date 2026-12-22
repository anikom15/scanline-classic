// Test-only integer-limb field-rate arithmetic for generated profiles.
#include "../unit/pseudo64-mod.inc"
#include "pseudo64-profile-field-rate-data.inc"

uvec2 experiment_field_shift(uvec2 value)
{
    return uvec2(value.x << 1u, (value.y << 1u) | (value.x >> 31u));
}

uvec3 experiment_field_product(uvec2 significand, uint multiplier)
{
    uvec3 result = uvec3(0u);
    uvec3 factor = uvec3(significand, 0u);
    for (uint bit = 0u; bit < 32u; ++bit) {
        if ((multiplier & 1u) != 0u) {
            uint low = result.x + factor.x;
            uint middle = result.y + factor.y;
            uint carry = uint(middle < result.y);
            uint with_low_carry = middle + uint(low < result.x);
            result = uvec3(low, with_low_carry,
                           result.z + factor.z + carry
                           + uint(with_low_carry < middle));
        }
        uvec3 shifted = uvec3(factor.x << 1u,
                              (factor.y << 1u) | (factor.x >> 31u),
                              (factor.z << 1u) | (factor.y >> 31u));
        factor = shifted;
        multiplier >>= 1u;
    }
    return result;
}

uvec2 experiment_field_double_divide(uvec2 pixel_bits, uint field_clocks)
{
    int exponent = int((pixel_bits.y >> 20u) & 0x7ffu) - 1023;
    uvec2 numerator = uvec2(pixel_bits.x,
                            (pixel_bits.y & 0xfffffu) | 0x100000u);
    uvec2 denominator = uvec2(field_clocks, 0u);
    int field_exponent = 0;
    for (int bit = 31; bit >= 0; --bit) {
        if (experiment_bit(denominator, uint(bit))) {
            field_exponent = bit;
            break;
        }
    }
    int denominator_shift = 52 - field_exponent;
    for (int bit = 0; bit < denominator_shift; ++bit)
        denominator = experiment_field_shift(denominator);
    exponent -= field_exponent;
    if (!experiment_ge(numerator, denominator)) {
        numerator = experiment_field_shift(numerator);
        --exponent;
    }
    uvec2 remainder = experiment_sub(numerator, denominator);
    uvec2 quotient = uvec2(0u, 0x100000u);
    for (int bit = 51; bit >= 0; --bit) {
        remainder = experiment_field_shift(remainder);
        if (experiment_ge(remainder, denominator)) {
            remainder = experiment_sub(remainder, denominator);
            if (bit < 32)
                quotient.x |= 1u << uint(bit);
            else
                quotient.y |= 1u << uint(bit - 32u);
        }
    }
    remainder = experiment_field_shift(remainder);
    if (experiment_ge(remainder, denominator)) {
        remainder = experiment_sub(remainder, denominator);
        if (remainder != uvec2(0u) || (quotient.x & 1u) != 0u)
            quotient = experiment_sum(quotient, uvec2(1u, 0u));
    }
    if (quotient.y == 0x200000u) {
        quotient = uvec2((quotient.x >> 1u) | (quotient.y << 31u),
                         quotient.y >> 1u);
        ++exponent;
    }
    return uvec2(quotient.x, (uint(exponent + 1023) << 20u)
                            | (quotient.y & 0xfffffu));
}

uvec2 experiment_field_multiply(uvec2 value, uint subframes)
{
    int exponent = int((value.y >> 20u) & 0x7ffu) - 1023;
    uvec2 significand = uvec2(value.x, (value.y & 0xfffffu) | 0x100000u);
    uvec3 product = experiment_field_product(significand, subframes);
    bool guard = false;
    bool sticky = false;
    for (int bit = 0; bit < 32 && (product.z != 0u || product.y >= 0x200000u); ++bit) {
        sticky = sticky || guard;
        guard = (product.x & 1u) != 0u;
        product = uvec3((product.x >> 1u) | (product.y << 31u),
                        (product.y >> 1u) | (product.z << 31u),
                        product.z >> 1u);
        ++exponent;
    }
    uvec2 rounded = product.xy;
    if (guard && (sticky || (rounded.x & 1u) != 0u))
        rounded = experiment_sum(rounded, uvec2(1u, 0u));
    if (rounded.y == 0x200000u) {
        rounded = uvec2((rounded.x >> 1u) | (rounded.y << 31u),
                        rounded.y >> 1u);
        ++exponent;
    }
    if (exponent >= 1024)
        return uvec2(0u, 0x7ff00000u);
    if (exponent < -1022)
        return uvec2(0u);
    return uvec2(rounded.x,
                 (uint(exponent + 1023) << 20u) | (rounded.y & 0xfffffu));
}

uint experiment_field_rate_float(uvec2 value)
{
    if (value.y == 0u)
        return 0u;
    if (value.y == 0x7ff00000u)
        return 0x7f800000u;
    int exponent = int((value.y >> 20u) & 0x7ffu) - 1023;
    uvec2 significand = uvec2(value.x, (value.y & 0xfffffu) | 0x100000u);
    uint high = (significand.y << 3u) | (significand.x >> 29u);
    uint discarded = significand.x & 0x1fffffffu;
    bool round_up = discarded > 0x10000000u
        || (discarded == 0x10000000u && (high & 1u) != 0u);
    if (round_up)
        ++high;
    if (high == 0x1000000u) {
        high >>= 1u;
        ++exponent;
    }
    if (exponent > 127)
        return 0x7f800000u;
    if (exponent < -126)
        return 0u;
    return ((uint(exponent + 127) << 23u) | (high & 0x7fffffu));
}
